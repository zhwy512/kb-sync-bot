import sys
import time
from datetime import datetime, timezone

import scraper
import uploader


def run_sync() -> int:
    start = time.time()
    ts = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
    print("=" * 60)
    print(f"[JOB] Starting KB daily sync at {ts}")
    print("=" * 60)

    # Step 1: Scrape latest articles & update local Markdown/state
    print("\n[STEP 1/2] Running scraper...")
    scraper.run_scraper()

    # Step 2: Upload only new/updated articles (delta sync)
    print("\n[STEP 2/2] Running delta uploader...")
    summary = uploader.upload_articles()

    elapsed = time.time() - start
    print(f"\n[JOB] Sync finished in {elapsed:.1f}s | {summary}")

    # Exit non-zero if any upload failed so schedulers can alert
    return 1 if summary["failed"] > 0 else 0


if __name__ == "__main__":
    sys.exit(run_sync())