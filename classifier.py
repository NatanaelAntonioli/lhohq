import shutil
from pathlib import Path
from typing import Callable

from PIL import Image

CRAWLED_DATA_DIR = Path("crawled_data")
IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp", ".bmp", ".gif", ".tiff", ".tif"}


def check_image_size(image_path: str, target_width: int, target_height: int) -> bool:
    """
    Check if an image matches a specific size.

    Args:
        image_path: Path to the image file (any extension supported by Pillow).
        target_width: Expected width in pixels.
        target_height: Expected height in pixels.

    Returns:
        True if the image matches the target dimensions, False otherwise.

    Raises:
        FileNotFoundError: If the image file does not exist.
        OSError: If the file cannot be opened as an image.
    """
    with Image.open(image_path) as img:
        width, height = img.size
        return width == target_width and height == target_height


def check_image_filename(image_path: str, substring: str, case_sensitive: bool = False) -> bool:
    """
    Check if an image's filename contains a specific substring.

    Args:
        image_path:     Path to the image file.
        substring:      String to look for in the filename.
        case_sensitive: Whether the match should be case-sensitive (default: False).

    Returns:
        True if the filename contains the substring, False otherwise.
    """
    name = Path(image_path).name
    if not case_sensitive:
        return substring.lower() in name.lower()

    return substring in name


def check_image_folder(image_path: str, folder: str) -> bool:
    """
    Check if an image is inside a specific subfolder of the 'training' directory.

    Args:
        image_path: Path to the image file.
        folder:     Subfolder name to look for inside 'training/'.

    Returns:
        True if the image lives under training/<folder>/, False otherwise.
    """
    parts = Path(image_path).parts
    try:
        idx = parts.index("training")
        return parts[idx + 1] == folder
    except (ValueError, IndexError):
        return False



def check_image_in_folder(image_path: str, folder: str) -> bool:
    """
    Check if an image from crawled_data is a duplicate of any image
    inside the given folder, using MD5 hashing.

    Args:
        image_path: Path to the image file (from crawled_data).
        folder:     Folder to compare against (e.g. 'training/plants').

    Returns:
        True if an identical file exists in folder, False otherwise.
    """
    def md5(path: Path) -> str:
        import hashlib
        h = hashlib.md5()
        with open(path, "rb") as f:
            for chunk in iter(lambda: f.read(8192), b""):
                h.update(chunk)
        return h.hexdigest()

    target = Path(folder)
    if not target.exists():
        return False

    source_hash = md5(Path(image_path))
    return any(
        md5(p) == source_hash
        for p in target.rglob("*")
        if p.is_file() and p.suffix.lower() in IMAGE_EXTENSIONS
    )

def classify(folder: str | Path, function: Callable[[str], bool]) -> dict:
    """
    Iterate over all images in `crawled_data/`, copy those that satisfy
    `function` into `folder`, and return a summary report.

    Args:
        folder:   Destination directory. Created automatically if it doesn't exist.
        function: A callable that receives an image path (str) and returns True
                  if the image should be copied.

    Returns:
        A dict with keys:
            - "matched"  : list of Path objects that were copied.
            - "skipped"  : list of Path objects that did not match.
            - "errors"   : list of (Path, Exception) tuples for unreadable files.
    """
    dest = Path(folder)
    dest.mkdir(parents=True, exist_ok=True)

    report = {"matched": [], "skipped": [], "errors": []}

    image_files = [
        p for p in CRAWLED_DATA_DIR.rglob("*")
        if p.is_file() and p.suffix.lower() in IMAGE_EXTENSIONS
    ]

    for image_path in image_files:
        try:
            if function(str(image_path)):
                shutil.move(str(image_path), dest / image_path.name)
                report["matched"].append(image_path)
                print(f"  [✔] {image_path.name}")
            else:
                report["skipped"].append(image_path)
                print(f"  [–] {image_path.name}")
        except Exception as exc:
            report["errors"].append((image_path, exc))
            print(f"  [✘] {image_path.name} — {exc}")

    print(
        f"\nDone: {len(report['matched'])} matched, "
        f"{len(report['skipped'])} skipped, "
        f"{len(report['errors'])} errors."
    )
    return report


# --- Example usage ---
if __name__ == "__main__":
    # Copy every 1920×1080 image from crawled_data/ into hd_images/

    classify(
        folder="scenes",
        function=lambda path: check_image_in_folder(path, "training/movies")
)