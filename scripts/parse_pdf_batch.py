#!/usr/bin/env python3
import argparse
import hashlib
import json
import re
import unicodedata
from datetime import date
from pathlib import Path

import pdfplumber


def normalize(text):
    return unicodedata.normalize("NFKC", text)


def read_pdf(path):
    texts = []
    coordinates = []

    with pdfplumber.open(path) as pdf:
        for number, page in enumerate(pdf.pages, 1):
            text = page.extract_text(
                layout=True
            ) or ""

            texts.append(text)

            words = page.extract_words(
                x_tolerance=2,
                y_tolerance=3,
                keep_blank_chars=False
            )

            coordinates.append({
                "page": number,
                "width": page.width,
                "height": page.height,
                "words": [
                    {
                        "text": word["text"],
                        "x0": round(word["x0"], 2),
                        "x1": round(word["x1"], 2),
                        "top": round(word["top"], 2),
                        "bottom": round(
                            word["bottom"], 2
                        )
                    }
                    for word in words
                ]
            })

    return "\n".join(texts), coordinates


def detect_date(text):
    normalized = normalize(text)

    lines = [
        line.strip()
        for line in normalized.splitlines()
        if line.strip()
    ]

    pattern = (
        r"^\s*(20\d{2})\s*年\s*"
        r"(\d{1,2})\s*月\s*"
        r"(\d{1,2})\s*日"
    )

    for line in lines[:20]:
        match = re.search(pattern, line)

        if match:
            year, month, day = map(
                int, match.groups()
            )

            return date(
                year, month, day
            ).strftime("%Y%m%d")

    raise ValueError(
        "Race date could not be detected"
    )


def detect_races(text):
    normalized = normalize(text)

    return sorted({
        int(n)
        for n in re.findall(
            r"(?<!\d)(1[0-2]|[1-9])\s*R\b",
            normalized
        )
    })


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
        "pdfs",
        nargs="+",
        type=Path
    )

    parser.add_argument(
        "--output",
        default="data/imported"
    )

    args = parser.parse_args()

    output = Path(args.output)
    output.mkdir(
        parents=True,
        exist_ok=True
    )

    seen_hashes = set()
    seen_dates = {}
    report = []
    failed = False

    for path in args.pdfs:
        try:
            digest = hashlib.sha256(
                path.read_bytes()
            ).hexdigest()

            if digest in seen_hashes:
                report.append({
                    "file": path.name,
                    "status": "duplicate"
                })
                continue

            seen_hashes.add(digest)

            text, coordinates = read_pdf(path)

            word_count = sum(
                len(page["words"])
                for page in coordinates
            )

            if not text.strip() or not word_count:
                raise ValueError(
                    "No readable data"
                )

            race_date = detect_date(text)
            races = detect_races(text)

            if race_date in seen_dates:
                raise ValueError(
                    f"Multiple different PDFs "
                    f"for {race_date}: "
                    f"{seen_dates[race_date]} "
                    f"and {path.name}"
                )

            if len(seen_dates) >= 6:
                raise ValueError(
                    "Maximum 6 race dates"
                )

            seen_dates[race_date] = path.name

            target = output / race_date

            target.mkdir(
                parents=True,
                exist_ok=True
            )

            (target / "extracted.txt").write_text(
                text,
                encoding="utf-8"
            )

            save_json(
                target / "coordinates.json",
                coordinates
            )

            metadata = {
                "file": path.name,
                "date": race_date,
                "sha256": digest,
                "pages": len(coordinates),
                "characters": len(text),
                "words": word_count,
                "detected_races": races,
                "output": str(target)
            }

            save_json(
                target / "metadata.json",
                metadata
            )

            status = "extracted"

            if races != list(range(1, 13)):
                status = "incomplete"
                failed = True

            report.append({
                **metadata,
                "status": status
            })

        except Exception as error:
            failed = True

            report.append({
                "file": path.name,
                "status": "error",
                "error": str(error)
            })

    dates = sorted(seen_dates.keys())

    summary = {
        "status": (
            "error" if failed else "success"
        ),
        "input_files": len(args.pdfs),
        "detected_days": len(dates),
        "dates": dates,
        "successful_files": sum(
            item["status"] == "extracted"
            for item in report
        ),
        "duplicate_files": sum(
            item["status"] == "duplicate"
            for item in report
        ),
        "files": report
    }

    save_json(
        output / "import_report.json",
        summary
    )

    print(
        json.dumps(
            summary,
            ensure_ascii=False,
            indent=2
        )
    )

    if failed:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
