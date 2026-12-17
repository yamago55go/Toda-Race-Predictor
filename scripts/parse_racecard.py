#!/usr/bin/env python3
import argparse
import csv
import json
import re
import unicodedata
from pathlib import Path


def normalize(text):
    return unicodedata.normalize("NFKC", text)


def cell(words, x0, x1, y, tolerance=4):
    selected = [
        w for w in words
        if x0 <= w["x0"] < x1
        and abs(w["top"] - y) <= tolerance
    ]
    selected.sort(key=lambda w: w["x0"])
    return normalize(
        "".join(w["text"] for w in selected)
    ).strip()


def parse(pages, date):
    rows = []

    for page in pages:
        scale = 841.68 / page["width"]

        words = [
            {
                "text": normalize(w["text"]),
                "x0": w["x0"] * scale,
                "top": w["top"] * scale
            }
            for w in page["words"]
        ]

        headers = sorted(
            [
                w for w in words
                if 120 <= w["x0"] <= 145
                and re.fullmatch(
                    r"(?:[1-9]|1[0-2])R",
                    w["text"]
                )
            ],
            key=lambda w: w["top"]
        )

        for i, header in enumerate(headers):
            race = int(header["text"][:-1])
            start = header["top"]

            end = (
                headers[i + 1]["top"]
                if i + 1 < len(headers)
                else start + 145
            )

            anchors = sorted(
                [
                    w for w in words
                    if 55 <= w["x0"] <= 65
                    and start < w["top"] < end
                    and re.fullmatch(
                        r"[1-6]", w["text"]
                    )
                ],
                key=lambda w: w["top"]
            )

            for anchor in anchors:
                y = anchor["top"]

                def get(x0, x1, dy=0, tol=4):
                    return cell(
                        words, x0, x1,
                        y + dy, tol
                    )

                row = {
                    "date": date,
                    "race": race,
                    "boat": int(anchor["text"]),
                    "class": get(75, 90, 1),
                    "registration": get(94, 113, 0.5),
                    "name": get(120, 205, 2),
                    "branch": get(210, 230),
                    "age": get(232, 248, -1),
                    "f_l": get(251, 268),
                    "avg_st": get(270, 287, 3),

                    "national_win_rate": get(
                        289, 308, 1
                    ),
                    "national_2ren": get(
                        308, 328, 1
                    ),
                    "national_3ren": get(
                        328, 350, 1
                    ),

                    "local_win_rate": get(
                        289, 308, 11
                    ),
                    "local_2ren": get(
                        308, 328, 11
                    ),
                    "local_3ren": get(
                        328, 344, 11
                    ),

                    "motor_number": get(
                        484, 502, 4
                    ),
                    "motor_win_rate": get(
                        502, 516, 1
                    ),
                    "motor_2ren": get(
                        502, 523, 11
                    ),

                    "boat_number": get(
                        563, 580, 4
                    ),
                    "boat_win_rate": get(
                        580, 600, 1
                    ),
                    "boat_2ren": get(
                        580, 600, 11
                    ),

                    "previous_venue": get(
                        349, 382, 1
                    ),
                    "previous_results": get(
                        349, 382, 11
                    ),

                    "meeting_results_raw": get(
                        602, 768, 1
                    ),
                    "meeting_results_lower_raw": get(
                        602, 768, 11
                    )
                }

                for course in range(1, 7):
                    x = 424 + (course - 1) * 9.72

                    row[f"course_{course}_starts"] = get(
                        x, x + 9.72, 1
                    )

                    row[f"course_{course}_top3"] = get(
                        x, x + 9.72, 11
                    )

                rows.append(row)

    return rows


def validate(rows):
    checks = []
    missing = []

    rate_fields = [
        "national_win_rate",
        "national_2ren",
        "national_3ren",
        "local_win_rate",
        "local_2ren",
        "local_3ren",
        "motor_win_rate",
        "motor_2ren",
        "boat_win_rate",
        "boat_2ren"
    ]

    for race in range(1, 13):
        entries = [
            r for r in rows
            if r["race"] == race
        ]

        problems = []

        if sorted(
            r["boat"] for r in entries
        ) != [1, 2, 3, 4, 5, 6]:
            problems.append("Invalid boat count")

        for row in entries:
            boat = row["boat"]

            if not re.fullmatch(
                r"\d{4}", row["registration"]
            ):
                problems.append(
                    f"Boat {boat}: registration"
                )

            if row["class"] not in (
                "A1", "A2", "B1", "B2"
            ):
                problems.append(
                    f"Boat {boat}: class"
                )

            if not row["name"]:
                problems.append(
                    f"Boat {boat}: name"
                )

            try:
                age = int(row["age"])
                if not 15 <= age <= 80:
                    raise ValueError()
            except ValueError:
                problems.append(
                    f"Boat {boat}: age"
                )

            st = row["avg_st"]

            if st in ("-", "−", "―"):
                missing.append({
                    "race": race,
                    "boat": boat,
                    "name": row["name"],
                    "field": "avg_st"
                })
                row["avg_st"] = ""
            else:
                try:
                    if not 0 <= float(st) <= 50:
                        raise ValueError()
                except ValueError:
                    problems.append(
                        f"Boat {boat}: avg_st"
                    )

            for key in rate_fields:
                value = row[key]

                if value in ("-", "−", "―"):
                    missing.append({
                        "race": race,
                        "boat": boat,
                        "name": row["name"],
                        "field": key
                    })
                    row[key] = ""
                    continue

                maximum = (
                    10 if key.endswith("win_rate")
                    else 100
                )

                try:
                    if key.endswith("win_rate"):
                        pattern = r"\d{1,2}\.\d{2}"
                    else:
                        pattern = r"\d{1,3}\.\d"

                    if not re.fullmatch(
                        pattern, value
                    ):
                        raise ValueError()

                    if not 0 <= float(value) <= maximum:
                        raise ValueError()

                except ValueError:
                    problems.append(
                        f"Boat {boat}: {key}"
                    )

            for key in (
                "motor_number",
                "boat_number"
            ):
                try:
                    if not 1 <= int(row[key]) <= 999:
                        raise ValueError()
                except ValueError:
                    problems.append(
                        f"Boat {boat}: {key}"
                    )

            for prefix in (
                "national", "local"
            ):
                try:
                    if float(
                        row[f"{prefix}_2ren"]
                    ) > float(
                        row[f"{prefix}_3ren"]
                    ):
                        problems.append(
                            f"Boat {boat}: {prefix} rate order"
                        )
                except ValueError:
                    pass

            for course in range(1, 7):
                try:
                    starts = int(
                        row[f"course_{course}_starts"]
                    )
                    top3 = int(
                        row[f"course_{course}_top3"]
                    )

                    if not 0 <= top3 <= starts:
                        raise ValueError()

                except ValueError:
                    problems.append(
                        f"Boat {boat}: course {course}"
                    )

        checks.append({
            "race": race,
            "entries": len(entries),
            "structural_check": not problems,
            "problems": problems
        })

    return checks, missing


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("input", type=Path)
    parser.add_argument("--date", required=True)
    parser.add_argument(
        "--output-dir", type=Path
    )
    args = parser.parse_args()

    source = args.input

    if source.name == "extracted.txt":
        source = source.with_name(
            "coordinates.json"
        )

    pages = json.loads(
        source.read_text(encoding="utf-8")
    )

    rows = parse(pages, args.date)
    checks, missing = validate(rows)

    out = args.output_dir or source.parent
    out.mkdir(parents=True, exist_ok=True)

    if rows:
        with (out / "racecard.csv").open(
            "w",
            newline="",
            encoding="utf-8-sig"
        ) as f:
            writer = csv.DictWriter(
                f,
                fieldnames=list(rows[0].keys())
            )
            writer.writeheader()
            writer.writerows(rows)

    report = {
        "date": args.date,
        "parsed_entries": len(rows),
        "passed_races": sum(
            c["structural_check"]
            for c in checks
        ),
        "missing_values": missing,
        "race_checks": checks,
        "approved_for_predictions": False
    }

    result = json.dumps(
        report,
        ensure_ascii=False,
        indent=2
    )

    (out / "racecard_validation.json").write_text(
        result,
        encoding="utf-8"
    )

    print(result)


if __name__ == "__main__":
    main()
