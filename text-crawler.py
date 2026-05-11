"""
scrape_urls.py
--------------
Reads URLs from mapped_urls.txt, fetches pages in parallel and saves
unique content to texts/ immediately as each page arrives.

Deduplication
-------------
1. Whole-page : SimHash (64-bit Hamming distance) skips near-identical pages.
2. Subsection : MinHash LSH (Jaccard >= SIMILARITY_THRESHOLD) drops repeated
                blocks shared across pages.

Dependencies:
    pip install requests beautifulsoup4 datasketch
"""

import re
import hashlib
import logging
import threading
import unicodedata
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor, as_completed
from urllib.parse import urlparse

import requests
from bs4 import BeautifulSoup
from datasketch import MinHash, MinHashLSH

# -- Configuration -------------------------------------------------------------
URL_FILE             = "mapped_urls.txt"
OUTPUT_DIR           = Path("texts")
MAX_WORKERS          = 10
REQUEST_TIMEOUT      = 15
SIMILARITY_THRESHOLD = 0.80
NUM_PERM             = 128
MIN_SECTION_WORDS    = 30
SIMHASH_MAX_DISTANCE = 8
HEADERS = {"User-Agent": "Mozilla/5.0 (compatible; TextScraper/1.0)"}
# ------------------------------------------------------------------------------

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%H:%M:%S",
)
log = logging.getLogger(__name__)

# Shared dedup state — protected by a lock so threads can call process_and_save
_lock            = threading.Lock()
_lsh             = None          # initialised in main()
_saved_simhashes = []
_section_counter = 0
_saved_pages     = 0
_skipped_pages   = 0


# -- Text helpers --------------------------------------------------------------

def normalize(text: str) -> str:
    text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    return re.sub(r"\s+", " ", text.lower()).strip()

def shingles(text: str, k: int = 5):
    n = normalize(text)
    return {n[i:i+k] for i in range(len(n) - k + 1)}

def make_minhash(text: str) -> MinHash:
    m = MinHash(num_perm=NUM_PERM)
    for s in shingles(text):
        m.update(s.encode())
    return m

def simhash_fingerprint(text: str) -> int:
    words = normalize(text).split()
    v = [0] * 64
    for word in words:
        h = int(hashlib.md5(word.encode()).hexdigest(), 16)
        for i in range(64):
            v[i] += 1 if (h >> i) & 1 else -1
    return sum(1 << i for i in range(64) if v[i] > 0)

def simhash_distance(a: int, b: int) -> int:
    return bin(a ^ b).count("1")

def split_sections(text: str) -> list:
    heading_re = re.compile(r"^(?:[A-Z][^\n]{0,80}|[A-Z\s]{3,80})$", re.M)
    parts = heading_re.split(text)
    if len(parts) > 3:
        return [p.strip() for p in parts if p.strip()]
    return [b.strip() for b in re.split(r"\n{2,}", text) if b.strip()]

def url_to_filename(url: str) -> str:
    parsed = urlparse(url)
    path = re.sub(r"[^\w\-]", "_", (parsed.netloc + parsed.path).strip("/"))
    path = re.sub(r"_+", "_", path)
    return (path[:120] or "index") + ".txt"


# -- Process & save (called inside thread, protected by lock) ------------------

def process_and_save(url: str, full_text: str):
    global _section_counter, _saved_pages, _skipped_pages

    with _lock:
        # 1. Whole-page dedup
        fp = simhash_fingerprint(full_text)
        if any(simhash_distance(fp, prev) < SIMHASH_MAX_DISTANCE for prev in _saved_simhashes):
            log.info("  -> DUPLICATE page (SimHash), skipping %s", url)
            _skipped_pages += 1
            return
        _saved_simhashes.append(fp)

        # 2. Section-level dedup
        sections = split_sections(full_text)
        log.info("  -> %d raw sections found", len(sections))
        unique_sections = []

        for sec in sections:
            if len(sec.split()) < MIN_SECTION_WORDS:
                continue
            mh = make_minhash(sec)
            if _lsh.query(mh):
                continue
            key = f"sec_{_section_counter}"
            _section_counter += 1
            _lsh.insert(key, mh)
            unique_sections.append(sec)

        log.info("  -> %d unique sections kept", len(unique_sections))

        if not unique_sections:
            log.info("  -> All sections were duplicates, skipping write for %s", url)
            return

        # 3. Save immediately
        out_path = OUTPUT_DIR / url_to_filename(url)
        stem, suffix = out_path.stem, out_path.suffix
        c = 1
        while out_path.exists():
            out_path = OUTPUT_DIR / f"{stem}_{c}{suffix}"
            c += 1

        content = f"Source: {url}\n{'=' * 80}\n\n" + "\n\n---\n\n".join(unique_sections)
        out_path.write_text(content, encoding="utf-8")
        _saved_pages += 1
        log.info("  -> SAVED: %s  (%d sections)", out_path.name, len(unique_sections))


# -- Fetch + process -----------------------------------------------------------

def fetch_and_process(url: str, index: int, total: int):
    log.info("[%d/%d] Fetching %s", index, total, url)
    try:
        resp = requests.get(url, headers=HEADERS, timeout=REQUEST_TIMEOUT)
        resp.raise_for_status()
    except requests.exceptions.Timeout:
        log.warning("[%d/%d] TIMEOUT  %s", index, total, url)
        return
    except requests.exceptions.ConnectionError as exc:
        log.warning("[%d/%d] CONN ERR %s -- %s", index, total, url, exc)
        return
    except requests.exceptions.HTTPError as exc:
        log.warning("[%d/%d] HTTP %s  %s", index, total, exc.response.status_code, url)
        return
    except Exception as exc:
        log.warning("[%d/%d] ERROR    %s -- %s", index, total, url, exc)
        return

    ctype = resp.headers.get("Content-Type", "")
    if "text" not in ctype and "html" not in ctype:
        log.warning("[%d/%d] SKIP non-text (%s)  %s", index, total, ctype, url)
        return

    soup = BeautifulSoup(resp.text, "html.parser")
    for tag in soup(["script", "style", "nav", "footer", "header",
                     "aside", "form", "noscript", "iframe"]):
        tag.decompose()

    text = re.sub(r"\n{3,}", "\n\n", soup.get_text(separator="\n")).strip()
    words = len(text.split())

    if words < 10:
        log.warning("[%d/%d] EMPTY (%d words)  %s", index, total, words, url)
        return

    log.info("[%d/%d] OK  %s  (%d words) -- processing...", index, total, url, words)
    process_and_save(url, text)


# -- Main ----------------------------------------------------------------------

def main():
    global _lsh
    OUTPUT_DIR.mkdir(exist_ok=True)
    _lsh = MinHashLSH(threshold=SIMILARITY_THRESHOLD, num_perm=NUM_PERM)

    raw = Path(URL_FILE).read_text(encoding="utf-8", errors="replace").splitlines()
    urls = [u.strip() for u in raw if u.strip() and not u.startswith("#")]
    total = len(urls)
    log.info("Loaded %d URLs from %s", total, URL_FILE)

    if total == 0:
        log.error("No URLs found -- check file path and format.")
        return

    log.info("Starting parallel fetch+save with %d workers...", MAX_WORKERS)

    with ThreadPoolExecutor(max_workers=MAX_WORKERS) as pool:
        futures = [
            pool.submit(fetch_and_process, url, i + 1, total)
            for i, url in enumerate(urls)
        ]
        for future in as_completed(futures):
            try:
                future.result()
            except Exception as exc:
                log.error("Unhandled worker exception: %s", exc)

    log.info(
        "All done. Saved %d files | %d duplicate pages skipped | %d unique sections total",
        _saved_pages, _skipped_pages, _section_counter,
    )


if __name__ == "__main__":
    main()