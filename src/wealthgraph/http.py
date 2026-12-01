"""A small, polite HTTP client shared by every collector.

- per-host rate limiting (SEC allows ~10 req/s; we default lower)
- retries with exponential backoff on 429 / 5xx / network errors, honouring Retry-After
- every successful response is written to data/raw and logged to a provenance manifest
  (url, local path, retrieval timestamp, sha256) so any output field can be traced back
- cache-first: if the raw file already exists we do not hit the network again
"""

from __future__ import annotations

import hashlib
import json
import logging
import threading
import time
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlparse

import requests

from .config import MANIFEST, ROOT

log = logging.getLogger(__name__)

RETRY_STATUS = {429, 500, 502, 503, 504}


class FetchError(RuntimeError):
    """Raised when a source cannot be fetched after all retries."""


class PoliteClient:
    def __init__(
        self,
        user_agent: str,
        min_interval_s: float = 0.15,
        max_retries: int = 5,
        timeout_s: float = 30.0,
    ) -> None:
        self.session = requests.Session()
        self.session.headers.update({"User-Agent": user_agent, "Accept-Encoding": "gzip, deflate"})
        self.min_interval_s = min_interval_s
        self.max_retries = max_retries
        self.timeout_s = timeout_s
        self._last_hit: dict[str, float] = {}
        self._lock = threading.Lock()

    def _throttle(self, host: str) -> None:
        # reserve the next slot under the lock, sleep outside it (threads on other hosts proceed)
        with self._lock:
            now = time.monotonic()
            slot = max(now, self._last_hit.get(host, 0) + self.min_interval_s)
            self._last_hit[host] = slot
        if slot > now:
            time.sleep(slot - now)

    def get(self, url: str, **kwargs) -> requests.Response:
        host = urlparse(url).netloc
        last_exc: Exception | None = None
        for attempt in range(self.max_retries + 1):
            self._throttle(host)
            try:
                resp = self.session.get(url, timeout=self.timeout_s, **kwargs)
            except requests.RequestException as exc:  # DNS, reset, timeout
                last_exc = exc
                delay = 2**attempt
            else:
                if resp.status_code not in RETRY_STATUS:
                    return resp
                retry_after = resp.headers.get("Retry-After", "")
                delay = float(retry_after) if retry_after.isdigit() else 2**attempt
                last_exc = FetchError(f"HTTP {resp.status_code} for {url}")
            if attempt < self.max_retries:
                log.warning("retry %d/%d in %.0fs: %s", attempt + 1, self.max_retries, delay, last_exc)
                time.sleep(min(delay, 60))
        raise FetchError(f"giving up on {url}: {last_exc}")

    def fetch_to_file(self, url: str, dest: Path, source: str, refresh: bool = False) -> Path:
        """Download url to dest (cache-first) and record provenance. Returns dest."""
        if dest.exists() and dest.stat().st_size > 0 and not refresh:
            return dest
        resp = self.get(url)
        if resp.status_code != 200:
            raise FetchError(f"HTTP {resp.status_code} for {url}")
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(resp.content)
        record_provenance(source, url, dest, resp.status_code, resp.content)
        return dest


def now_utc() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


_MANIFEST_LOCK = threading.Lock()


def record_provenance(source: str, url: str, path: Path, status: int, content: bytes) -> None:
    MANIFEST.parent.mkdir(parents=True, exist_ok=True)
    entry = {
        "source": source,
        "url": url,
        "path": str(path.relative_to(ROOT)) if path.is_relative_to(ROOT) else str(path),
        "retrieved_at": now_utc(),
        "http_status": status,
        "sha256": hashlib.sha256(content).hexdigest(),
        "bytes": len(content),
    }
    with _MANIFEST_LOCK, MANIFEST.open("a") as fh:
        fh.write(json.dumps(entry) + "\n")


def retrieval_dates() -> dict[str, dict]:
    """Latest manifest entry per local path -> used to stamp retrieval dates on outputs."""
    out: dict[str, dict] = {}
    if MANIFEST.exists():
        for line in MANIFEST.read_text().splitlines():
            if line.strip():
                rec = json.loads(line)
                out[rec["path"]] = rec
    return out
