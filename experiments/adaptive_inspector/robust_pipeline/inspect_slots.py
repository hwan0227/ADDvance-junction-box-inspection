"""Evaluate four fuse slots against a selected product profile."""

import argparse
import json
from pathlib import Path
from uuid import uuid4

ROOT = Path(__file__).resolve().parent
PRODUCTS = ("A", "B", "C")
REASONS = {
    "FAIL1": "퓨즈 누락",
    "FAIL2": "퓨즈 삽입 불량",
    "FAIL3": "정격 불일치",
    "UNEXPECTED_FUSE": "빈 슬롯에 퓨즈가 장착됨",
}
REVIEW = "REVIEW"


def valid_rating(value):
    return type(value) is int and value > 0


def inspect_slots(product, ratings, observations, inspection_id):
    if not isinstance(ratings, list) or len(ratings) != 4 or any(
        value not in (None, "empty") and not valid_rating(value) for value in ratings
    ):
        raise ValueError(f"{product}: ratings must contain four positive integers, nulls or empty strings written as 'empty'")
    if not isinstance(observations, list):
        raise ValueError("Observations must be a JSON array.")

    by_slot = {}
    for observation in observations:
        if not isinstance(observation, dict):
            raise ValueError("Each observation must be a JSON object.")
        slot = observation.get("slot")
        state = observation.get("state")
        rating = observation.get("rating")
        seated = observation.get("seated")
        if type(slot) is not int or slot not in range(1, 5) or slot in by_slot:
            raise ValueError("Slot IDs must be unique integers from 1 to 4.")
        if state not in ("present", "empty", "unknown"):
            raise ValueError(f"Slot {slot}: invalid state.")
        if rating is not None and not valid_rating(rating):
            raise ValueError(f"Slot {slot}: rating must be a positive integer or null.")
        if seated is not None and type(seated) is not bool:
            raise ValueError(f"Slot {slot}: seated must be true, false or null.")
        if state != "present" and (rating is not None or seated is not None):
            raise ValueError(f"Slot {slot}: rating and seated require state='present'.")
        by_slot[slot] = observation

    defects = []
    review = []
    for slot, expected in enumerate(ratings, 1):
        observation = by_slot.get(slot, {})
        state = observation.get("state", "unknown")
        rating = observation.get("rating")
        seated = observation.get("seated")
        codes = []
        needs_review = []
        if expected is None:
            needs_review.append("기대 정격 미설정")
        elif state == "unknown":
            needs_review.append("장착 여부 미확인")
        elif expected == "empty":
            if state == "present":
                codes.append("UNEXPECTED_FUSE")
        elif state == "empty":
            codes.append("FAIL1")
        else:
            if seated is False:
                codes.append("FAIL2")
            elif seated is None:
                needs_review.append("삽입 상태 미확인")

            if rating is None:
                needs_review.append("정격 미확인")
            elif rating != expected:
                codes.append("FAIL3")

        for code in codes:
            defects.append({"slot": slot, "code": code, "reason": REASONS[code],
                            "expected_rating": expected, "observed_rating": rating})
        if needs_review:
            review.append({"slot": slot, "reasons": needs_review})

    if defects:
        result = "FAIL"
        reason = ", ".join(dict.fromkeys(item["reason"] for item in defects))
    elif review:
        result, reason = REVIEW, "재검사 필요"
    else:
        result, reason = "PASS", "해당 없음"
    return {"inspection_id": inspection_id, "product": product, "result": result,
            "defect_reason": reason, "defect_codes": list(dict.fromkeys(
                item["code"] for item in defects)), "defects": defects,
            "review_slots": review}


def run_demo():
    # Temporary test inputs. These are never written to profiles.json.
    reference = [10, 5, 10, 5]
    observations = [{"slot": slot, "state": "present", "rating": rating, "seated": True}
                    for slot, rating in enumerate(reference, 1)]
    cases = [
        ("A", "same ratings", reference, observations),
        ("B", "wrong ratings", [5, 10, 10, 5], observations),
        ("C", "unconfigured", [None] * 4, observations),
        ("A", "missing fuse", reference, [{"slot": 1, "state": "empty"}, *observations[1:]]),
        ("A", "not fully seated", reference,
         [{**observations[0], "seated": False}, *observations[1:]]),
        ("A", "unverified seating", reference,
         [{**observations[0], "seated": None}, *observations[1:]]),
    ]
    return [{**inspect_slots(product, ratings, items, uuid4().hex),
             "demo_case": label} for product, label, ratings, items in cases]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--demo", action="store_true", help="Run six simulated cases.")
    parser.add_argument("--product", choices=(*PRODUCTS, "all"), default="all")
    parser.add_argument("--profiles", type=Path, default=ROOT / "profiles.json")
    parser.add_argument("--observed", type=Path, default=ROOT / "observed.json")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()

    try:
        if args.demo:
            rows = run_demo()
            output = args.output or ROOT / "demo_results.json"
        else:
            profiles = json.loads(args.profiles.read_text(encoding="utf-8-sig"))
            observed = json.loads(args.observed.read_text(encoding="utf-8-sig"))
            products = PRODUCTS if args.product == "all" else (args.product,)
            rows = [inspect_slots(product, profiles[product]["ratings"], observed, uuid4().hex)
                    for product in products]
            output = args.output or ROOT / "inspection_results.json"

        output.write_text(json.dumps(rows, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    except (OSError, ValueError, TypeError, KeyError) as error:
        parser.exit(1, f"Error: {error}\n")

    for row in rows:
        code = "+".join(row["defect_codes"]) or row["result"]
        case = row.get("demo_case", row["defect_reason"])
        slots = ",".join(str(defect["slot"]) for defect in row["defects"])
        print(f"{row['product']} | {code} | {case}" + (f" | slots={slots}" if slots else ""))
    print(f"JSON: {output}")


if __name__ == "__main__":
    main()
