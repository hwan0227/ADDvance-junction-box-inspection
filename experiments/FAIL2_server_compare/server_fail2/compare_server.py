"""Compare FAIL2 thresholds using the original pilot and a separate camera test."""
import argparse
import contextlib
import json
from pathlib import Path
from types import SimpleNamespace

from inspect_mic import read_csv, render
from run_fail2 import run, score, write_csv

HERE = Path(__file__).resolve().parent
NORMAL_MAX = .20
BASELINE = .80
CANDIDATE = .60
METRICS = ("labeled_slots", "true_positive", "false_positive", "true_negative",
           "false_negative_as_ok", "review_on_partial", "review_on_normal",
           "partial_recall_including_review")


def classify(value, threshold):
    if not value:
        return "REVIEW"
    probability = float(value)
    return "FAIL2" if probability >= threshold else ("OK" if probability <= NORMAL_MAX else "REVIEW")


def evaluate_pilot():
    pilot = read_csv(HERE / "pilot_oof.csv")
    return {str(t): score([{"truth": r["actual_partial"],
                            "prediction": classify(r["partial_probability"], t)}
                           for r in pilot]) for t in (BASELINE, CANDIDATE)}


def camera_run(args, threshold, name):
    output = args.out / name
    settings = SimpleNamespace(archive=args.archive, manifest=args.manifest, model=args.model,
                               out=output, min_confidence=1-NORMAL_MAX, partial_threshold=threshold)
    with (args.out / f"{name}.log").open("w", encoding="utf-8") as log, contextlib.redirect_stdout(log):
        run(settings)
    summary = json.loads((output / "summary.json").read_text(encoding="utf-8"))
    render(output, read_csv(output / "photos.csv"), read_csv(output / "slots.csv"), summary)
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--model", type=Path, default=Path("runs/fail2_pilot/model.json"))
    parser.add_argument("--manifest", type=Path, default=HERE / "camera44_visual_truth.csv")
    args = parser.parse_args()
    pilot = evaluate_pilot()
    args.out.mkdir(parents=True, exist_ok=False)
    comparisons = [{"dataset": "pilot_oof", "threshold": t,
                    **{key: pilot[str(t)][key] for key in METRICS}} for t in (BASELINE, CANDIDATE)]
    for t, name in ((BASELINE, "original_080"), (CANDIDATE, "candidate_060")):
        summary = camera_run(args, t, name)
        comparisons.append({"dataset": "camera44_visual", "threshold": t,
                            **{key: summary["scoring"][key] for key in METRICS}})
    write_csv(args.out / "compare.csv", comparisons)
    for row in comparisons:
        print("{dataset} {threshold:.2f} | 불량 검출 {true_positive} | 정상 오탐 {false_positive} | "
              "불량→정상 {false_negative_as_ok} | 불량→재검토 {review_on_partial} | "
              "정상→재검토 {review_on_normal}".format(**row))
    print("비교표:", args.out / "compare.csv")
    print("기존 HTML:", args.out / "original_080" / "report.html")
    print("후보 HTML:", args.out / "candidate_060" / "report.html")


if __name__ == "__main__":
    main()
