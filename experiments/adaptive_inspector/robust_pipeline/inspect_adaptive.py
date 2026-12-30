#!/usr/bin/env python3
"""Compare single-view YOLO and combine rotation evidence for each physical slot."""
import argparse
import json
import time
from collections import Counter
from pathlib import Path

from PIL import Image, ImageOps

from inspect_pairs import (
    HERE, SLOTS, adjudicate, assign_top, calibration_for, class_map,
    elapsed, live_boxes, read_json, read_manifest, reports,
)
from inspect_slots import inspect_slots, valid_rating

ANGLES = (0, 90, 270)


def observations_for(by_angle, number, preferred):
    views = [preferred, *(angle for angle in ANGLES if angle != preferred)]
    hits = {
        angle: sorted(by_angle[angle][number]["top_candidates"],
                      key=lambda hit: hit["confidence"], reverse=True)
        for angle in views
    }
    # Several boxes from the same view count as at most one vote.
    votes = {}
    for angle, candidates in hits.items():
        alternatives = list(dict.fromkeys(hit["label"] for hit in candidates))
        if len(alternatives) == 1:
            votes[angle] = candidates[0]
        elif len(alternatives) > 1:
            # Preserve ambiguous hits for diagnosis and skip their vote.
            continue
    counts = Counter(hit["label"] for hit in votes.values())
    fuse_votes = [hit for hit in votes.values() if hit["label"] != "empty_slot"]
    preferred_vote = votes.get(preferred)
    label = None
    state = "unknown"
    reason = "회전 결과 충돌 또는 유효 탐지 부족"
    if counts:
        winner, support = counts.most_common(1)[0]
        if support >= 2 and winner == "empty_slot" and not any(
            any(hit["label"] != "empty_slot" for hit in candidates)
            for candidates in hits.values()
        ):
            label, state, reason = winner, "empty", "두 방향 이상에서 빈 슬롯 확인"
        elif support >= 2 and winner != "empty_slot":
            label, state, reason = winner, "present", "두 방향 이상에서 동일 퓨즈 색상 탐지"
        elif len(fuse_votes) >= 2:
            state, reason = "present", "장착 확인 · 퓨즈 색상 충돌"
        elif preferred_vote and preferred_vote["label"] != "empty_slot" and (
            preferred_vote["confidence"] >= 0.8
            and all(not candidates or {h["label"] for h in candidates} == {preferred_vote["label"]}
                    for candidates in hits.values())
        ):
            label, state, reason = preferred_vote["label"], "present", "정규 방향에서 높은 탐지 점수 · 충돌 없음"
    confidence = max((hit["confidence"] for hit in votes.values() if hit["label"] == label), default=None)
    return {
        "state": state, "top_label": label, "top_confidence": confidence, "top_reason": reason,
        "top_candidates": [dict(hit, rotation=angle) for angle in views for hit in hits[angle]],
        "rotation_votes": {str(angle): {"label": hit["label"], "confidence": hit["confidence"]}
                           for angle, hit in votes.items()},
        "preferred_rotation": preferred,
    }


def from_cache(root, items):
    result = {}
    for angle in ANGLES:
        payload = read_json(root / f"rot_{angle}" / "pair_report.json")
        if payload["metadata"]["top_rotation"] != angle:
            raise ValueError(f"저장 결과의 회전 각도 불일치: {angle}")
        by_id = {row["case_id"]: row for row in payload["cases"]}
        for item in items:
            row = by_id[item["case_id"]]
            if any(row[view + "_image"] != item[view + "_image"] for view in ("top", "side")):
                raise ValueError(f"저장 결과의 촬영 파일 불일치: {item['case_id']}")
        result[angle] = by_id
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--settings", type=Path, default=HERE / "reference.json")
    parser.add_argument("--calibration", type=Path, default=HERE / "calibration.json")
    parser.add_argument("--manifest", type=Path, default=HERE / "pair_manifest.csv")
    parser.add_argument("--weights", type=Path)
    parser.add_argument("--seat-model", type=Path)
    parser.add_argument("--cache", type=Path)
    parser.add_argument("--device", default="0")
    parser.add_argument("--reference", action="store_true", help="Use provisional reference criteria and slot numbering")
    args = parser.parse_args()
    args.imgsz = 640
    args.top_min_confidence = args.empty_min_confidence = 0.50
    args.candidate_min_confidence = 0.15
    args.seat_min_confidence = 0.80
    args.preview = False
    args.inspector = inspect_slots

    items = read_manifest(args.manifest)
    settings = read_json(args.settings)
    profiles, colors = settings["profiles"], settings["colors"]
    raw_calibration = read_json(args.calibration)
    calibration = {item["case_id"]: calibration_for(raw_calibration[item["case_id"]], item["case_id"])
                   for item in items}
    for product in {item["product_type"] for item in items}:
        ratings = profiles[product]["ratings"]
        inspect_slots(product, ratings, [], "config")
        if any(rating is None for rating in ratings):
            parser.error(f"{product}: 슬롯 기대 정격을 먼저 입력하세요")
    if any(not name.startswith("fuse_") or not valid_rating(rating) for name, rating in colors.items()):
        parser.error("색→정격 값은 실제 퓨즈 표기와 일치하는 양의 정수여야 합니다")
    if not args.reference and any(not cfg.get("confirmed") for cfg in calibration.values()):
        parser.error("실제 판정 모드에서는 케이스별 상단·측면 슬롯 순서 확인이 필요합니다")
    if not args.reference and args.settings.resolve() == (HERE / "reference.json").resolve():
        parser.error("실제 판정 모드에서는 확인한 설정 파일을 --settings로 지정하세요")
    if not args.seat_model or not (args.cache or args.weights):
        parser.error("--seat-model과 함께 --cache 또는 --weights가 필요합니다")
    dataset = args.base / "dataset_ABC"
    cache = from_cache(args.cache, items) if args.cache else None
    from fail2 import predict_slots, read_image

    seat_model = read_json(args.seat_model)
    if not cache:
        from ultralytics import YOLO
        detector = YOLO(str(args.weights))
        names = class_map(detector.names)

    results = {mode: [] for mode in (*ANGLES, "adaptive")}
    for item in items:
        started = time.perf_counter()
        case = item["case_id"]
        cfg = calibration[case]
        top_path = dataset / item["product_type"] / item["top_image"]
        side_path = dataset / item["product_type"] / item["side_image"]
        with Image.open(top_path) as source:
            width, height = ImageOps.exif_transpose(source).size
        first, last = cfg["top_centers"][0], cfg["top_centers"][-1]
        preferred = 90 if abs((last[0] - first[0]) * width) > abs((last[1] - first[1]) * height) else 0
        by_angle, raw_by_angle, top_time = {}, {}, {}
        for angle in ANGLES:
            top_started = time.perf_counter()
            if cache:
                cached_rows = cache[angle][case]["top_raw_boxes"]
                boxes = [(hit["label"], *hit["xywhn"], hit["confidence"]) for hit in cached_rows]
            else:
                args.top_rotation = angle
                boxes, _ = live_boxes(detector, top_path, names, args)
            by_angle[angle] = assign_top(boxes, cfg, (width, height), args, verified=True)
            raw_by_angle[angle] = [{"label": label, "xywhn": [x, y, w, h], "confidence": score}
                                   for label, x, y, w, h, score in boxes]
            top_time[angle] = None if cache else elapsed(top_started)
        side_started = time.perf_counter()
        side = {s["slot"]: s for s in predict_slots(read_image(side_path), cfg["side_roi"],
                cfg["side_order"], seat_model, args.seat_min_confidence)}
        side_ms = elapsed(side_started)

        adaptive = {n: observations_for(by_angle, n, preferred) for n in SLOTS}
        for mode, top in [*by_angle.items(), ("adaptive", adaptive)]:
            context = {
                "notes": ["기준 사진 기반 잠정 판정 · 제품 사양/슬롯 번호 확인 필요"] if args.reference else [],
                "reference_only": args.reference,
                "timing_ms": {"top_wall": None if cache else (
                    round(sum(top_time.values()), 2) if mode == "adaptive" else top_time[mode]),
                    "side_wall": side_ms, "pair_wall": elapsed(started)
                    if not cache and mode == "adaptive" else None},
                "top_raw_boxes_by_rotation": raw_by_angle if mode == "adaptive" else {mode: raw_by_angle[mode]},
            }
            row = adjudicate(item, top, side, profiles, colors, args, True, context)
            if args.reference:
                row["match_ground_truth"] = None
                row["calibration_confirmed"] = False
            results[mode].append(row)
        row = results["adaptive"][-1]
        failures = ", ".join(f'{d["slot"]}번 {d["code"]}' for d in row["defects"]) or "없음"
        print(f'{case} | {"참고 " if args.reference else ""}{row["decision"]} | 오류 {failures} | '
              f'검토 {[r["slot"] for r in row["review_slots"]]}')
        for slot in row["slots"]:
            print(f'  {slot["slot"]}번 | {slot["status"]} | {slot["top_label"] or "—"}'
                  f' | 탐지 {slot["top_confidence"]} | 부분삽입 {slot["side_partial_probability"]}'
                  f' | {slot["top_reason"]}')

    for mode, rows in results.items():
        scored = [r for r in rows if r["match_ground_truth"] is not None]
        metadata = {"mode": f'{"기준 사진 기반 잠정 판정" if args.reference else "확인된 제품 기준"} · {mode}',
                    "reference_only": args.reference, "scored_cases": len(scored),
                    "matched_cases": sum(r["match_ground_truth"] for r in scored),
                    "replayed_top_detections": bool(cache),
                    "counts": dict(Counter(r["decision"] for r in rows))}
        path = args.output / ("adaptive" if mode == "adaptive" else f"rot_{mode}")
        reports(rows, calibration, dataset, path, metadata)
        accuracy = f'정답 일치 {metadata["matched_cases"]}/{len(scored)}' if scored else "정답 대조 미실행"
        print(f'{mode}: {metadata["counts"]} | {accuracy} | {path}')


if __name__ == "__main__":
    main()
