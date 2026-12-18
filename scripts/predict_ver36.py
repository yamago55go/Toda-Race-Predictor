#!/usr/bin/env python3
import argparse
import csv
import json
import math
from itertools import permutations
from pathlib import Path


VERSION = 36
MIN_MASS = 0.15

FIRST_COURSE = [
    1.00, 0.75, 0.54,
    0.36, 0.20, 0.11
]

SECOND_COURSE = [
    0.82, 1.00, 0.84,
    0.64, 0.43, 0.28
]

THIRD_COURSE = [
    0.72, 0.88, 1.00,
    0.90, 0.74, 0.58
]


def norm(value, low, high):
    return max(
        0.0,
        min(
            1.0,
            (value - low) / (high - low)
        )
    )


def number(
    row, key, low, high,
    default=None, missing=None
):
    raw = str(
        row.get(key, "")
    ).strip().replace("%", "")

    if raw in ("", "-", "－", "—"):
        if default is None:
            raise ValueError(
                f"Missing value: {key}"
            )

        if missing is not None:
            missing.append({
                "field": key,
                "original": raw,
                "replacement": default
            })

        return float(default)

    value = float(raw)

    if not math.isfinite(value):
        raise ValueError(
            f"Invalid value: {key}"
        )

    if not low <= value <= high:
        raise ValueError(
            f"Out of range: {key}={value}"
        )

    return value


def make_boat(row):
    boat = int(row["boat"])
    missing = []

    if not 1 <= boat <= 6:
        raise ValueError(
            "Invalid boat number"
        )

    national = number(
        row, "national_win_rate", 0, 10
    )

    local = number(
        row,
        "local_win_rate",
        0, 10,
        default=0,
        missing=missing
    )

    avg_st = number(
        row,
        "avg_st",
        0, 50,
        default=17,
        missing=missing
    ) / 100

    motor = number(
        row, "motor_2ren", 0, 100
    )

    n = norm(national, 3, 8)
    l = norm(local, 3, 8)
    st = norm(0.24 - avg_st, 0, 0.14)
    m = norm(motor, 15, 55)

    ex = 0.5

    fc = FIRST_COURSE[boat - 1]
    sc = SECOND_COURSE[boat - 1]
    tc = THIRD_COURSE[boat - 1]

    first = (
        0.30 * n
        + 0.20 * l
        + 0.20 * st
        + 0.12 * m
        + 0.08 * ex
        + 0.10 * fc
    )

    second = (
        0.24 * n
        + 0.22 * l
        + 0.14 * st
        + 0.17 * m
        + 0.09 * ex
        + 0.14 * sc
    )

    third = (
        0.20 * n
        + 0.18 * l
        + 0.10 * st
        + 0.20 * m
        + 0.10 * ex
        + 0.22 * tc
    )

    return {
        "boat": boat,
        "name": row.get("name", ""),
        "national": national,
        "local": local,
        "avg_st": avg_st,
        "motor": motor,
        "st_score": st,
        "first": first,
        "second": second,
        "third": third,
        "missing_values": missing
    }


def make_combinations(boats):
    ranked = []

    for a, b, c in permutations(
        boats, 3
    ):
        score = (
            a["first"]
            * b["second"]
            * c["third"]
        )

        ranked.append({
            "key": (
                f'{a["boat"]}-'
                f'{b["boat"]}-'
                f'{c["boat"]}'
            ),
            "a": a["boat"],
            "b": b["boat"],
            "c": c["boat"],
            "score": score
        })

    ranked.sort(
        key=lambda x: x["score"],
        reverse=True
    )

    if len(ranked) != 120:
        raise ValueError(
            "Invalid combination count"
        )

    return ranked


def make_features(boats, ranked):
    first_scores = sorted(
        boats,
        key=lambda b: b["first"],
        reverse=True
    )

    total = sum(
        x["score"] for x in ranked
    )

    top = ranked[:10]

    head_counts = {}

    for item in top:
        head = item["a"]

        head_counts[head] = (
            head_counts.get(head, 0) + 1
        )

    head = top[0]["a"]

    hb = next(
        b for b in boats
        if b["boat"] == head
    )

    stbest = sorted(
        boats,
        key=lambda b: b["st_score"],
        reverse=True
    )[0]["boat"]

    gap = (
        first_scores[0]["first"]
        - first_scores[1]["first"]
    ) / max(
        0.001,
        first_scores[0]["first"]
    )

    mass = sum(
        x["score"] for x in top
    ) / (total or 1)

    conc = max(
        head_counts.values()
    ) / 10

    head1 = int(head == 1)
    agree = int(head == stbest)

    m1 = (
        1.5 * gap
        + 1.1 * mass
        + 0.8 * conc
        + 0.35 * head1
        + 0.35 * agree
        + 0.2 * hb["st_score"]
    )

    return {
        "gap": gap,
        "mass": mass,
        "conc": conc,
        "head": head,
        "head1": head1,
        "agree": agree,
        "st": hb["st_score"],
        "local": norm(
            hb["local"], 3, 8
        ),
        "motor": norm(
            hb["motor"], 15, 55
        ),
        "m1": m1
    }


def make_thresholds(values):
    values = sorted(
        values,
        reverse=True
    )

    def at(p):
        index = min(
            len(values) - 1,
            max(
                0,
                math.ceil(
                    len(values) * p
                ) - 1
            )
        )

        return values[index]

    return {
        "S": at(0.15),
        "A": at(0.45),
        "B": at(0.70)
    }


def grade_m1(value, thresholds):
    if value >= thresholds["S"]:
        return "S"

    if value >= thresholds["A"]:
        return "A"

    if value >= thresholds["B"]:
        return "B"

    return "skip"


def load_races(folder):
    path = folder / "racecard_enriched.csv"

    if not path.exists():
        path = folder / "racecard.csv"

    with path.open(
        encoding="utf-8-sig",
        newline=""
    ) as f:
        rows = list(csv.DictReader(f))

    if len(rows) != 72:
        raise ValueError(
            f"Invalid row count: {folder.name}"
        )

    races = {}

    for row in rows:
        race = int(row["race"])

        races.setdefault(
            race, []
        ).append(row)

    if set(races) != set(range(1, 13)):
        raise ValueError(
            "Invalid race numbers"
        )

    return races


def analyze_day(folder):
    races = load_races(folder)
    results = []

    for race, rows in sorted(
        races.items()
    ):
        try:
            rows = sorted(
                rows,
                key=lambda r: int(r["boat"])
            )

            boats = [
                make_boat(row)
                for row in rows
            ]

            if [
                b["boat"] for b in boats
            ] != list(range(1, 7)):
                raise ValueError(
                    "Invalid boat numbers"
                )

            ranked = make_combinations(
                boats
            )

            feat = make_features(
                boats, ranked
            )

            missing_count = sum(
                len(b["missing_values"])
                for b in boats
            )

            results.append({
                "date": folder.name,
                "race": race,
                "status": "calculated",
                "boats": boats,
                "features": feat,
                "top10": ranked[:10],
                "missing_value_count": (
                    missing_count
                ),
                "combination_count": (
                    len(ranked)
                )
            })

        except Exception as error:
            results.append({
                "date": folder.name,
                "race": race,
                "status": "review_required",
                "error": str(error)
            })

    return results


def apply_judgment(race, history):
    if race["status"] != "calculated":
        race["rank"] = "unavailable"
        race["battle"] = None
        return

    feat = race["features"]

    race["mass_pass"] = (
        feat["mass"] >= MIN_MASS
    )

    race["head1_pass"] = (
        feat["head1"] == 1
    )

    race["local_pass"] = (
        feat["local"] >= 0.55
    )

    values = [
        x["features"]["m1"]
        for x in history
        if x["date"] < race["date"]
        and x["status"] == "calculated"
    ][:300]

    race["history_count"] = len(values)

    if len(values) < 200:
        race["rank"] = "unrated"
        race["battle"] = None

        race["judgment_status"] = (
            "insufficient_history"
        )

        return

    thresholds = make_thresholds(
        values
    )

    rank = grade_m1(
        feat["m1"],
        thresholds
    )

    battle = (
        rank in ("S", "A")
        and race["head1_pass"]
        and race["local_pass"]
        and race["mass_pass"]
    )

    race["rank"] = rank
    race["battle"] = battle
    race["thresholds"] = thresholds

    race["judgment_status"] = (
        "calculated"
    )


def save_json(path, data):
    path.write_text(
        json.dumps(
            data,
            ensure_ascii=False,
            indent=2,
            allow_nan=False
        ),
        encoding="utf-8"
    )


def main():
    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--input",
        type=Path,
        default="data/imported"
    )

    args = parser.parse_args()
    root = args.input

    folders = sorted(
        p.parent
        for p in root.glob(
            "*/racecard.csv"
        )
    )

    if not folders:
        raise ValueError(
            "No racecard data found"
        )

    all_races = []

    for folder in folders:
        all_races.extend(
            analyze_day(folder)
        )

    history = sorted(
        all_races,
        key=lambda x: (
            -int(x["date"]),
            x["race"]
        )
    )

    for race in all_races:
        apply_judgment(
            race, history
        )

    policy = {
        "local_win_rate": 0,
        "avg_st_seconds": 0.17,
        "national_win_rate": (
            "review_required"
        ),
        "motor_2ren": (
            "review_required"
        )
    }

    for folder in folders:
        races = [
            r for r in all_races
            if r["date"] == folder.name
        ]

        save_json(
            folder / "prediction_ver36.json",
            {
                "version": VERSION,
                "revision": "36-pdf-r2",
                "date": folder.name,
                "experimental": True,
                "missing_value_policy": policy,
                "races": races
            }
        )

    calculated = [
        r for r in all_races
        if r["status"] == "calculated"
    ]

    errors = [
        r for r in all_races
        if r["status"] != "calculated"
    ]

    missing_counts = {
        "local_win_rate": 0,
        "avg_st": 0
    }

    missing_details = []

    for race in calculated:
        for boat in race["boats"]:
            for item in boat["missing_values"]:
                field = item["field"]

                missing_counts[field] = (
                    missing_counts.get(field, 0)
                    + 1
                )

                missing_details.append({
                    "date": race["date"],
                    "race": race["race"],
                    "boat": boat["boat"],
                    "name": boat["name"],
                    **item
                })

    summary = {
        "version": VERSION,
        "revision": "36-pdf-r2",
        "total_days": len(folders),
        "total_races": len(all_races),
        "calculated_races": len(calculated),
        "review_required": len(errors),

        "total_combinations": sum(
            r["combination_count"]
            for r in calculated
        ),

        "unrated_races": sum(
            r.get("rank") == "unrated"
            for r in all_races
        ),

        "battle_races": sum(
            r.get("battle") is True
            for r in all_races
        ),

        "races_with_missing_values": sum(
            r["missing_value_count"] > 0
            for r in calculated
        ),

        "missing_value_policy": policy,
        "missing_value_counts": missing_counts,
        "total_filled_values": sum(
            missing_counts.values()
        ),

        "errors": errors,
        "approved_for_predictions": False
    }

    save_json(
        root / "prediction_ver36_summary.json",
        summary
    )

    save_json(
        root / "prediction_ver36_missing_values.json",
        {
            "policy": policy,
            "counts": missing_counts,
            "details": missing_details
        }
    )

    print(json.dumps(
        summary,
        ensure_ascii=False,
        indent=2
    ))


if __name__ == "__main__":
    main()
