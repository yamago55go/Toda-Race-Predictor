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
    issues = []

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

                row = {
                    "date": date,
                    "race": race,
                    "boat": int(anchor["text"]),
                    "class": cell(
                        words, 75, 90, y + 1
                    ),
                    "registration": cell(
                        words, 94, 113, y + 0.5
                    ),
                    "name": cell(
                        words, 120, 205, y + 2
                    ),
                    "branch": cell(
                        words, 210, 230, y
                    ),
                    "age": cell(
                        words, 232, 248, y - 1
                    ),
                    "f_l": cell(
                        words, 251, 268, y
                    ),
                    "avg_st": cell(
                        words, 270, 287, y + 3
                    ),
                    "national_win_rate": cell(
                        words, 289, 308, y + 1
                    ),
                    "national_2ren": cell(
                        words, 308, 328, y + 1
                    ),
                    "national_3ren": cell(
                        words, 328, 350, y + 1
                    )
                }

                rows.append(row)

    checks = []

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

            for key, maximum in [
                ("national_win_rate", 10),
                ("national_2ren", 100),
                ("national_3ren", 100)
            ]:
                try:
                    value = float(row[key])
                    if not 0 <= value <= maximum:
                        raise ValueError()
                except ValueError:
                    problems.append(
                        f"Boat {boat}: {key}"
                    )

            try:
                age = int(row["age"])
                if not 15 <= age <= 80:
                    raise ValueError()
            except ValueError:
                problems.append(
                    f"Boat {boat}: age"
                )

            try:
                st = float(row["avg_st"])
                if not 0 <= st <= 50:
                    raise ValueError()
            except ValueError:
                problems.append(
                    f"Boat {boat}: avg_st"
                )

        checks.append({
            "race": race,
            "entries": len(entries),
            "structural_check": not problems,
            "problems": problems
        })

    return rows, checks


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

    rows, checks = parse(pages, args.date)

    out = args.output_dir or source.parent
    out.mkdir(parents=True, exist_ok=True)

    fields = [
        "date", "race", "boat", "class",
        "registration", "name", "branch",
        "age", "f_l", "avg_st",
        "national_win_rate",
        "national_2ren", "national_3ren"
    ]

    with (out / "racecard.csv").open(
        "w", newline="", encoding="utf-8-sig"
    ) as f:
        writer = csv.DictWriter(
            f, fieldnames=fields
        )
        writer.writeheader()
        writer.writerows(rows)

    report = {
        "date": args.date,
        "parsed_entries": len(rows),
        "race_checks": checks,
        "approved_for_predictions": False
    }

    result = json.dumps(
        report, ensure_ascii=False, indent=2
    )

    (out / "racecard_validation.json").write_text(
        result, encoding="utf-8"
    )

    print(result)


if __name__ == "__main__":
    main()
