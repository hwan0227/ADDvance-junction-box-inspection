#!/usr/bin/env python3
"""Join top-view YOLO detections and side-view seating observations, then run the existing rules."""
import argparse
import csv
import json
import importlib.util
import math
import os
import time
from collections import Counter
from html import escape
from pathlib import Path
from urllib.parse import quote

from PIL import Image, ImageOps

from inspect_slots import inspect_slots as bundled_inspector, valid_rating

HERE = Path(__file__).resolve().parent
SLOTS = (1, 2, 3, 4)
CODES = ("PASS", "FAIL1", "FAIL2", "FAIL3", "UNEXPECTED_FUSE", "REVIEW")


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def elapsed(start):
    return round((time.perf_counter() - start) * 1000, 2)


def read_manifest(path):
    with path.open(newline="", encoding="utf-8-sig") as file:
        rows = list(csv.DictReader(file))
    ids = [row["case_id"] for row in rows]
    if not ids or len(set(ids)) != len(ids):
        raise ValueError("Manifest must contain unique case IDs.")
    for row in rows:
        if row["product_type"] not in ("A", "B", "C"):
            raise ValueError("Expected a product profile A, B, or C.")
        if any(Path(row[view + "_image"]).name != row[view + "_image"] or
               not row[view + "_image"] for view in ("top", "side")):
            raise ValueError("Image columns must contain plain filenames.")
    return rows


def calibration_for(config, case):
    points = config["top_centers"]
    roi = config["side_roi"]
    if (len(points) != 4 or len({tuple(p) for p in points}) != 4
            or any(len(p) != 2 or not all(0 <= x <= 1 for x in p) for p in points)
            or len(roi) != 4 or not (0 <= roi[0] < roi[2] <= 1 and 0 <= roi[1] < roi[3] <= 1)
            or any(sorted(config[v + "_order"]) != list(SLOTS) for v in ("top", "side"))):
        raise ValueError("{}: invalid ROI, slot centers, or slot order".format(case))
    return config


def class_map(model_names):
    names = model_names.items() if isinstance(model_names, dict) else enumerate(model_names)
    result = {int(i): str(name) for i, name in names}
    if "empty_slot" not in result.values() or not any(n.startswith("fuse_") for n in result.values()):
        raise ValueError("Checkpoint metadata must contain empty_slot and fuse_* classes.")
    return result


def cached_boxes(path, names):
    if not path.is_file():
        return [], "탐지 TXT 없음"
    boxes = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        cls, x, y, width, height, *scores = line.split()
        if len(scores) != 1:
            raise ValueError("{}: save_conf=True 형식이 필요합니다.".format(path))
        coords = tuple(map(float, (x, y, width, height, scores[0])))
        if not all(math.isfinite(a) and 0 <= a <= 1 for a in coords) or min(coords[2:4]) <= 0:
            raise ValueError("{}: invalid YOLO box".format(path))
        boxes.append((names[int(cls)], *coords))
    return boxes, None


def restore_top_box(coords, rotation):
    x, y, width, height = coords
    if rotation == 90:
        return 1 - y, x, height, width
    if rotation == 270:
        return y, 1 - x, height, width
    return x, y, width, height


def live_boxes(detector, image, names, args):
    source = str(image)
    if args.top_rotation:
        with Image.open(image) as frame:
            source = ImageOps.exif_transpose(frame).convert("RGB").rotate(args.top_rotation, expand=True)
    result = detector.predict(source=source, imgsz=args.imgsz, device=args.device,
                              conf=min(args.top_min_confidence, args.empty_min_confidence,
                                       args.candidate_min_confidence),
                              batch=1, verbose=False)[0]
    boxes = result.boxes
    if boxes is None:
        return [], result.speed
    rows = [(names[int(cls)], *restore_top_box(coords, args.top_rotation), float(conf))
            for cls, coords, conf in
            zip(boxes.cls.cpu().tolist(), boxes.xywhn.cpu().tolist(), boxes.conf.cpu().tolist())]
    return rows, result.speed


def assign_top(boxes, config, size, args, verified):
    centers = [(x * size[0], y * size[1]) for x, y in config["top_centers"]]
    candidates = [[] for _ in SLOTS]
    for label, x, y, width, height, score in boxes:
        if label == "empty_slot":
            if score < args.empty_min_confidence:
                continue
        elif not label.startswith("fuse_") or score < args.top_min_confidence:
            continue
        distances = []
        for index, (cx, cy) in enumerate(centers):
            a, b = centers[max(0, index - 1)], centers[min(3, index + 1)]
            length = math.hypot(b[0] - a[0], b[1] - a[1])
            pitch = length / (2 if 0 < index < 3 else 1)
            ux, uy = (b[0] - a[0]) / length, (b[1] - a[1]) / length
            dx, dy = x * size[0] - cx, y * size[1] - cy
            along, across = abs(dx * ux + dy * uy), abs(dx * uy - dy * ux)
            if along <= 0.46 * pitch and across <= 0.65 * pitch:
                distances.append((math.hypot(along, across) / pitch, index))
        if len(distances) == 1:
            candidates[distances[0][1]].append({
                "label": label, "confidence": round(score, 5), "xywhn": [x, y, width, height],
            })
    rows = {}
    for number, hits in zip(config["top_order"], candidates):
        best_by_class = {hit["label"]: hit for hit in sorted(hits, key=lambda a: a["confidence"])}
        state = "unknown"
        label = None
        confidence = None
        reason = "상단 유효 탐지 없음"
        if len(best_by_class) > 1:
            reason = "동일 슬롯의 상단 클래스 충돌"
        elif best_by_class:
            hit = next(iter(best_by_class.values()))
            label, confidence = hit["label"], hit["confidence"]
            state = "empty" if label == "empty_slot" else "present"
            reason = "상단 " + label
        if not verified:
            state = "unknown"
            reason += " / 물리 슬롯 방향 미확인"
        rows[number] = {"state": state, "top_label": label, "top_confidence": confidence,
                        "top_candidates": hits, "top_reason": reason}
    return rows


def inspect_case(item, config, detector, names, seat_model, profiles, colors, args, dataset, output):
    product, case = item["product_type"], item["case_id"]
    paths = {view: dataset / product / item[view + "_image"] for view in ("top", "side")}
    verified = config.get("confirmed") is True or args.confirm_calibration
    notes = []
    started = time.perf_counter()
    top_ms = None
    top_speed = None
    boxes = []
    with Image.open(paths["top"]) as source:
        size = ImageOps.exif_transpose(source).size
    if args.preview:
        notes.append("보정 확인 모드 · 추론 생략")
    elif args.saved_labels:
        label_file = output.parent / ("abc_" + product) / "labels" / (paths["top"].stem + ".txt")
        boxes, note = cached_boxes(label_file, names)
        if note:
            notes.append(note)
    else:
        top_started = time.perf_counter()
        boxes, top_speed = live_boxes(detector, paths["top"], names, args)
        top_ms = elapsed(top_started)
    top = assign_top(boxes, config, size, args, verified)

    side = {}
    side_ms = None
    if not args.preview:
        from fail2 import predict_slots, read_image
        side_started = time.perf_counter()
        side = {row["slot"]: row for row in predict_slots(read_image(paths["side"]), config["side_roi"],
                config["side_order"], seat_model, args.seat_min_confidence)}
        side_ms = elapsed(side_started)

    return adjudicate(item, top, side, profiles, colors, args, verified, {
        "candidate_boxes": len(boxes),
        "top_raw_boxes": [{"label": name, "xywhn": [x, y, w, h], "confidence": score}
                          for name, x, y, w, h, score in boxes],
        "timing_ms": {"top_wall": top_ms, "yolo": top_speed, "side_wall": side_ms,
                      "pair_wall": elapsed(started) if not (args.saved_labels or args.preview) else None},
        "notes": notes,
    })


def adjudicate(item, top, side, profiles, colors, args, verified, context):
    product, case = item["product_type"], item["case_id"]
    observations = []
    details = {}
    ratings = profiles[product]["ratings"]
    for number in SLOTS:
        evidence = top[number]
        observed = {"slot": number, "state": evidence["state"]}
        side_row = side.get(number, {})
        if observed["state"] == "present":
            observed["rating"] = colors.get(evidence["top_label"])
            observed["seated"] = side_row.get("seated")
        observations.append(observed)
        details[number] = {**observed, **evidence, "expected_rating": ratings[number - 1],
                           "side_seated": side_row.get("seated"),
                           "side_partial_probability": side_row.get("partial_probability")}

    ruling = args.inspector(product, ratings, observations, case)
    slots = []
    for number in SLOTS:
        defects = [d["code"] for d in ruling["defects"] if d["slot"] == number]
        review = [r for r in ruling["review_slots"] if r["slot"] == number]
        reasons = [reason for entry in review for reason in entry["reasons"]]
        slots.append({**details[number], "status": "+".join(defects) or ("REVIEW" if review else "PASS"),
                      "review_reasons": reasons})
    gt = (item.get("confirmed_ground_truth") or "").strip()
    gt = gt if gt and all(code in CODES for code in gt.split("+")) else None
    display = "+".join(ruling["defect_codes"]) or ruling["result"]
    return {**ruling, "product_id": product, "case_id": case, "decision": display,
            "missing_slots": [d["slot"] for d in ruling["defects"] if d["code"] == "FAIL1"],
            "incorrect_slots": [d["slot"] for d in ruling["defects"] if d["code"] in ("FAIL3", "UNEXPECTED_FUSE")],
            "partial_slots": [d["slot"] for d in ruling["defects"] if d["code"] == "FAIL2"],
            "candidate_side_partial_slots": sorted(n for n, s in side.items() if s["seated"] is False),
            "slots": slots, "observations": observations, "calibration_confirmed": verified, "ground_truth": gt,
            "match_ground_truth": (set(gt.split("+")) == set(display.split("+"))
                                   if gt and not args.preview and verified else None),
            "top_image": item["top_image"], "side_image": item["side_image"],
            **context, "notes": context["notes"] + ([item["notes"]] if item.get("notes") else [])}


def format_number(value):
    return "—" if value is None else str(value)


def image_panel(path, output, role, config, rows):
    url = quote(Path(os.path.relpath(path, output)).as_posix(), safe="/")
    shapes = []
    if role == "top":
        marks = [(n, x, y) for n, (x, y) in zip(config["top_order"], config["top_centers"])]
    else:
        left, top, right, bottom = config["side_roi"]
        pitch = (right - left) / 4
        shapes.append('<rect x="{}" y="{}" width="{}" height="{}" class="roi"/>'.format(
            left * 1000, top * 1000, (right - left) * 1000, (bottom - top) * 1000))
        marks = [(n, left + (i + 0.5) * pitch, (top + bottom) / 2)
                 for i, n in enumerate(config["side_order"])]
    for number, x, y in marks:
        status = rows[number]["status"]
        color = "#c62828" if status.startswith(("FAIL", "UNEXPECTED")) else (
            "#a46a00" if status == "REVIEW" else "#1f7f53")
        shapes.append('<circle cx="{0}" cy="{1}" r="20" fill="{2}" fill-opacity=".86"/>'
                      '<text x="{0}" y="{1}" dy="7" text-anchor="middle">{3}</text>'.format(
                          x * 1000, y * 1000, color, number))
    return ('<figure><figcaption>' + ("상단" if role == "top" else "측면") +
            ' · ' + escape(path.name) + '</figcaption><div class="overlay"><img src="' + url +
            '" alt="' + role + '"><svg viewBox="0 0 1000 1000" preserveAspectRatio="none">' +
            "".join(shapes) + '</svg></div></figure>')


def reports(records, calibration, dataset, output, metadata):
    output.mkdir(parents=True, exist_ok=True)
    (output / "pair_report.json").write_text(json.dumps({"metadata": metadata, "cases": records},
        ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    fields = ("case_id", "product_id", "result", "decision", "defect_reason", "missing_slots", "incorrect_slots",
              "partial_slots", "review_slots", "ground_truth", "match_ground_truth", "top_ms",
              "side_ms", "pair_ms", "slot_details")
    with (output / "pair_report.csv").open("w", newline="", encoding="utf-8-sig") as file:
        writer = csv.DictWriter(file, fieldnames=fields)
        writer.writeheader()
        for row in records:
            data = {k: row[k] for k in fields if k in row}
            for key in ("missing_slots", "incorrect_slots", "partial_slots", "review_slots"):
                data[key] = json.dumps(data[key], ensure_ascii=False)
            timing = row["timing_ms"]
            writer.writerow({**data, "top_ms": timing["top_wall"], "side_ms": timing["side_wall"],
                             "pair_ms": timing["pair_wall"],
                             "slot_details": json.dumps(row["slots"], ensure_ascii=False)})

    sections = []
    for row in records:
        case, product = row["case_id"], row["product_id"]
        slots = {slot["slot"]: slot for slot in row["slots"]}
        panels = "".join(image_panel(dataset / product / row[view + "_image"],
                                     output, view, calibration[case], slots) for view in ("top", "side"))
        slot_rows = []
        for slot in row["slots"]:
            cells = [slot["slot"], slot["state"], slot["top_label"], slot["top_confidence"],
                     slot["side_partial_probability"], slot["expected_rating"], slot.get("rating"), slot["status"],
                     " / ".join([slot["top_reason"], *slot["review_reasons"]])]
            slot_rows.append("<tr>" + "".join("<td>" + escape(format_number(v)) + "</td>" for v in cells) + "</tr>")
        timing = row["timing_ms"]
        sections.append("<article><h2>{} · {} <small>{}</small></h2>"
                        "<p>정답 {} · 총 {} ms · 상단 {} ms · 측면 {} ms</p>"
                        "<div class='views'>{}</div>"
                        "<table><thead><tr><th>슬롯</th><th>상태</th><th>상단 클래스</th><th>탐지 점수</th>"
                        "<th>부분 삽입 점수</th><th>기대 A</th><th>관측 A</th><th>판정</th><th>근거</th>"
                        "</tr></thead><tbody>{}</tbody></table><p>{}</p></article>".format(
                            escape(case), escape(row["decision"]),
                            "방향 확인" if row["calibration_confirmed"] else "번호는 방향 확인 전 후보",
                            escape(format_number(row["ground_truth"])), format_number(timing["pair_wall"]),
                            format_number(timing["top_wall"]), format_number(timing["side_wall"]),
                            panels, "".join(slot_rows), escape(" · ".join(row["notes"]))))
    css = """body{font:15px system-ui,sans-serif;max-width:1150px;margin:24px auto;padding:0 14px;color:#172331;background:#f3f5f7}
article{background:white;padding:16px;margin:14px 0;border:1px solid #d6dde3;border-radius:8px}
.views{display:grid;grid-template-columns:repeat(auto-fit,minmax(255px,1fr));gap:16px}figure{margin:0}
img{display:block;width:100%}.overlay{position:relative}.overlay svg{position:absolute;inset:0;width:100%;height:100%}
.roi{fill:none;stroke:#facc15;stroke-width:2;vector-effect:non-scaling-stroke}svg text{font:bold 27px system-ui;fill:white}
table{width:100%;border-collapse:collapse}td,th{padding:6px;border-bottom:1px solid #d6dde3;text-align:left}small{font-size:13px;color:#586779}"""
    (output / "pair_report.html").write_text(
        '<!doctype html><html lang="ko"><meta charset="utf-8"><title>ADDvance 검사</title><style>' + css +
        '</style><h1>ADDvance 상단·측면 검사</h1><p>검사 ' + str(len(records)) +
        '쌍 · ' + escape(metadata["mode"]) + ' · 정답 대조 가능 ' + str(metadata["scored_cases"]) +
        '쌍</p>' + "".join(sections) + '</html>\n', encoding="utf-8")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base", type=Path, default=Path.home() / "addvance")
    parser.add_argument("--profiles", type=Path)
    parser.add_argument("--engine", type=Path, help="Optional deployed inspect_slots.py")
    parser.add_argument("--calibration", type=Path, default=HERE / "calibration.json")
    parser.add_argument("--color-ratings", type=Path, default=HERE / "color_ratings.json")
    parser.add_argument("--seat-model", type=Path)
    parser.add_argument("--weights", type=Path)
    parser.add_argument("--class-names", type=Path, help="Optional checkpoint model.names export, cached mode only")
    parser.add_argument("--device", default="0")
    parser.add_argument("--imgsz", type=int, default=640)
    parser.add_argument("--top-rotation", type=int, choices=(0, 90, 270), default=0)
    parser.add_argument("--candidate-min-confidence", type=float, default=1.0)
    parser.add_argument("--output-dir", type=Path)
    parser.add_argument("--top-min-confidence", type=float, default=0.50)
    parser.add_argument("--empty-min-confidence", type=float, default=0.50)
    parser.add_argument("--seat-min-confidence", type=float, default=0.80)
    parser.add_argument("--confirm-calibration", action="store_true")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--saved-labels", action="store_true")
    mode.add_argument("--preview", action="store_true", help="Review geometry without running models")
    args = parser.parse_args()
    try:
        if not (0 < args.top_min_confidence <= 1 and 0 < args.empty_min_confidence <= 1
                and 0.5 < args.seat_min_confidence < 1):
            raise ValueError("Invalid confidence thresholds.")
        if not 0 < args.candidate_min_confidence <= 1:
            raise ValueError("Invalid candidate confidence threshold.")
        if args.top_rotation and (args.preview or args.saved_labels):
            raise ValueError("--top-rotation requires live YOLO inference.")
        args.base = args.base.expanduser().resolve()
        args.inspector = bundled_inspector
        deployed_engine = args.engine or args.base / "slot_profiles" / "inspect_slots.py"
        if args.engine or deployed_engine.is_file():
            spec = importlib.util.spec_from_file_location("deployed_inspect_slots", deployed_engine)
            module = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(module)
            args.inspector = module.inspect_slots
        dataset = args.base / "dataset_ABC"
        output = args.output_dir or args.base / "results" / "integrated"
        manifest = HERE / "pair_manifest.csv"
        if (dataset / "pair_manifest.csv").is_file():
            manifest = dataset / "pair_manifest.csv"
        items = read_manifest(manifest)
        raw_calibration = read_json(args.calibration)
        calibration = {i["case_id"]: calibration_for(raw_calibration[i["case_id"]], i["case_id"]) for i in items}
        profile_path = args.profiles or args.base / "slot_profiles" / "profiles.json"
        profiles = ({"A": {"ratings": [None] * 4}, "B": {"ratings": [None] * 4},
                     "C": {"ratings": [None] * 4}} if args.preview else read_json(profile_path))
        for product in {row["product_type"] for row in items}:
            args.inspector(product, profiles[product]["ratings"], [], "configuration-check")
        colors = read_json(args.color_ratings)
        if any(not k.startswith("fuse_") or not valid_rating(v) for k, v in colors.items()):
            raise ValueError("Color mappings must be verified fuse class to positive integer amperage.")
        detector, names, seat_model = None, {}, None
        if not args.preview:
            seat_model = read_json(args.seat_model or args.base / "runs" / "fail2_pilot" / "model.json")
            if args.saved_labels and args.class_names:
                names = class_map(read_json(args.class_names))
            else:
                from ultralytics import YOLO
                detector = YOLO(str(args.weights or args.base / "models" / "best.pt"))
                names = class_map(detector.names)
        records = [inspect_case(i, calibration[i["case_id"]], detector, names, seat_model, profiles,
                                colors, args, dataset, output) for i in items]
        scored = [row for row in records if row["match_ground_truth"] is not None]
        mode_name = "보정 미리보기" if args.preview else ("저장된 YOLO 라벨" if args.saved_labels else "실시간 YOLO 추론")
        metadata = {"mode": mode_name, "class_names": names, "case_count": len(records),
                    "top_rotation": args.top_rotation,
                    "engine": str(deployed_engine) if args.inspector is not bundled_inspector else "bundled",
                    "missing_profile_slots": {
                        k: [i for i, v in enumerate(profile["ratings"], 1) if v is None]
                        for k, profile in profiles.items()},
                    "unmapped_fuse_classes": sorted(n for n in names.values()
                                                    if n.startswith("fuse_") and n not in colors),
                    "scored_cases": len(scored), "matched_cases": sum(row["match_ground_truth"] for row in scored),
                    "decision_counts": dict(Counter(row["decision"] for row in records)),
                    "top_min_confidence": args.top_min_confidence,
                    "empty_min_confidence": args.empty_min_confidence,
                    "seat_min_confidence": args.seat_min_confidence}
        reports(records, calibration, dataset, output, metadata)
    except (OSError, ValueError, TypeError, KeyError, ImportError) as error:
        parser.exit(1, "Error: {}\n".format(error))
    for row in records:
        print("{} | {} | 불량 {} | 검토 {}".format(row["case_id"], row["decision"],
              sorted({d["slot"] for d in row["defects"]}), [r["slot"] for r in row["review_slots"]]))
    if not args.preview:
        print("프로파일 미설정 슬롯:", metadata["missing_profile_slots"])
        print("정격 매핑 미설정 클래스:", metadata["unmapped_fuse_classes"])
    print("Reports:", output)


if __name__ == "__main__":
    main()
