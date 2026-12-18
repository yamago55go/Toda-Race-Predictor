#!/usr/bin/env python3
import argparse
import csv
import json
import math
from datetime import datetime
from pathlib import Path


FIELDS = {
    "national_win_rate": "全国勝率",
    "local_win_rate": "当地勝率",
    "avg_st": "全国平均ST",
    "motor_2ren": "モーター2連対率"
}


def convert_value(row, field):
    raw = str(
        row.get(field, "")
    ).strip().replace("%", "")

    if raw in ("", "-", "－", "—"):
        if field in (
            "local_win_rate",
            "avg_st"
        ):
            return ""

        raise ValueError(
            f"Missing value: {field}"
        )

    value = float(raw)

    if not math.isfinite(value):
        raise ValueError(
            f"Invalid value: {field}"
        )

    if field == "avg_st":
        if not 0 <= value <= 50:
            raise ValueError(
                f"Invalid ST: {value}"
            )

        return f"{value / 100:.2f}"

    if field == "motor_2ren":
        if not 0 <= value <= 100:
            raise ValueError(
                f"Invalid motor rate: {value}"
            )

        return f"{value:.1f}"

    if not 0 <= value <= 10:
        raise ValueError(
            f"Invalid win rate: {value}"
        )

    return f"{value:.2f}"


def export_day(folder):
    date_raw = folder.name

    date = datetime.strptime(
        date_raw, "%Y%m%d"
    ).strftime("%Y-%m-%d")

    source = (
        folder / "racecard_enriched.csv"
    )

    if not source.exists():
        source = folder / "racecard.csv"

    with source.open(
        encoding="utf-8-sig",
        newline=""
    ) as f:
        rows = list(csv.DictReader(f))

    if len(rows) != 72:
        raise ValueError(
            f"{date}: Expected 72 rows"
        )

    races = {}

    for row in rows:
        race = int(row["race"])
        boat = int(row["boat"])

        if not 1 <= race <= 12:
            raise ValueError(
                f"Invalid race: {race}"
            )

        if not 1 <= boat <= 6:
            raise ValueError(
                f"Invalid boat: {boat}"
            )

        races.setdefault(race, {})

        if boat in races[race]:
            raise ValueError(
                f"Duplicate: {race}R {boat}"
            )

        races[race][boat] = row

    if set(races) != set(range(1, 13)):
        raise ValueError(
            f"{date}: Missing races"
        )

    headers = [
        "レース日",
        "レース場コード",
        "レース回",
        "レースコード"
    ]

    for boat in range(1, 7):
        for target in FIELDS.values():
            headers.append(
                f"艇{boat}_{target}"
            )

    exported = []
    missing = []

    for race in range(1, 13):
        boats = races[race]

        if set(boats) != set(range(1, 7)):
            raise ValueError(
                f"{date} {race}R: Missing boats"
            )

        card = {
            "レース日": date,
            "レース場コード": "02",
            "レース回": str(race),
            "レースコード": (
                date_raw
                + "02"
                + f"{race:02d}"
            )
        }

        for boat in range(1, 7):
            row = boats[boat]

            for field, target in FIELDS.items():
                value = convert_value(
                    row, field
                )

                card[
                    f"艇{boat}_{target}"
                ] = value

                if value == "":
                    missing.append({
                        "date": date,
                        "race": race,
                        "boat": boat,
                        "name": row.get(
                            "name", ""
                        ),
                        "field": field
                    })

        exported.append(card)

    output = (
        folder / f"ver36_{date_raw}.csv"
    )

    with output.open(
        "w",
        encoding="utf-8",
        newline=""
    ) as f:
        writer = csv.DictWriter(
            f, fieldnames=headers
        )

        writer.writeheader()
        writer.writerows(exported)

    with output.open(
        encoding="utf-8",
        newline=""
    ) as f:
        checked = list(csv.DictReader(f))

    if checked != exported:
        raise ValueError(
            f"{date}: CSV verification failed"
        )

    return {
        "date": date,
        "file": output.name,
        "races": len(exported),
        "boats": len(rows),
        "columns": len(headers),
        "missing_values": missing
    }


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

    if not 1 <= len(folders) <= 6:
        raise ValueError(
            "Expected 1 to 6 days"
        )

    days = []

    for folder in folders:
        days.append(
            export_day(folder)
        )

    summary = {
        "status": "passed",
        "format": "Ver36 race_cards",
        "total_days": len(days),
        "total_races": sum(
            d["races"] for d in days
        ),
        "total_boats": sum(
            d["boats"] for d in days
        ),
        "total_missing_values": sum(
            len(d["missing_values"])
            for d in days
        ),
        "prediction_logic_changed": False,
        "days": days
    }

    result = json.dumps(
        summary,
        ensure_ascii=False,
        indent=2
    )

    (
        root / "ver36_export_validation.json"
    ).write_text(
        result,
        encoding="utf-8"
    )

    print(result)


if __name__ == "__main__":
    main()
