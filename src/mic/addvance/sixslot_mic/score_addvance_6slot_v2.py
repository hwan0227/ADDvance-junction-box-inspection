"""Compare one-view and rotation-vote 6-slot inspection with top and side review."""
import argparse
import csv
import io
import json
from collections import Counter
from math import exp
from pathlib import Path, PurePosixPath
from urllib.error import URLError
from zipfile import ZipFile

import numpy as np
from PIL import Image
from scipy.ndimage import find_objects, label

from train_addvance_6slot import X_RIGHT_TO_LEFT, VIEW_W, VIEW_H, name_for_slot

# Fixed side-view crop for the shared synthetic v3 scene, measured on a normal
# training image. Physical slot 1 is the rightmost slot in both views.
SIDE_X = (111, 175, 239, 302, 366, 430, 494)
SIDE_SIZE = (1920, 819)
VLM_CODES = {"PARTIAL", "SEATED", "UNCLEAR"}
PROMPT = (
    "Inspect the fuse and its black socket from the side. Is the fuse partially inserted "
    "or fully seated? If the seating depth cannot be determined from the photo, say UNCLEAR. "
    "Reply with exactly one word: PARTIAL, SEATED, or UNCLEAR."
)


def read_image(archive, name):
    with Image.open(io.BytesIO(archive.read(str(name)))) as source:
        return source.convert("RGB")


def side_crop(image, slot, padded=False):
    if image.size != SIDE_SIZE:
        raise ValueError(f"Expected shared-scene side size {SIDE_SIZE}, got {image.size}")
    col = 6 - slot
    top, bottom = (39, 118) if padded else (48, 111)
    return image.crop(tuple(round(value * image.width / 600) for value in (
        SIDE_X[col], top, SIDE_X[col + 1], bottom,
    )))


def edge_seating(crop, model):
    # Same two features as fail2_pilot.slot_features, applied to one 6-slot ROI.
    hsv = np.asarray(crop.resize((64, 96)).convert("HSV"))
    mask = (hsv[:, :, 1] >= 104) & (hsv[:, :, 2] >= 65)
    mask[:2] = mask[-2:] = False
    mask[:, :2] = mask[:, -2:] = False
    components, count = label(mask)
    if not count:
        return "REVIEW", None
    sizes = np.bincount(components.ravel())
    sizes[0] = 0
    best = int(sizes.argmax())
    if sizes[best] < 30:
        return "REVIEW", None
    ys, xs = find_objects(components)[best - 1]
    height = (ys.stop - ys.start) / 96 * crop.height / crop.width
    width = (xs.stop - xs.start) / 64
    features = np.asarray([height, height / width])
    logit = np.dot((features - model["mean"]) / model["scale"], model["weights"]) + model["bias"]
    score = 1 / (1 + exp(-float(np.clip(logit, -100, 100))))
    if score >= .60:
        return "PARTIAL", score
    if score <= .20:
        return "SEATED", score
    return "REVIEW", score


def assign_top(prediction, rotation=0):
    hits = {slot: {} for slot in range(1, 7)}
    for bounds, class_id, confidence in zip(
        prediction.boxes.xywhn.cpu().tolist(),
        prediction.boxes.cls.cpu().tolist(),
        prediction.boxes.conf.cpu().tolist(),
    ):
        x, y = bounds[:2]
        if rotation == 90:
            x, y = 1 - y, x
        elif rotation == 270:
            x, y = y, 1 - x
        name = prediction.names[int(class_id)]
        if name != "empty_slot" and not name.startswith("fuse_"):
            continue
        if not 82 <= y * VIEW_H <= 142:
            continue
        slot = min(hits, key=lambda i: abs(x * VIEW_W - X_RIGHT_TO_LEFT[i - 1]))
        if abs(x * VIEW_W - X_RIGHT_TO_LEFT[slot - 1]) > 16:
            continue
        hits[slot][name] = max(confidence, hits[slot].get(name, 0))
    outputs = {}
    for slot, scores in hits.items():
        ranked = sorted(scores.items(), key=lambda item: -item[1])
        if not ranked:
            outputs[slot] = ("REVIEW", None)
            continue
        name, conf = ranked[0]
        conflict = len(ranked) > 1 and conf - ranked[1][1] < .10
        minimum = .50 if name == "empty_slot" else .35
        outputs[slot] = (name if conf >= minimum and not conflict else "REVIEW", conf)
    return outputs


TOP_CODES = {"RED", "ORANGE", "YELLOW", "BLUE", "PINK", "EMPTY", "UNCLEAR"}
TOP_PROMPT = (
    "Inspect the single fuse socket in the middle of this top-down photo. "
    "Ignore blue connectors at either edge; they are never the fuse. "
    "Return the visible fuse body color: RED, ORANGE, YELLOW, BLUE, or PINK. "
    "Return EMPTY only when you clearly see an unoccupied socket. "
    "If the socket or color cannot be identified, return UNCLEAR. Reply with exactly one word."
)


def vote_top(views):
    combined = {}
    for slot in views[0]:
        candidates = [view[slot] for view in views if view[slot][0] != "REVIEW"]
        votes = Counter(name for name, _ in candidates)
        name, count = votes.most_common(1)[0] if votes else ("REVIEW", 0)
        combined[slot] = (
            (name, max(conf for label, conf in candidates if label == name))
            if count >= 2 else ("REVIEW", None)
        )
    return combined


def top_crop(image, slot):
    x = X_RIGHT_TO_LEFT[slot - 1]
    return image.crop((
        round((x - 17) / VIEW_W * image.width),
        round(72 / VIEW_H * image.height),
        round((x + 17) / VIEW_W * image.width),
        round(150 / VIEW_H * image.height),
    ))


def top_label(answer):
    if answer == "EMPTY":
        return "empty_slot"
    return "fuse_" + answer.lower() if answer in TOP_CODES - {"EMPTY", "UNCLEAR"} else "REVIEW"


def review_top_summary(rows):
    asked = [row for row in rows if row["top_vlm_called"]]
    wrong = sum(row["top_final"] not in {row["top_truth"], "REVIEW"} for row in asked)
    return {
        "called": len(asked),
        "correct": sum(row["top_final"] == row["top_truth"] for row in asked),
        "wrong": wrong,
        "no_decision": sum(row["top_final"] == "REVIEW" for row in asked),
        "request_errors": sum(row["top_vlm_answer"] == "ERROR" for row in asked),
    }


def verdict(observed, expected, seating):
    if observed == "empty_slot":
        return "FAIL1"
    if observed == "REVIEW":
        return "REVIEW"
    codes = []
    if seating == "PARTIAL":
        codes.append("FAIL2")
    if observed != expected:
        codes.append("FAIL3")
    if seating == "REVIEW":
        codes.append("REVIEW")
    return "+".join(codes) or "PASS"


def score(rows, predicted, truth):
    decided = [row for row in rows if "REVIEW" not in row[predicted]]
    correct = sum(row[predicted] == row[truth] for row in rows)
    return {"correct": correct, "total": len(rows), "decided": len(decided),
            "incorrect_decided": sum(row[predicted] != row[truth] for row in decided),
            "review": len(rows) - len(decided)}


def review_summary(rows):
    asked = [row for row in rows if row["vlm_called"]]
    valid = [row for row in asked if row["true_seating"] in VLM_CODES - {"UNCLEAR"}]
    return {
        "called": len(asked), "scorable": len(valid),
        "correct": sum(r["vlm_answer"] == r["true_seating"] for r in valid),
        "wrong": sum(r["vlm_answer"] in {"PARTIAL", "SEATED"} and
                     r["vlm_answer"] != r["true_seating"] for r in valid),
        "no_decision": sum(r["vlm_answer"] not in {"PARTIAL", "SEATED"} for r in valid),
        "request_errors": sum(r["vlm_answer"] == "ERROR" for r in asked),
    }


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("archive", type=Path)
    p.add_argument("--model", required=True, type=Path)
    p.add_argument("--fail2", default=Path("runs/fail2_pilot/model.json"), type=Path)
    p.add_argument("--out", required=True, type=Path)
    p.add_argument("--port", default=9932, type=int)
    p.add_argument("--device", default="0")
    p.add_argument("--edge-only", action="store_true")
    p.add_argument("--no-top-vlm", action="store_true")
    args = p.parse_args()
    for path in (args.archive, args.model, args.fail2):
        if not path.is_file():
            p.error(f"Missing file: {path}")

    from ultralytics import YOLO

    model = YOLO(str(args.model))
    fail2 = json.loads(args.fail2.read_text())
    if not args.edge_only:
        from vlm_reference_review import ask, request_json

        url = f"http://127.0.0.1:{args.port}"
        try:
            vlm_id = request_json(url, "/v1/models")["data"][0]["id"]
        except (URLError, KeyError, IndexError, TimeoutError) as error:
            p.error(f"VLM unavailable at {url}: {error}. Start it or pass --edge-only.")
    else:
        vlm_id = None

    args.out.mkdir(parents=True, exist_ok=False)
    results = []
    with ZipFile(args.archive) as archive:
        manifest = PurePosixPath(next(n for n in archive.namelist() if n.endswith("/all_samples.csv")))
        with io.TextIOWrapper(archive.open(str(manifest)), encoding="utf-8-sig", newline="") as stream:
            cases = [row for row in csv.DictReader(stream) if row["split"] == "test"]
        if len(cases) != 3 or len({row["source_group"] for row in cases}) != 1:
            p.error("Expected three test pairs from the synthetic v3 scene.")
        for case in cases:
            top = read_image(archive, manifest.parent / case["top_file"])
            if top.size != (1672, 941):
                raise ValueError(f"Unexpected top image size {top.size}")
            side = read_image(archive, manifest.parent / case["side_file"])
            views = []
            for rotation, image in (
                (0, top), (90, top.transpose(Image.Transpose.ROTATE_90)),
                (270, top.transpose(Image.Transpose.ROTATE_270)),
            ):
                det = model.predict(image, imgsz=960, conf=.15, device=args.device, verbose=False)[0]
                views.append(assign_top(det, rotation))
            top_slots = vote_top(views)
            for slot, (observed, confidence) in top_slots.items():
                expected = "fuse_" + case[f"slot{slot}_expected_color"].strip().lower()
                true_top = name_for_slot(case, slot)
                true_seating = {"fully_seated": "SEATED", "partial": "PARTIAL",
                                "not_applicable": "NA"}[case[f"slot{slot}_insertion"]]
                original, _ = views[0][slot]
                seat, probability = edge_seating(side_crop(side, slot), fail2)
                observed_final = observed
                top_asked = observed == "REVIEW" and vlm_id is not None and not args.no_top_vlm
                top_answer, top_raw, top_ms = "", "", None
                if top_asked:
                    crop = top_crop(top, slot)
                    crop.save(args.out / f"{case['sample_id']}_s{slot}_top.png")
                    try:
                        top_answer, top_raw, top_ms = ask(url, vlm_id, crop, TOP_PROMPT, TOP_CODES)
                    except (URLError, KeyError, IndexError, TimeoutError, ValueError) as error:
                        top_answer, top_raw = "ERROR", str(error)
                    observed_final = top_label(top_answer)
                asked = observed_final.startswith("fuse_") and seat == "REVIEW" and vlm_id is not None
                answer, raw, elapsed = "", "", None
                final_seat = seat
                if asked:
                    crop = side_crop(side, slot, padded=True)
                    crop.save(args.out / f"{case['sample_id']}_s{slot}_side.png")
                    try:
                        answer, raw, elapsed = ask(url, vlm_id, crop, PROMPT, VLM_CODES)
                    except (URLError, KeyError, IndexError, TimeoutError, ValueError) as error:
                        answer, raw = "ERROR", str(error)
                    if answer in {"PARTIAL", "SEATED"}:
                        final_seat = answer
                row = {
                    "case": case["sample_id"], "slot": slot, "truth": verdict(true_top, expected, true_seating),
                    "edge_original": verdict(original, expected, seat), "edge": verdict(observed, expected, seat),
                    "final": verdict(observed_final, expected, final_seat),
                    "top_truth": true_top, "top_original": original, "top_pred": observed,
                    "top_final": observed_final, "top_confidence": confidence,
                    "top_0": views[0][slot][0], "top_90": views[1][slot][0], "top_270": views[2][slot][0],
                    "top_vlm_called": top_asked, "top_vlm_answer": top_answer,
                    "top_vlm_raw": top_raw, "top_vlm_ms": top_ms,
                    "true_seating": true_seating, "edge_seating": seat, "partial_score": probability,
                    "vlm_called": asked, "vlm_answer": answer, "vlm_raw": raw, "vlm_ms": elapsed,
                }
                results.append(row)
                print(f"{row['case']} s{slot} | GT {row['truth']} | edge {row['edge']} "
                      f"| VLM {answer or '-'} | final {row['final']}", flush=True)
    with (args.out / "slots.csv").open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(results[0]))
        writer.writeheader()
        writer.writerows(results)
    product_rows = []
    for case in cases:
        sample_rows = [row for row in results if row["case"] == case["sample_id"]]
        product = {"case": case["sample_id"]}
        for column in ("truth", "edge_original", "edge", "final"):
            codes = {part for row in sample_rows for part in row[column].split("+")} - {"PASS"}
            product[column] = "+".join(sorted(codes)) or "PASS"
        product_rows.append(product)
    summary = {
        "scope": "three shared-source synthetic test pairs; no PASS product",
        "model": str(args.model), "vlm": vlm_id,
        "top_original": score(results, "top_original", "top_truth"),
        "top_rotated": score(results, "top_pred", "top_truth"),
        "top_plus_vlm": score(results, "top_final", "top_truth"),
        "edge_original": score(results, "edge_original", "truth"),
        "top_review_subset": review_top_summary(results),
        "edge": score(results, "edge", "truth"),
        "review_subset": review_summary(results),
        "edge_plus_vlm": score(results, "final", "truth"),
        "product_edge_original": score(product_rows, "edge_original", "truth"),
        "product_edge": score(product_rows, "edge", "truth"),
        "product_edge_plus_vlm": score(product_rows, "final", "truth"),
        "products": product_rows,
    }
    payload = json.dumps(summary, indent=2)
    (args.out / "summary.json").write_text(payload + "\n", encoding="utf-8")
    print(payload)


if __name__ == "__main__":
    main()
