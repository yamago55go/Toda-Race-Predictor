#!/usr/bin/env python3
import argparse
import hashlib
import json
import re
import unicodedata
from pathlib import Path

import pdfplumber


def read_pdf(path):
    with pdfplumber.open(path) as pdf:
        text = "\n".join(
            page.extract_text(layout=True) or ""
            for page in pdf.pages
        )
    return text


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("pdfs", nargs="+", type=Path)
    parser.add_argument("--output", default="data/imported")
    args = parser.parse_args()

    output = Path(args.output)
    output.mkdir(parents=True, exist_ok=True)

    seen = set()
    report = []

    for path in args.pdfs:
        try:
            digest = hashlib.sha256(path.read_bytes()).hexdigest()

            if digest in seen:
                report.append({
                    "file": path.name,
                    "status": "duplicate"
                })
                continue

            seen.add(digest)
            text = read_pdf(path)
            normalized = unicodedata.normalize("NFKC", text)

            races = sorted({
                int(n) for n in re.findall(
                    r"(?<!\d)(1[0-2]|[1-9])\s*R\b",
                    normalized
                )
            })

            target = output / digest
            target.mkdir(exist_ok=True)

            (target / "extracted.txt").write_text(
                text, encoding="utf-8"
            )

            report.append({
                "file": path.name,
                "status": "extracted" if text.strip() else "empty",
                "characters": len(text),
                "detected_races": races,
                "output": str(target)
            })

        except Exception as error:
            report.append({
                "file": path.name,
                "status": "error",
                "error": str(error)
            })

    result = json.dumps(
        report, ensure_ascii=False, indent=2
    )

    (output / "import_report.json").write_text(
        result, encoding="utf-8"
    )

    print(result)


if __name__ == "__main__":
    main()
