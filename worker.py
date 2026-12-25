import time
import random
import traceback
from datetime import datetime
from concurrent.futures import ThreadPoolExecutor
from typing import Dict, Any, Optional

from config import (
    DEFAULT_CONCURRENCY,
    MAX_CONCURRENCY,
    MIN_DELAY_BETWEEN_UPLOADS,
    MAX_DELAY_BETWEEN_UPLOADS,
    SCREENSHOTS_DIR
)
import db
from browser import BrowserSession
from studio import verify_login, switch_to_brand_channel, upload_video_to_studio, LoginRequiredError

def process_single_job(job: Dict[str, Any], headless: bool = True) -> bool:
    """
    Executes a single upload job for its assigned channel and profile.
    """
    job_id = job["id"]
    profile_id = job["profile_id"]
    channel_name = job["channel_name"]
    
    print(f"\n==================================================")
    print(f"[START] Processing Job #{job_id}")
    print(f"Profile: {profile_id} | Channel: '{channel_name}'")
    print(f"Video: {job['video_path']}")
    print(f"==================================================")

    db.update_job_status(job_id, status="in_progress")
    db.log_activity(f"Started upload Job #{job_id} for channel '{channel_name}'", profile_id=profile_id, channel_id=job["channel_id"])

    session = None
    try:
        session = BrowserSession(profile_id=profile_id, headless=headless)
        session.open()

        # Step 1: Verify Google login state
        verify_login(session.page, profile_id)

        # Step 2: Switch to the specific Brand Channel
        switch_to_brand_channel(session.page, target_channel_name=channel_name)

        # Step 3: Run the upload workflow in Studio
        video_url = upload_video_to_studio(session.page, job)

        # Step 4: Mark success
        db.update_job_status(job_id, status="completed", video_url=video_url)
        db.log_activity(f"Job #{job_id} completed successfully. Link: {video_url}", profile_id=profile_id, channel_id=job["channel_id"])
        print(f"[SUCCESS] Job #{job_id} finished successfully!")
        return True

    except LoginRequiredError as lre:
        err_msg = f"Login required for profile {profile_id}: {lre}"
        print(f"[ERROR] {err_msg}")
        db.update_job_status(job_id, status="failed", error_message=err_msg)
        db.log_activity(err_msg, level="ERROR", profile_id=profile_id, channel_id=job["channel_id"])
        return False

    except Exception as e:
        err_msg = str(e)
        stack = traceback.format_exc()
        print(f"[EXCEPTION] Job #{job_id} failed: {err_msg}\n{stack}")

        screenshot_file = SCREENSHOTS_DIR / f"job_{job_id}_error_{int(time.time())}.png"
        if session and session.page:
            try:
                session.page.screenshot(path=str(screenshot_file))
                err_msg += f" (Screenshot saved: {screenshot_file.name})"
            except Exception:
                pass

        db.update_job_status(job_id, status="failed", error_message=err_msg)
        db.log_activity(f"Job #{job_id} failed: {err_msg}", level="ERROR", profile_id=profile_id, channel_id=job["channel_id"])
        return False

    finally:
        if session:
            session.close()

def run_worker_loop(concurrency: int = DEFAULT_CONCURRENCY, continuous: bool = False, headless: bool = True):
    """
    Main runner: pulls pending jobs and executes them 1-by-1 (concurrency=1)
    or 2-by-2 (concurrency=2).
    """
    concurrency = min(concurrency, MAX_CONCURRENCY)
    recovered = db.recover_interrupted_upload_jobs()
    if recovered:
        print(f"[*] Recovered {recovered} interrupted upload job(s) back to 'pending'.")
    print(f"\n[*] Starting YouTube Automation Worker (Concurrency: {concurrency}, Headless: {headless})")
    print(f"[*] Delay between consecutive uploads: {MIN_DELAY_BETWEEN_UPLOADS}-{MAX_DELAY_BETWEEN_UPLOADS}s")
    
    while True:
        pending_jobs = db.get_pending_jobs(limit=concurrency)
        if not pending_jobs:
            if not continuous:
                print("\n[OK] No more pending jobs in queue. Worker stopped.")
                break
            else:
                print("[*] Queue empty. Waiting 30s before checking again... (Press Ctrl+C to stop)")
                time.sleep(30)
                continue

        if concurrency == 1:
            for job in pending_jobs:
                process_single_job(job, headless=headless)
                delay = random.uniform(MIN_DELAY_BETWEEN_UPLOADS, MAX_DELAY_BETWEEN_UPLOADS)
                print(f"[*] Human jitter cooldown: resting for {int(delay)} seconds before next task...")
                time.sleep(delay)
        else:
            # Concurrency = 2 (ensure different profiles to prevent concurrent session conflicts)
            with ThreadPoolExecutor(max_workers=concurrency) as executor:
                futures = [executor.submit(process_single_job, job, headless) for job in pending_jobs]
                for future in futures:
                    future.result()

            delay = random.uniform(MIN_DELAY_BETWEEN_UPLOADS, MAX_DELAY_BETWEEN_UPLOADS)
            print(f"[*] Batch finished. Cooling down for {int(delay)}s...")
            time.sleep(delay)

if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description="YouTube Network Upload Worker")
    parser.add_argument("--concurrency", type=int, default=1, choices=[1, 2], help="Number of simultaneous jobs (1 or 2)")
    parser.add_argument("--continuous", action="store_true", help="Keep running and polling for new jobs")
    parser.add_argument("--headful", action="store_true", help="Show browser window during uploads")
    args = parser.parse_args()

    run_worker_loop(concurrency=args.concurrency, continuous=args.continuous, headless=not args.headful)
