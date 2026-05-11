import os
import asyncio
import aiohttp
import aiofiles
import hashlib
from collections import deque
import urllib.parse
from bs4 import BeautifulSoup


class ProceduralCrawler:
    def __init__(self, start_url, output_dir="crawled_data", window_size=50, threshold=0.005,
                 max_crawl_workers=20, max_download_workers=10, print_every=10):
        self.start_url = start_url
        self.domain_filter = "lhohq.info"
        self.output_dir = output_dir

        self.visited_urls = set()
        self.queued_urls = set([start_url])
        self.visited_content_hashes = set()
        self.discovered_media_hashes = set()

        self.window_size = window_size
        self.threshold = threshold
        self.novelty_window = deque(maxlen=window_size)
        self.tick_count = 0
        self.print_every = print_every

        self.max_crawl_workers = max_crawl_workers
        self.max_download_workers = max_download_workers

        # Locks for shared state
        self.visited_lock = asyncio.Lock()
        self.hash_lock = asyncio.Lock()
        self.media_hash_lock = asyncio.Lock()
        self.novelty_lock = asyncio.Lock()
        self.log_lock = asyncio.Lock()
        self.map_lock = asyncio.Lock()

        self.stagnation = False

        # In-memory buffers — flushed periodically
        self._log_buffer = []
        self._map_buffer = []
        self.BUFFER_FLUSH_SIZE = 50

        os.makedirs(self.output_dir, exist_ok=True)
        self.log_path = os.path.join(self.output_dir, "crawler_log.txt")
        self.mapping_path = os.path.join(self.output_dir, "mapped_urls.txt")

        # Persistent file handles — opened once, kept open for the crawl
        self._log_fh = None
        self._map_fh = None

    async def _resume(self):
        """Rebuild state from a previous run before starting."""
        resumed_media = 0
        resumed_urls = 0

        # Hash every existing file in the output dir to skip re-downloading
        print("[*] Scanning existing media files...")
        for filename in os.listdir(self.output_dir):
            filepath = os.path.join(self.output_dir, filename)
            if os.path.isfile(filepath) and not filename.endswith(".txt"):
                try:
                    with open(filepath, "rb") as f:
                        m_hash = hashlib.md5(f.read()).hexdigest()
                    self.discovered_media_hashes.add(m_hash)
                    resumed_media += 1
                except Exception as e:
                    print(f"  [!] Could not hash {filename}: {e}")

        print(f"[*] Loaded {resumed_media} existing media hashes.")

        # Read mapped_urls.txt to skip already-visited pages
        if os.path.exists(self.mapping_path):
            print("[*] Loading previously mapped URLs...")
            with open(self.mapping_path, "r", encoding="utf-8") as f:
                for line in f:
                    url = line.strip()
                    if url:
                        self.queued_urls.add(url)
                        self.page_queue.put_nowait(url)
                        resumed_urls += 1
            print(f"[*] Loaded {resumed_urls} URLs into crawl queue.")
        else:
            print("[*] No mapped_urls.txt found, starting fresh.")

        print(f"[*] Resume complete. Skipping {resumed_media} files, {resumed_urls} URLs.")

    async def _open_handles(self):
        self._log_fh = await aiofiles.open(self.log_path, "a", encoding="utf-8")
        self._map_fh = await aiofiles.open(self.mapping_path, "a", encoding="utf-8")

    async def _close_handles(self):
        if self._log_buffer:
            await self._log_fh.write("".join(self._log_buffer))
            self._log_buffer.clear()
        if self._map_buffer:
            await self._map_fh.write("".join(self._map_buffer))
            self._map_buffer.clear()
        await self._log_fh.close()
        await self._map_fh.close()

    async def log(self, message, force_print=False):
        line = message + "\n"
        async with self.log_lock:
            self._log_buffer.append(line)
            if len(self._log_buffer) >= self.BUFFER_FLUSH_SIZE:
                await self._log_fh.write("".join(self._log_buffer))
                await self._log_fh.flush()
                self._log_buffer.clear()

        if force_print:
            print(message)

    async def _flush_map_buffer(self):
        if self._map_buffer:
            await self._map_fh.write("".join(self._map_buffer))
            await self._map_fh.flush()
            self._map_buffer.clear()

    def sanitize_filename(self, url):
        filename = os.path.basename(urllib.parse.urlparse(url).path)
        if not filename or len(filename) > 150:
            filename = hashlib.md5(url.encode()).hexdigest()
        return filename

    async def download_media(self, session, url):
        try:
            async with session.get(url, timeout=aiohttp.ClientTimeout(total=60)) as res:
                if res.status == 200:
                    content = await res.read()
                    m_hash = hashlib.md5(content).hexdigest()

                    async with self.media_hash_lock:
                        if m_hash in self.discovered_media_hashes:
                            return False
                        self.discovered_media_hashes.add(m_hash)

                    filename = self.sanitize_filename(url)
                    file_path = os.path.join(self.output_dir, filename)
                    if os.path.exists(file_path):
                        file_path = os.path.join(self.output_dir, f"{m_hash[:8]}_{filename}")

                    async with aiofiles.open(file_path, "wb") as f:
                        await f.write(content)

                    await self.log(f"    [NEW MEDIA] -> {url}")
                    return True
        except Exception as e:
            await self.log(f"  [!] Media Error ({url}): {e}", force_print=True)
        return False

    async def process_page(self, session, url, download_semaphore):
        async with self.visited_lock:
            if url in self.visited_urls:
                return
            self.visited_urls.add(url)

        html = None
        for attempt in range(3):
            try:
                async with session.get(url, timeout=aiohttp.ClientTimeout(total=15)) as response:
                    if response.status != 200:
                        await self.log(f"  [!] Fetch Error ({url}): HTTP {response.status}", force_print=True)
                        return
                    html = await response.text(encoding=None, errors='replace')
                    break
            except Exception as e:
                err = repr(e) or type(e).__name__
                await self.log(f"  [!] Fetch Error ({url}) attempt {attempt+1}/3: {err}", force_print=True)
                if attempt < 2:
                    await asyncio.sleep(2 ** attempt)
        if html is None:
            return

        soup = BeautifulSoup(html, 'html.parser')

        for tag in soup(["script", "style"]):
            tag.decompose()
        page_hash = hashlib.md5(soup.get_text().encode("utf-8")).hexdigest()

        async with self.hash_lock:
            if page_hash in self.visited_content_hashes:
                await self.log(f"  [-] Skip duplicate: {url}")
                async with self.novelty_lock:
                    self.novelty_window.append(0)
                return
            self.visited_content_hashes.add(page_hash)

        async with self.novelty_lock:
            self.tick_count += 1
            tick = self.tick_count

        should_print = (tick % self.print_every == 0)
        await self.log(f"\n[Tick {tick}] URL: {url}", force_print=should_print)

        # Batch all discovered links, write once per page
        new_links = []
        for link in soup.find_all('a', href=True):
            full_link = urllib.parse.urljoin(url, link['href'])
            if self.domain_filter in full_link:
                new_links.append(full_link)
                async with self.visited_lock:
                    if full_link not in self.visited_urls and full_link not in self.queued_urls:
                        self.queued_urls.add(full_link)
                        self.page_queue.put_nowait(full_link)

        if new_links:
            async with self.map_lock:
                self._map_buffer.append("\n".join(new_links) + "\n")
                if len(self._map_buffer) >= self.BUFFER_FLUSH_SIZE:
                    await self._flush_map_buffer()

        # Download all media concurrently
        media_tags = soup.find_all(['img', 'video', 'source', 'audio'])
        download_tasks = []
        for tag in media_tags:
            srcset = tag.get('srcset', '')
            src = tag.get('src') or tag.get('data-src') or (srcset.split()[0] if srcset.split() else None)
            if src:
                m_url = urllib.parse.urljoin(url, src)
                download_tasks.append(self._download_with_semaphore(session, m_url, download_semaphore))

        results = await asyncio.gather(*download_tasks, return_exceptions=True)
        new_media_found = any(r is True for r in results)

        # Update novelty window
        async with self.novelty_lock:
            self.novelty_window.append(1 if new_media_found else 0)
            novel_count = sum(self.novelty_window)
            window_len = len(self.novelty_window)
            current_rate = (novel_count / window_len) * 100

        await self.log(f"  [Novelty Rate]: {current_rate:.2f}% ({novel_count}/{window_len})")

        if should_print:
            print(f"  Novelty: {current_rate:.2f}% | Total media: {len(self.discovered_media_hashes)}")

        if window_len >= self.window_size and (current_rate / 100) < self.threshold:
            await self.log("\n[!] STAGNATION EXIT: Rate dropped below threshold.", force_print=True)
            self.stagnation = True

    async def _download_with_semaphore(self, session, url, semaphore):
        async with semaphore:
            return await self.download_media(session, url)

    async def crawl(self):
        await self._open_handles()

        # Set up queue before resume so _resume can populate it
        self.page_queue = asyncio.Queue()

        # Resume from previous run if output dir has existing data
        has_existing = any(
            f for f in os.listdir(self.output_dir)
            if not f.endswith(".txt")
        )
        if has_existing or os.path.exists(self.mapping_path):
            await self._resume()
        else:
            self.page_queue.put_nowait(self.start_url)

        # Always make sure start_url is queued in case it was never visited
        if self.start_url not in self.visited_urls:
            self.page_queue.put_nowait(self.start_url)

        await self.log(f"[*] Starting crawl: {self.start_url} (Lock: {self.domain_filter})", force_print=True)

        download_semaphore = asyncio.Semaphore(self.max_download_workers)
        connector = aiohttp.TCPConnector(limit=self.max_crawl_workers)

        try:
            async with aiohttp.ClientSession(connector=connector) as session:
                async def worker():
                    while not self.stagnation:
                        try:
                            url = self.page_queue.get_nowait()
                        except asyncio.QueueEmpty:
                            await asyncio.sleep(0.2)
                            try:
                                url = self.page_queue.get_nowait()
                            except asyncio.QueueEmpty:
                                break
                        await self.process_page(session, url, download_semaphore)
                        self.page_queue.task_done()

                workers = [asyncio.create_task(worker()) for _ in range(self.max_crawl_workers)]
                await asyncio.gather(*workers)
        finally:
            await self.log("[*] Crawl complete.", force_print=True)
            await self._close_handles()


if __name__ == "__main__":
    crawler = ProceduralCrawler(
        "https://lhohq.info",
        window_size=1000,
        threshold=0.001,
        max_crawl_workers=20,
        max_download_workers=10,
        print_every=10
    )
    asyncio.run(crawler.crawl())