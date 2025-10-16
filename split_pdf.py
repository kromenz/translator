#!/usr/bin/env python3
"""
split_pdf_half.py

Split a PDF file roughly in half by pages. If the PDF has an odd number of pages,
you can choose whether the extra page goes to the first or the second output.

Usage:
    python split_pdf_half.py input.pdf
    python split_pdf_half.py input.pdf --out-prefix out --prefer-second
    python split_pdf_half.py input.pdf --first-pages 10     # force first file to have 10 pages

Outputs (by default):
    <input_basename>_part1.pdf
    <input_basename>_part2.pdf
"""

import argparse
import os
from pypdf import PdfReader, PdfWriter

def split_pdf(input_path: str, out_prefix: str = None, prefer_second: bool = False, first_pages: int | None = None):
    if not os.path.isfile(input_path):
        raise FileNotFoundError(f"Input file not found: {input_path}")

    reader = PdfReader(input_path)

    try:
        total_pages = len(reader.pages)
    except Exception as e:
        raise RuntimeError(f"Failed to read PDF pages: {e}")

    # Determine split point in pages
    if first_pages is not None:
        if first_pages < 0 or first_pages > total_pages:
            raise ValueError("first_pages must be between 0 and total number of pages")
        split_index = first_pages
    else:
        # integer division and remainder to handle odd pages
        base = total_pages // 2
        remainder = total_pages % 2
        # default: give extra page to first part (ceil)
        if remainder == 0:
            split_index = base
        else:
            # if prefer_second, give extra page to second, else to first
            split_index = base if prefer_second else base + 1

    # Prepare output filenames
    base_name = os.path.splitext(os.path.basename(input_path))[0]
    if out_prefix:
        base_name = out_prefix

    out1 = f"{base_name}_part1.pdf"
    out2 = f"{base_name}_part2.pdf"

    writer1 = PdfWriter()
    writer2 = PdfWriter()

    # Add pages to writers
    for i in range(total_pages):
        page = reader.pages[i]
        if i < split_index:
            writer1.add_page(page)
        else:
            writer2.add_page(page)

    # Write out files
    with open(out1, "wb") as f1:
        writer1.write(f1)

    with open(out2, "wb") as f2:
        writer2.write(f2)

    return out1, out2, total_pages, split_index


def main():
    parser = argparse.ArgumentParser(description="Split a PDF into two by pages (roughly half).")
    parser.add_argument("input", help="Input PDF path")
    parser.add_argument("--out-prefix", "-o", help="Prefix/base name for output files. Defaults to input basename.")
    parser.add_argument("--prefer-second", action="store_true",
                        help="When the page count is odd, give the extra page to the SECOND file (default goes to first).")
    parser.add_argument("--first-pages", type=int,
                        help="Force number of pages for the FIRST output file (overrides prefer-second).")
    args = parser.parse_args()

    try:
        out1, out2, total, split = split_pdf(args.input, out_prefix=args.out_prefix,
                                            prefer_second=args.prefer_second, first_pages=args.first_pages)
    except Exception as e:
        print(f"Error: {e}")
        raise SystemExit(1)

    print(f"Input: {args.input} ({total} pages)")
    print(f"Split index: {split} (pages 0..{split-1} -> {out1}, pages {split}..{total-1} -> {out2})")
    print(f"Created: {out1} ({split} pages)")
    print(f"Created: {out2} ({total - split} pages)")


if __name__ == "__main__":
    main()
