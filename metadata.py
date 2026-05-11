import os
import csv
import exifread
from PIL import Image

folder_path = r"crawled_categories"  # <-- change this
output_csv  = r"metadata.csv"        # <-- where to save results

# EXIF tags we care about — maps tag name to a friendly label
WANTED_TAGS = {
    # Identity / person
    "Image Artist":               "Artist",
    "EXIF UserComment":           "UserComment",
    "Image Copyright":            "Copyright",
    "Image XPAuthor":             "XPAuthor",
    "Image XPComment":            "XPComment",
    "Image XPTitle":              "XPTitle",
    "Image XPKeywords":           "XPKeywords",
    # Software / codec
    "Image Software":             "Software",
    "Image ProcessingSoftware":   "ProcessingSoftware",
    # Camera / device
    "Image Make":                 "CameraMake",
    "Image Model":                "CameraModel",
    "EXIF LensModel":             "LensModel",
    "Image HostComputer":         "HostComputer",
    # Timestamps
    "Image DateTime":             "DateTime",
    "EXIF DateTimeOriginal":      "DateTimeOriginal",
    "EXIF DateTimeDigitized":     "DateTimeDigitized",
    # GPS
    "GPS GPSLatitude":            "GPSLatitude",
    "GPS GPSLongitude":           "GPSLongitude",
    "GPS GPSAltitude":            "GPSAltitude",
}

IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".tiff", ".tif", ".webp", ".gif", ".bmp"}

def extract_exifread(path):
    """Extract EXIF tags using exifread (best for JPEG/TIFF)."""
    result = {}
    try:
        with open(path, "rb") as f:
            tags = exifread.process_file(f, details=False, strict=False)
        for raw_key, label in WANTED_TAGS.items():
            if raw_key in tags:
                val = str(tags[raw_key]).strip()
                if val and val not in ("0", "b''", "[]"):
                    result[label] = val
    except Exception:
        pass
    return result

def extract_pil(path):
    """Extract metadata via PIL (good for PNG info dict, format, mode)."""
    result = {}
    try:
        with Image.open(path) as img:
            result["Format"] = img.format or ""
            result["Mode"]   = img.mode or ""
            result["Size"]   = f"{img.width}x{img.height}"
            # PNG stores metadata in img.info dict
            for key, val in (img.info or {}).items():
                key_str = str(key).strip()
                val_str = str(val).strip()
                if key_str.lower() in ("software", "artist", "copyright",
                                       "comment", "author", "title",
                                       "creation time", "source"):
                    if val_str:
                        result[f"PNG_{key_str}"] = val_str[:300]
    except Exception:
        pass
    return result

# ── Walk the tree ──────────────────────────────────────────────────────────────

rows = []

for subfolder in sorted(os.scandir(folder_path), key=lambda e: e.name):
    if not subfolder.is_dir():
        continue
    for entry in sorted(os.scandir(subfolder.path), key=lambda e: e.name):
        if not entry.is_file():
            continue
        if os.path.splitext(entry.name)[1].lower() not in IMAGE_EXTS:
            continue

        meta = {"Subfolder": subfolder.name, "Filename": entry.name}
        meta.update(extract_pil(entry.path))
        meta.update(extract_exifread(entry.path))   # exifread wins on overlap
        rows.append(meta)

# ── Write CSV ──────────────────────────────────────────────────────────────────

if not rows:
    print("No images found.")
else:
    # Collect all column names (preserving insertion order)
    all_keys = list(dict.fromkeys(k for row in rows for k in row))

    with open(output_csv, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=all_keys, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)

    # ── Quick summary to console ───────────────────────────────────────────────
    print(f"Scanned {len(rows)} images → {output_csv}\n")

    interesting = ["Software", "ProcessingSoftware", "Artist", "Copyright",
                   "XPAuthor", "CameraMake", "CameraModel", "HostComputer",
                   "PNG_Software", "PNG_Artist", "PNG_Author", "PNG_comment"]

    found = {k: set() for k in interesting}
    for row in rows:
        for k in interesting:
            if k in row and row[k]:
                found[k].add(row[k])

    print("── Interesting findings ──────────────────────────────────")
    for k, vals in found.items():
        if vals:
            print(f"  {k}:")
            for v in sorted(vals)[:10]:   # cap at 10 unique values
                print(f"    {v}")
    print("\nFull details saved to CSV.")