#!/usr/bin/env python3
import argparse
import csv
import json
import re
import unicodedata
from datetime import datetime
from pathlib import Path


SPECIAL_RANKS = (
    "F", "L", "転", "落",
    "失", "欠", "妨", "不", "エ"
)


def normalize(text):
    return unicodedata.normalize(
        "NFKC", text
    ).strip()


def read_json(path):
    return json.loads(
        path.read_text(encoding="utf-8")
    )


def prepare_words(page):
    scale = 841.68 / page["width"]
    words = []

    for w in page["words"]:
        text = normalize(w["text"])
        x0 = w["x0"] * scale
        x1 = w["x1"] * scale
        top = w["top"] * scale

        match = re.fullmatch(
            r"(\d{2})([転エ])",
            text
        )

        if (
            match
            and 610 <= x0 <= 750
        ):
            words.append({
                "text": match.group(1),
                "x0": x0,
                "top": top
            })

            words.append({
                "text": match.group(2),
                "x0": x1 - 8.64,
                "top": top
            })

        else:
            words.append({
                "text": text,
                "x0": x0,
                "top": top
            })

    return words


def get_cell(words, x0, x1, y, tol=4):
    selected = [
        w for w in words
        if x0 <= w["x0"] < x1
        and abs(w["top"] - y) <= tol
    ]

    selected.sort(
        key=lambda w: w["x0"]
    )

    return "".join(
        w["text"] for w in selected
    )


def parse_result(words, x, y):
    rank = get_cell(
        words, x - 2.5, x + 6, y
    )

    course = get_cell(
        words, x + 6, x + 13, y
    )

    st = get_cell(
        words, x + 13, x + 21, y
    )

    if not rank and not course and not st:
        return None

    valid_rank = (
        re.fullmatch(r"[1-6]", rank)
        or rank in SPECIAL_RANKS
    )

    valid_course = re.fullmatch(
        r"[1-6]", course
    )

    valid_st = re.fullmatch(
        r"\d{2}", st
    )

    valid = bool(
        valid_rank
        and valid_course
        and valid_st
    )

    return {
        "rank": rank,
        "course": course,
        "st_raw": st,
        "valid": valid
    }


def parse_coordinates(pages, day_number):
    results = {}

    for page in pages:
        words = prepare_words(page)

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
                boat = int(anchor["text"])
                y = anchor["top"]

                records = []

                for day in range(
                    1, day_number
                ):
                    x = (
                        602.4
                        + (day - 1) * 24.47
                    )

                    for slot, dy in (
                        (1, 1),
                        (2, 11)
                    ):
                        result = parse_result(
                            words, x, y + dy
                        )

                        if result is not None:
                            result["day"] = day
                            result["slot"] = slot

                            records.append(
                                result
                            )

                key = (race, boat)

                if key in results:
                    raise ValueError(
                        f"Duplicate entry: {key}"
                    )

                results[key] = records

    return results


def average(values):
    if not values:
        return ""

    return round(
        sum(values) / len(values), 3
    )


def percentage(count, total):
    if not total:
        return ""

    return round(
        count / total * 100, 2
    )


def calculate(records):
    invalid = [
        r for r in records
        if not r["valid"]
    ]

    valid = [
        r for r in records
        if r["valid"]
    ]

    finished = [
        r for r in valid
        if r["rank"].isdigit()
    ]

    ranks = [
        int(r["rank"])
        for r in finished
    ]

    starts = [
        int(r["st_raw"]) / 100
        for r in finished
    ]

    count = len(valid)

    stats = {
        "meeting_starts": count,
        "meeting_finished": len(finished),
        "meeting_average_rank": average(
            ranks
        ),
        "meeting_win_rate": percentage(
            sum(r == 1 for r in ranks),
            count
        ),
        "meeting_2ren": percentage(
            sum(r <= 2 for r in ranks),
            count
        ),
        "meeting_3ren": percentage(
            sum(r <= 3 for r in ranks),
            count
        ),
        "meeting_average_st": average(
            starts
        ),
        "meeting_abnormal_results": (
            count - len(finished)
        ),
        "meeting_parse_errors": len(
            invalid
        ),
        "meeting_status": (
            "review_required"
            if invalid
            else "parsed"
            if records
            else "no_history"
        )
    }

    for course in range(1, 7):
        course_records = [
            r for r in valid
            if r["course"] == str(course)
        ]

        course_ranks = [
            int(r["rank"])
            for r in course_records
            if r["rank"].isdigit()
        ]

        stats[
            f"meeting_course_{course}_starts"
        ] = len(course_records)

        stats[
            f"meeting_course_{course}_top3"
        ] = sum(
            r <= 3 for r in course_ranks
        )

    if invalid:
        for key in stats:
            if key not in (
                "meeting_status",
                "meeting_parse_errors"
            ):
                stats[key] = ""

    return stats


def process(folder, start_date):
    race_date = datetime.strptime(
        folder.name, "%Y%m%d"
    ).date()

    day_number = (
        race_date - start_date
    ).days + 1

    if not 1 <= day_number <= 6:
        raise ValueError(
            f"Invalid meeting day: {folder.name}"
        )

    pages = read_json(
        folder / "coordinates.json"
    )

    records = parse_coordinates(
        pages, day_number
    )

    with (folder / "racecard.csv").open(
        encoding="utf-8-sig",
        newline=""
    ) as f:
        rows = list(csv.DictReader(f))

    keys = {
        (
            int(row["race"]),
            int(row["boat"])
        )
        for row in rows
    }

    if len(rows) != 72 or len(keys) != 72:
        raise ValueError(
            "Invalid racecard entries"
        )

    if set(records) != keys:
        raise ValueError(
            "Racecard coordinates mismatch"
        )

    details = []
    error_count = 0

    for row in rows:
        key = (
            int(row["race"]),
            int(row["boat"])
        )

        history = records[key]

        stats = calculate(history)

        row["meeting_day"] = day_number
        row.update(stats)

        error_count += stats[
            "meeting_parse_errors"
        ]

        details.append({
            "date": folder.name,
            "race": key[0],
            "boat": key[1],
            "registration": row[
                "registration"
            ],
            "name": row["name"],
            "records": history,
            "stats": stats
        })

    with (
        folder / "racecard_enriched.csv"
    ).open(
        "w",
        encoding="utf-8-sig",
        newline=""
    ) as f:
        writer = csv.DictWriter(
            f,
            fieldnames=list(rows[0].keys())
        )

        writer.writeheader()
        writer.writerows(rows)

    (
        folder / "meeting_results.json"
    ).write_text(
        json.dumps(
            details,
            ensure_ascii=False,
            indent=2
        ),
        encoding="utf-8"
    )

    return {
        "date": folder.name,
        "meeting_day": day_number,
        "entries": len(rows),
        "parsed_records": sum(
            len(d["records"])
            for d in details
        ),
        "parse_errors": error_count,
        "approved_for_predictions": False
    }


def main():
    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--input",
        default="data/imported",
        type=Path
    )

    parser.add_argument(
        "--start-date",
        required=True
    )

    args = parser.parse_args()

    start_date = datetime.strptime(
        args.start_date, "%Y%m%d"
    ).date()

    folders = sorted(
        p.parent
        for p in args.input.glob(
            "*/racecard.csv"
        )
    )

    if not folders:
        raise ValueError(
            "No racecard files found"
        )

    reports = [
        process(folder, start_date)
        for folder in folders
    ]

    errors = sum(
        r["parse_errors"]
        for r in reports
    )

    summary = {
        "total_days": len(reports),
        "total_entries": sum(
            r["entries"]
            for r in reports
        ),
        "total_parse_errors": errors,
        "status": (
            "review_required"
            if errors
            else "parsed"
        ),
        "approved_for_predictions": False,
        "days": reports
    }

    result = json.dumps(
        summary,
        ensure_ascii=False,
        indent=2
    )

    (
        args.input
        / "meeting_validation.json"
    ).write_text(
        result,
        encoding="utf-8"
    )

    print(result)


if __name__ == "__main__":
    main()
