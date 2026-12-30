"""Summarize live inference at fixed rotations using original image slot coordinates."""
import csv
import json
import sys
from collections import Counter
from pathlib import Path


def main(root):
    angles = (0, 90, 270)
    reports = {}
    for angle in angles:
        file = root / "rot_{}".format(angle) / "pair_report.json"
        report = json.loads(file.read_text(encoding="utf-8"))
        if report["metadata"]["top_rotation"] != angle:
            raise ValueError("Wrong angle in {}".format(file))
        reports[angle] = {row["case_id"]: row for row in report["cases"]}
    if any(set(reports[a]) != set(reports[0]) for a in angles):
        raise ValueError("Case IDs differ across runs.")

    rows = []
    fields = ("case_id", "slot", "rotation_deg", "top_class", "top_confidence",
              "side_partial_probability", "slot_status", "decision", "defect_codes",
              "defect_slots", "review_slots", "expected_rating", "observed_rating",
              "top_reason", "review_reasons", "ground_truth")
    for case in reports[0]:
        for angle in angles:
            record = reports[angle][case]
            for slot in record["slots"]:
                rows.append(dict(zip(fields, (
                    case, slot["slot"], angle, slot["top_label"], slot["top_confidence"],
                    slot["side_partial_probability"], slot["status"], record["decision"],
                    "+".join(record["defect_codes"]), ",".join(map(str, sorted({d["slot"] for d in record["defects"]}))),
                    ",".join(str(r["slot"]) for r in record["review_slots"]),
                    slot["expected_rating"], slot.get("rating"), slot["top_reason"],
                    " | ".join(slot["review_reasons"]), record["ground_truth"],
                ))))
    with (root / "rotation_comparison.csv").open("w", newline="", encoding="utf-8-sig") as file:
        writer = csv.DictWriter(file, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)

    for angle, cases in reports.items():
        labels = Counter(s["top_label"] or "unknown" for r in cases.values() for s in r["slots"])
        print("{}° | 노랑 {} | 빈 슬롯 {} | 미확인 {} | 판정 {}".format(
            angle, labels["fuse_yellow"], labels["empty_slot"], labels["unknown"],
            dict(Counter(record["decision"] for record in cases.values()))))
    for case in ("A_01", "C_03"):
        if case not in reports[0]:
            continue
        print(case)
        for angle in angles:
            record = reports[angle][case]
            print("  {}° | 판정 {} | 상단 {} | 노랑 raw {}".format(
                angle, record["decision"],
                [(s["slot"], s["top_label"], s["top_confidence"]) for s in record["slots"]],
                [round(b["confidence"], 4) for b in record["top_raw_boxes"] if b["label"] == "fuse_yellow"]))
    print("비교 CSV:", root / "rotation_comparison.csv")


if __name__ == "__main__":
    main(Path(sys.argv[1]))
