"""
Pull live data-role postings from the Himalayas job API.

The API exposes no server-side filter and caps page size at 20, so this pages
through the feed and keeps only postings that pass the role filter below. Pages
are fetched concurrently - sequentially this takes ~25 minutes, which is too
slow to be reproducible.

Raw output is JSONL so the analysis step does not re-hit the API.

Run:  python src/fetch_jobs.py [max_pages]
Out:  data/raw/jobs.jsonl, data/raw/fetch_meta.json
"""
from __future__ import annotations

import json
import re
import sys
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from pathlib import Path

BASE = "https://himalayas.app/jobs/api"
HEADERS = {"User-Agent": "Mozilla/5.0 (research; data-portfolio-project)"}
PAGE = 20
WORKERS = 8

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"

DATA_PARENTS = {"data science"}
DATA_TITLE_RX = re.compile(
    r"\b("
    r"data (analyst|scientist|engineer|architect|science|analytics)"
    r"|analytics (engineer|manager|lead|specialist|analyst)"
    r"|business intelligence"
    r"|bi (analyst|developer)"
    r"|machine learning"
    r"|ml (engineer|scientist)"
    r"|product analyst"
    r"|insights analyst"
    r"|quantitative analyst"
    r")\b",
    re.IGNORECASE,
)


def is_data_role(job: dict) -> bool:
    parents = {str(p).lower() for p in (job.get("parentCategories") or [])}
    if parents & DATA_PARENTS:
        return True
    return bool(DATA_TITLE_RX.search(job.get("title") or ""))


def fetch_page(offset: int, retries: int = 3) -> dict | None:
    url = f"{BASE}?limit={PAGE}&offset={offset}"
    for attempt in range(retries):
        try:
            req = urllib.request.Request(url, headers=HEADERS)
            with urllib.request.urlopen(req, timeout=30) as r:
                return json.load(r)
        except Exception:  # noqa: BLE001 - network errors vary by platform
            if attempt == retries - 1:
                return None
            time.sleep(1.0 * (attempt + 1))
    return None


def main() -> None:
    max_pages = int(sys.argv[1]) if len(sys.argv) > 1 else 300
    RAW.mkdir(parents=True, exist_ok=True)

    offsets = [i * PAGE for i in range(max_pages)]
    payloads: list[dict] = []
    total_available = None
    failed = 0

    print(f"fetching {max_pages} pages with {WORKERS} workers ...", flush=True)
    with ThreadPoolExecutor(max_workers=WORKERS) as pool:
        futures = {pool.submit(fetch_page, off): off for off in offsets}
        for i, fut in enumerate(as_completed(futures), 1):
            res = fut.result()
            if res is None:
                failed += 1
            else:
                payloads.append(res)
                if total_available is None:
                    total_available = res.get("totalCount")
            if i % 100 == 0:
                print(f"  {i}/{max_pages} pages", flush=True)

    seen: set[str] = set()
    kept: list[dict] = []
    scanned = 0
    for payload in payloads:
        for job in payload.get("jobs") or []:
            scanned += 1
            guid = job.get("guid")
            if not guid or guid in seen:
                continue
            seen.add(guid)
            if is_data_role(job):
                kept.append(job)

    kept.sort(key=lambda j: j.get("pubDate") or "", reverse=True)

    out_path = RAW / "jobs.jsonl"
    with out_path.open("w", encoding="utf-8") as fh:
        for job in kept:
            fh.write(json.dumps(job, ensure_ascii=False) + "\n")

    meta = {
        "fetched_at": datetime.now(timezone.utc).isoformat(),
        "source": BASE,
        "pages_requested": max_pages,
        "pages_failed": failed,
        "postings_scanned": scanned,
        "data_postings_kept": len(kept),
        "total_available_at_fetch": total_available,
    }
    (RAW / "fetch_meta.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")

    print(f"\nscanned {scanned:,} postings -> kept {len(kept):,} data roles ({failed} pages failed)")
    print(f"wrote {out_path}")


if __name__ == "__main__":
    main()
