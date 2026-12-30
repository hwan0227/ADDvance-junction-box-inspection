"""Compare edge-only, all confirmed-fuse side VLM, and REVIEW-only side VLM."""
import argparse
import csv
import io
import json
from collections import defaultdict
from pathlib import Path, PurePosixPath
from time import perf_counter
from urllib.error import URLError
from zipfile import ZipFile

import numpy as np
from PIL import Image, ImageOps

import score_addvance_6slot_v2 as pilot
from vlm_reference_review import ask, request_json

MODES = ("edge_only", "all_side_vlm", "review_only_vlm")
SLOTS = range(1, 7)


def seconds_ms(start):
    return 1000 * (perf_counter() - start)


def product_code(codes):
    return "+".join(sorted({p for c in codes for p in c.split("+")} - {"PASS"})) or "PASS"


def synthetic_cases(path):
    with ZipFile(path) as z:
        manifest = PurePosixPath(next(n for n in z.namelist() if n.endswith("/all_samples.csv")))
        rows = csv.DictReader(io.StringIO(z.read(str(manifest)).decode("utf-8-sig")))
        for row in rows:
            if row["split"] != "test":
                continue
            labels = [(pilot.name_for_slot(row, i), "fuse_" + row[f"slot{i}_expected_color"].lower(),
                       row[f"slot{i}_insertion"]) for i in SLOTS]
            yield (row["sample_id"], pilot.read_image(z, manifest.parent / row["top_file"]),
                   pilot.read_image(z, manifest.parent / row["side_file"]), labels, None)


def csv_rows(path):
    with path.open(newline="", encoding="utf-8-sig") as stream:
        return list(csv.DictReader(stream))


def read_real_image(path):
    with Image.open(path) as source:
        return ImageOps.exif_transpose(source).convert("RGB")


def bounds(box):
    if len(box) != 4:
        raise ValueError("ROI must contain [x1,y1,x2,y2]")
    x1, y1, x2, y2 = box
    if not (0 <= x1 < x2 <= 1 and 0 <= y1 < y2 <= 1):
        raise ValueError(f"Invalid normalized ROI: {box}")


def real_cases(root, layout_path):
    layout = json.loads(layout_path.read_text(encoding="utf-8"))
    labels_by_case = defaultdict(dict)
    for row in csv_rows(root / "slot_truth.csv"):
        case, slot = row["sample_id"], int(row["physical_slot"])
        if slot in labels_by_case[case]:
            raise ValueError(f"Duplicate truth: {case} slot {slot}")
        labels_by_case[case][slot] = row
    cases = csv_rows(root / "cases.csv")
    if len(cases) != 48 or len({r["sample_id"] for r in cases}) != 48:
        raise ValueError("Expected 48 distinct real case IDs")
    for row in cases:
        case = row["sample_id"]
        roi = layout.get(row["setup_id"])
        if roi is None:
            raise ValueError(f"{case}: no layout for setup_id {row['setup_id']!r}")
        for key in ("top", "side"):
            if len(roi[key]) != 6:
                raise ValueError(f"{key}: expected six boxes in physical slot order")
            for box in roi[key]:
                bounds(box)
        if row["verified_result"] not in {"PASS", "FAIL1", "FAIL2", "FAIL3"}:
            raise ValueError(f"{case}: fill verified_result in cases.csv")
        if set(labels_by_case[case]) != set(SLOTS):
            raise ValueError(f"{case}: missing physical slot truth rows")
        labels = []
        for i in SLOTS:
            truth = labels_by_case[case][i]
            actual = truth["actual_color"].strip().lower()
            expected = truth["verified_expected_color"].strip().lower()
            state = truth["insertion"].strip().lower()
            present = truth["presence"].strip().lower()
            colors = {"red", "orange", "yellow", "blue", "pink"}
            valid = (
                present == "absent" and actual == "empty" and state == "not_applicable"
            ) or (
                present == "present" and actual in colors and state in {"fully_seated", "partial"}
            )
            if not valid or expected not in colors:
                raise ValueError(f"{case} slot {i}: incomplete or inconsistent verified truth")
            labels.append(("empty_slot" if present == "absent" else "fuse_" + actual,
                           "fuse_" + expected, state))
        if product_code(truth_code(entry) for entry in labels) != row["verified_result"]:
            raise ValueError(f"{case}: product and slot answers disagree")
        yield (case, read_real_image(root / row["top_file"]),
               read_real_image(root / row["side_file"]), labels, roi)


def crop_norm(image, box):
    scales = (image.width, image.height) * 2
    pix = tuple(round(value * scale) for value, scale in zip(box, scales))
    if pix[2] - pix[0] < 12 or pix[3] - pix[1] < 12:
        raise ValueError(f"Side ROI is too small: {pix}")
    return image.crop(pix)


def real_top(prediction, rotation, boxes):
    hits = {i: {} for i in SLOTS}
    for bounds_, cid, confidence in zip(prediction.boxes.xywhn.cpu().tolist(),
                                       prediction.boxes.cls.cpu().tolist(),
                                       prediction.boxes.conf.cpu().tolist()):
        x, y = bounds_[:2]
        if rotation == 90:
            x, y = 1-y, x
        elif rotation == 270:
            x, y = y, 1-x
        name = prediction.names[int(cid)]
        if name != "empty_slot" and not name.startswith("fuse_"):
            continue
        matches = [i for i, (a,b,c,d) in enumerate(boxes,1) if a <= x <= c and b <= y <= d]
        if len(matches) == 1:
            slot = matches[0]
            hits[slot][name] = max(hits[slot].get(name, 0), confidence)
    decisions = {}
    for i, options in hits.items():
        ranking = sorted(options.items(), key=lambda entry:-entry[1])
        if not ranking:
            decisions[i] = ("REVIEW", None)
            continue
        name, conf = ranking[0]
        threshold = .50 if name == "empty_slot" else .35
        clears_conflict = len(ranking) == 1 or conf - ranking[1][1] >= .10
        decisions[i] = (name if conf >= threshold and clears_conflict else "REVIEW", conf)
    return decisions


def truth_code(entry):
    observed, expected, state = entry
    seating = {"partial":"PARTIAL", "fully_seated":"SEATED", "not_applicable":"NA"}[state]
    return pilot.verdict(observed, expected, seating)


def process_case(item, model, fail2, device, url, vlm_id, mode_order):
    case, top, side, labels, layout = item
    start = perf_counter()
    views = []
    for angle, img in ((0,top),(90,top.transpose(Image.Transpose.ROTATE_90)),
                       (270,top.transpose(Image.Transpose.ROTATE_270))):
        pred = model.predict(img, imgsz=960, conf=.15, device=device, verbose=False)[0]
        views.append(real_top(pred, angle, layout["top"]) if layout else pilot.assign_top(pred, angle))
    detected = pilot.vote_top(views)
    edge_seats = {}
    for slot in SLOTS:
        observed = detected[slot][0]
        if not observed.startswith("fuse_"):
            edge_seats[slot] = "NA"
            continue
        crop = crop_norm(side, layout["side"][slot-1]) if layout else pilot.side_crop(side, slot)
        edge_seats[slot] = pilot.edge_seating(crop, fail2)[0]
    edge_ms = seconds_ms(start)
    for mode in mode_order:
        start = perf_counter()
        slots = []
        for slot, entry in enumerate(labels,1):
            observed = detected[slot][0]
            seating = edge_seats[slot]
            eligible = observed.startswith("fuse_")
            called = eligible and (mode == "all_side_vlm" or
                                   mode == "review_only_vlm" and seating == "REVIEW")
            answer, raw, call_ms = "", "", None
            if called:
                call_start = perf_counter()
                crop = (crop_norm(side,layout["side"][slot-1]) if layout
                        else pilot.side_crop(side,slot,padded=True))
                try:
                    answer, raw, _ = ask(url, vlm_id, crop, pilot.PROMPT, pilot.VLM_CODES)
                except (URLError, KeyError, IndexError, ValueError, TimeoutError) as error:
                    answer, raw = "ERROR", str(error)
                call_ms = seconds_ms(call_start)
                # A failed or uncertain reply falls back to the same edge decision.
                if answer in {"PARTIAL", "SEATED"}:
                    seating = answer
            slots.append(dict(mode=mode, case=case, slot=slot, truth=truth_code(entry),
                              pred=pilot.verdict(observed,entry[1],seating),
                              top_truth=entry[0],top_pred=observed,
                              side_edge=edge_seats[slot],vlm_called=called,vlm_result=answer,
                              vlm_raw=raw,vlm_ms=call_ms))
        elapsed = seconds_ms(start)
        product = dict(mode=mode,case=case,truth=product_code(r["truth"] for r in slots),
                       pred=product_code(r["pred"] for r in slots),
                       edge_ms=edge_ms,product_ms=edge_ms+elapsed)
        yield slots, product


def dump_csv(path, rows):
    with path.open("w",encoding="utf-8-sig",newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def percentile(values,n):
    return round(float(np.percentile(values,n)),2) if values else None


def summarize(slots, products):
    table=[]
    for mode in MODES:
        s=[r for r in slots if r["mode"]==mode]
        p=[r for r in products if r["mode"]==mode]
        requests=[r for r in s if r["vlm_called"]]
        slot=pilot.score(s,"pred","truth")
        item=pilot.score(p,"pred","truth")
        counts = {f"{code.lower()}_products_correct":sum(r["pred"]==r["truth"]==code for r in p)
                  for code in ("FAIL1","FAIL2","FAIL3")}
        normal=[r for r in p if r["truth"]=="PASS"]
        table.append(dict(
            method=mode, slots_correct=slot["correct"],slots_total=slot["total"],
            slots_wrong_decided=slot["incorrect_decided"],slots_review=slot["review"],
            products_correct=item["correct"],products_total=item["total"],
            products_review=item["review"],pass_products=len(normal),
            pass_products_wrongly_rejected=sum("FAIL" in r["pred"] for r in normal),
            **counts,vlm_requests=len(requests),
            request_errors=sum(r["vlm_result"]=="ERROR" for r in requests),
            product_p50_ms=percentile([r["product_ms"] for r in p],50),
            product_p95_ms=percentile([r["product_ms"] for r in p],95),
            vlm_request_p50_ms=percentile([r["vlm_ms"] for r in requests],50),
        ))
    return table


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source",type=Path,help="Synthetic ZIP or completed real dataset directory")
    parser.add_argument("--layout",type=Path,help="Normalized ROI JSON, required with a real dataset directory")
    parser.add_argument("--model",required=True,type=Path)
    parser.add_argument("--fail2",type=Path,default=Path("runs/fail2_pilot/model.json"))
    parser.add_argument("--port",type=int,default=9932)
    parser.add_argument("--device",default="0")
    parser.add_argument("--out",required=True,type=Path)
    args=parser.parse_args()
    if not args.model.is_file() or not args.fail2.is_file() or not args.source.exists():
        parser.error("Check source, --model and --fail2 paths")
    real=args.source.is_dir()
    if real and args.layout is None:
        parser.error("Real data needs --layout JSON with six normalized top and side boxes per setup_id")
    samples=list(real_cases(args.source,args.layout) if real else synthetic_cases(args.source))
    expected_count=48 if real else 3
    if len(samples)!=expected_count:
        parser.error(f"Expected {expected_count} samples, got {len(samples)}")

    from ultralytics import YOLO

    model=YOLO(str(args.model))
    fail2=json.loads(args.fail2.read_text())
    url=f"http://127.0.0.1:{args.port}"
    vlm_id=request_json(url,"/v1/models")["data"][0]["id"]
    args.out.mkdir(parents=True,exist_ok=False)
    # Warm-up is outside the measured inference window.
    _, top, side, _, layout=samples[0]
    model.predict(top,imgsz=960,conf=.15,device=args.device,verbose=False)
    warm_crop=crop_norm(side,layout["side"][0]) if layout else pilot.side_crop(side,1,padded=True)
    ask(url,vlm_id,warm_crop,pilot.PROMPT,pilot.VLM_CODES)
    slots,products=[],[]
    for index,sample in enumerate(samples):
        order=(MODES if index%2==0 else (MODES[0],MODES[2],MODES[1]))
        for slot_rows, product in process_case(sample,model,fail2,args.device,url,vlm_id,order):
            slots.extend(slot_rows)
            products.append(product)
            print(product,flush=True)
    table=summarize(slots,products)
    dump_csv(args.out/"results_table.csv",table)
    dump_csv(args.out/"slots.csv",slots)
    dump_csv(args.out/"products.csv",products)
    summary=dict(scope="real48" if real else "shared-scene synthetic pilot, no PASS product",
                 vlm=vlm_id,timing_scope="after image load through decision, on benchmark host; excludes camera and WISE",
                 timing_method="common measured edge stage plus separately timed VLM and decision stage per mode",
                 results=table)
    payload=json.dumps(summary,indent=2)
    (args.out/"summary.json").write_text(payload+"\n",encoding="utf-8")
    print(payload)


if __name__=="__main__":
    main()
