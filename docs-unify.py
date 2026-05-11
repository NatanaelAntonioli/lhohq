#!/usr/bin/env python3
"""
images_to_pdfs.py
-----------------
Groups image files in a folder by document name similarity,
then saves each group as a combined PDF in an output folder.

Just edit INPUT_FOLDER and OUTPUT_FOLDER below, then run.
"""

# ---------------------------------------------------------------------------
# CONFIGURATION — edit these two lines
# ---------------------------------------------------------------------------
INPUT_FOLDER  = "crawled_categories/docs"
OUTPUT_FOLDER = "docs-unifed"
# ---------------------------------------------------------------------------

import re
import sys
from collections import defaultdict
from pathlib import Path

# ---------------------------------------------------------------------------
# Dependencies
# ---------------------------------------------------------------------------
try:
    from PIL import Image
except ImportError:
    sys.exit(
        "Pillow is required.  Install it with:\n"
        "    pip install Pillow --break-system-packages"
    )

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------
IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".bmp", ".tiff", ".tif", ".webp"}

# Patterns that mark a page suffix at the end of a stem, e.g.:
#   invoice_1  invoice_page2  invoice-p3  invoice (4)  invoice_pg5
_PAGE_SUFFIX_RE = re.compile(
    r"""
    [\s\-_]*            # optional separator
    (?:page|pg|p)?      # optional 'page'/'pg'/'p' keyword
    [\s\-_]*            # optional separator
    \(?\d+\)?           # digits, optionally wrapped in parens
    $                   # must be at the very end of the stem
    """,
    re.IGNORECASE | re.VERBOSE,
)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def normalise_key(stem: str) -> str:
    """Return a lowercase, whitespace-collapsed document key from a file stem."""
    key = _PAGE_SUFFIX_RE.sub("", stem).strip()
    key = re.sub(r"[\s_\-]+", " ", key).lower()
    return key or stem.lower()  # fall back to original if everything was stripped


def natural_sort_key(path: Path) -> list:
    """Sort key that orders '…_2' before '…_10'."""
    parts = re.split(r"(\d+)", path.stem)
    return [int(p) if p.isdigit() else p.lower() for p in parts]


def collect_images(folder: Path) -> dict[str, list[Path]]:
    """Scan *folder* and return a dict mapping doc_key → sorted list of image paths."""
    groups: dict[str, list[Path]] = defaultdict(list)

    for entry in folder.iterdir():
        if entry.is_file() and entry.suffix.lower() in IMAGE_EXTENSIONS:
            key = normalise_key(entry.stem)
            groups[key].append(entry)

    # Sort each group in natural order
    for key in groups:
        groups[key].sort(key=natural_sort_key)

    return dict(groups)


def images_to_pdf(image_paths, output_path):
    """Combine image_paths into one PDF. Each image is closed right after
    conversion so memory stays flat even across hundreds of documents."""
    if not image_paths:
        return

    def load(p):
        img = Image.open(p)
        if img.mode not in ("RGB", "L"):
            img = img.convert("RGB")
        return img

    first = load(image_paths[0])
    rest  = [load(p) for p in image_paths[1:]]
    try:
        first.save(
            output_path,
            format="PDF",
            save_all=True,
            append_images=rest,
            resolution=150,
        )
    finally:
        first.close()
        for img in rest:
            img.close()


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main() -> None:
    input_folder  = Path(INPUT_FOLDER).resolve()
    output_folder = Path(OUTPUT_FOLDER).resolve()

    if not input_folder.is_dir():
        sys.exit(f"Input folder not found: {input_folder}")

    groups = collect_images(input_folder)

    if not groups:
        sys.exit("No image files found in the input folder.")

    print(f"Found {sum(len(v) for v in groups.values())} image(s) "
          f"grouped into {len(groups)} document(s).\n")

    for doc_key, pages in sorted(groups.items()):
        print(f"  [{doc_key}]  ({len(pages)} page{'s' if len(pages) != 1 else ''})")
        for p in pages:
            print(f"      {p.name}")

    output_folder.mkdir(parents=True, exist_ok=True)

    print()
    errors = []
    for doc_key, pages in sorted(groups.items()):
        safe_name = re.sub(r'[<>:"/\\|?*]', "_", doc_key)
        out_path = output_folder / f"{safe_name}.pdf"

        counter = 1
        while out_path.exists():
            out_path = output_folder / f"{safe_name}_{counter}.pdf"
            counter += 1

        # Skip docs already converted (safe to re-run after a crash)
        if out_path.exists():
            print(f"  –  {out_path.name}  (already done, skipping)")
            continue

        try:
            images_to_pdf(pages, out_path)
            print(f"  ✓  {out_path.name}  ({len(pages)} page{'s' if len(pages) != 1 else ''})")
        except Exception as exc:
            errors.append((doc_key, exc))
            print(f"  ✗  {doc_key}  →  ERROR: {exc}")

    print()
    if errors:
        print(f"Finished with {len(errors)} error(s).")
    else:
        print(f"All {len(groups)} PDF(s) saved to: {output_folder}")


if __name__ == "__main__":
    main()