#!/usr/bin/env python3
import argparse
import hashlib
import json
import re
import unicodedata
from pathlib import Path

import pdfplumber


def read_pdf(path):
    texts = []
    coordinates = []

    with pdfplumber.open(path) as pdf:
        for number, page in enumerate(pdf.pages, 1):
            text = page.extract_text(layout=True) or ""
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
                        "bottom": round(word["bottom"], 2)
                    }
                    for word in words
                ]
            })

    return "\n".join(texts), coordinates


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
    parser.add_argument("pdfs", nargs="+", type=Path)
    parser.add_argument(
        "--output",
        default="data/imported"
    )
    args = parser.parse_args()

    output = Path(args.output)
    output.mkdir(parents=True, exist_ok=True)

    seen = set()
    report = []
    failed = False

    for path in args.pdfs:
        try:
            digest = hashlib.sha256(
                path.read_bytes()
            ).hexdigest()

            if digest in seen:
                report.append({
                    "file": path.name,
                    "status": "duplicate"
                })
                continue

            seen.add(digest)

            text, coordinates = read_pdf(path)

            normalized = unicodedata.normalize(
                "NFKC", text
            )

            races = sorted({
                int(n) for n in re.findall(
                    r"(?<!\d)(1[0-2]|[1-9])\s*R\b",
                    normalized
                )
            })

            target = output / digest
            target.mkdir(exist_ok=True)

            (target / "extracted.txt").write_text(
                text,
                encoding="utf-8"
            )

            save_json(
                target / "coordinates.json",
                coordinates
            )

            word_count = sum(
                len(page["words"])
                for page in coordinates
            )

            status = (
                "extracted"
                if text.strip() and word_count
                else "empty"
            )

            if status == "empty":
                failed = True

            report.append({
                "file": path.name,
                "status": status,
                "pages": len(coordinates),
                "characters": len(text),
                "words": word_count,
                "detected_races": races,
                "output": str(target)
            })

        except Exception as error:
            failed = True
            report.append({
                "file": path.name,
                "status": "error",
                "error": str(error)
            })

    save_json(
        output / "import_report.json",
        report
    )

    print(json.dumps(
        report,
        ensure_ascii=False,
        indent=2
    ))

    if failed:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
