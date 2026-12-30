"""Run the validated FAIL2 threshold configuration on the two new side photos."""
import argparse
import json
from pathlib import Path

from inspect_mic import read_csv, render
from run_fail2 import run

HERE = Path(__file__).resolve().parent

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--model", required=True, type=Path)
parser.add_argument("--out", required=True, type=Path)
args = parser.parse_args()
args.archive = HERE / "side.zip"
args.manifest = HERE / "side.csv"
args.min_confidence = .80
args.partial_threshold = .60
run(args)
summary = json.loads((args.out / "summary.json").read_text(encoding="utf-8"))
render(args.out, read_csv(args.out / "photos.csv"), read_csv(args.out / "slots.csv"), summary)
print("HTML:", args.out / "report.html")
