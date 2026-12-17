#!/usr/bin/env python3
import argparse
import json
import re
import unicodedata
from datetime import date, timedelta
from pathlib import Path


WEEKDAYS = "月火水木金土日"


def normalize(text):
    return unicodedata.normalize(
        "NFKC", text
    )


def format_date(value):
    return value.strftime("%Y%m%d")


def detect_meeting(text):
    text = normalize(text)

    lines = [
        line.strip()
        for line in text.splitlines()
        if line.strip()
    ][:30]

    race_date = None
    meeting_name = None

    date_pattern = (
        r"^(20\d{2})\s*年\s*"
        r"(\d{1,2})\s*月\s*"
        r"(\d{1,2})\s*日"
    )

    for i, line in enumerate(lines):
        match = re.search(
            date_pattern, line
        )

        if match:
            year, month, day = map(
                int, match.groups()
            )

            race_date = date(
                year, month, day
            )

            if i > 0:
                meeting_name = re.sub(
                    r"\s{2,}戸\s*$",
                    "",
                    lines[i - 1]
                ).strip()

            break

    if race_date is None:
        raise ValueError(
            "Race date not found"
        )

    if not meeting_name:
        raise ValueError(
            "Meeting name not found"
        )

    schedule_line = None
    day_label = None

    for line in lines:
        label = re.search(
            r"(初日|最終日|[1-6]\s*日目)",
            line
        )

        first_date = re.search(
            r"\d{1,2}\s*/\s*\d{1,2}",
            line
        )

        if label and first_date:
            day_label = re.sub(
                r"\s+", "", label.group(1)
            )

            schedule_line = line[
                first_date.start():
            ]

            break

    if schedule_line is None:
        raise ValueError(
            "Meeting schedule not found"
        )

    pattern = (
        r"(?:(\d{1,2})\s*/\s*)?"
        r"(\d{1,2})\s*"
        r"\(([月火水木金土日])\)"
    )

    tokens = re.findall(
        pattern, schedule_line
    )

    if not 1 <= len(tokens) <= 6:
        raise ValueError(
            "Invalid meeting length"
        )

    if not tokens[0][0]:
        raise ValueError(
            "First month not found"
        )

    if day_label == "初日":
        day_number = 1

    elif day_label == "最終日":
        day_number = len(tokens)

    else:
        day_number = int(
            day_label.replace("日目", "")
        )

    if not 1 <= day_number <= len(tokens):
        raise ValueError(
            "Invalid meeting day"
        )

    start_date = race_date - timedelta(
        days=day_number - 1
    )

    schedule = []

    for i, token in enumerate(tokens):
        month_text, day_text, weekday = token

        expected = start_date + timedelta(
            days=i
        )

        if month_text:
            if int(month_text) != expected.month:
                raise ValueError(
                    "Schedule month mismatch"
                )

        if int(day_text) != expected.day:
            raise ValueError(
                "Schedule day mismatch"
            )

        if weekday != WEEKDAYS[
            expected.weekday()
        ]:
            raise ValueError(
                "Schedule weekday mismatch"
            )

        schedule.append(
            format_date(expected)
        )

    if schedule[day_number - 1] != format_date(
        race_date
    ):
        raise ValueError(
            "Race date mismatch"
        )

    return {
        "meeting_name": meeting_name,
        "race_date": format_date(race_date),
        "start_date": schedule[0],
        "end_date": schedule[-1],
        "meeting_day": day_number,
        "meeting_length": len(schedule),
        "day_label": day_label,
        "schedule": schedule
    }


def save_json(path, data):
    path.write_text(
        json.dumps(
            data,
            ensure_ascii=False,
            indent=2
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

    files = sorted(
        root.glob("*/extracted.txt")
    )

    if not files:
        raise ValueError(
            "No extracted PDF data found"
        )

    if len(files) > 6:
        raise ValueError(
            "Maximum 6 PDF dates"
        )

    results = []
    errors = []

    for path in files:
        try:
            text = path.read_text(
                encoding="utf-8"
            )

            info = detect_meeting(text)

            if info["race_date"] != path.parent.name:
                raise ValueError(
                    "Folder date mismatch"
                )

            save_json(
                path.parent / "meeting_info.json",
                info
            )

            results.append(info)

        except Exception as error:
            errors.append({
                "file": str(path),
                "error": str(error)
            })

    signatures = {
        (
            item["meeting_name"],
            tuple(item["schedule"])
        )
        for item in results
    }

    if len(signatures) > 1:
        errors.append({
            "error": "Different meetings detected"
        })

    dates = [
        item["race_date"]
        for item in results
    ]

    if len(dates) != len(set(dates)):
        errors.append({
            "error": "Duplicate race dates"
        })

    passed = (
        not errors
        and len(results) == len(files)
        and len(signatures) == 1
    )

    first = results[0] if results else {}

    summary = {
        "status": (
            "passed" if passed else "failed"
        ),
        "meeting_name": (
            first.get("meeting_name")
            if passed else None
        ),
        "start_date": (
            first.get("start_date")
            if passed else None
        ),
        "end_date": (
            first.get("end_date")
            if passed else None
        ),
        "meeting_length": (
            first.get("meeting_length")
            if passed else None
        ),
        "imported_days": len(results),
        "schedule": (
            first.get("schedule", [])
            if passed else []
        ),
        "days": results,
        "errors": errors
    }

    save_json(
        root / "meeting_detection.json",
        summary
    )

    print(json.dumps(
        summary,
        ensure_ascii=False,
        indent=2
    ))

    if not passed:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
