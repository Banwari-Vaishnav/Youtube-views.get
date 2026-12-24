import os
import sys
import re
import time
import random
import threading
import webbrowser
from contextlib import asynccontextmanager
from pathlib import Path
from typing import List, Optional
from concurrent.futures import ThreadPoolExecutor, as_completed
from pydantic import BaseModel
from fastapi import FastAPI
from fastapi.responses import HTMLResponse, JSONResponse
import uvicorn

import db
import config
import watcher
from watcher import process_single_watch_job
import auto_mobile_rotator

@asynccontextmanager
async def lifespan(_app: FastAPI):
    recovered = db.recover_interrupted_watch_jobs()
    if recovered:
        print(f"[STARTUP] Recovered {recovered} interrupted 'watching' job(s) back to 'pending'.")
    yield

app = FastAPI(title="YouTube Short Viewer & Engagement Hub", lifespan=lifespan)

# Global background worker settings & state
worker_running = False
worker_thread: Optional[threading.Thread] = None
worker_lock = threading.Lock()
worker_generation = 0

# Configurable execution parameters
worker_concurrency = 1        # Parallel watchers per cycle
rotate_ip_enabled = True      # Enable mobile IP rotation
rotate_every_n_cycles = 1     # Rotate after how many cycles
hit_size = 0                  # Views per hit (0 = continuous, no pause)
hit_cooldown_seconds = 0      # Wait duration between hits in seconds
views_in_current_hit = 0      # Views executed in current hit
hit_cooldown_remaining = 0    # Live countdown (seconds) between hits
cycle_count = 0
last_rotated_ip = "Unknown"

def _detect_initial_ip():
    global last_rotated_ip
    try:
        ip = auto_mobile_rotator.get_current_public_ip()
        if ip and ip != "Unknown":
            last_rotated_ip = ip
    except Exception:
        pass

threading.Thread(target=_detect_initial_ip, daemon=True).start()

def clean_youtube_url(raw_url: str) -> str:
    """Extract clean YouTube video ID while preserving /shorts/ vs /watch?v= format."""
    raw_url = raw_url.strip()
    match = re.search(r'(?:v=|shorts\/|youtu\.be\/)([a-zA-Z0-9_-]{11})', raw_url)
    if match:
        video_id = match.group(1)
        if "/shorts/" in raw_url:
            return f"https://www.youtube.com/shorts/{video_id}"
        return f"https://www.youtube.com/watch?v={video_id}"
    if raw_url.startswith(("http://", "https://")):
        return raw_url
    return f"https://{raw_url}"

def background_watch_worker(run_id: int):
    global worker_running, cycle_count, last_rotated_ip, views_in_current_hit, hit_cooldown_remaining
    print(f"\n[WATCH WORKER #{run_id}] Started (Concurrency: {worker_concurrency}, Rotate every {rotate_every_n_cycles} cycles, Hit: {hit_size or 'Continuous'} / Cooldown: {hit_cooldown_seconds}s)")
    
    while worker_running and run_id == worker_generation:
        # Cap batch size to not overshoot exact hit_size
        batch_limit = worker_concurrency
        if hit_size > 0:
            remaining_in_hit = max(1, hit_size - views_in_current_hit)
            batch_limit = min(worker_concurrency, remaining_in_hit)

        # Pull up to batch_limit jobs with distinct profiles to avoid Chrome singleton locks
        pending_jobs = db.get_pending_watch_jobs_distinct(limit=batch_limit)
        if not pending_jobs:
            time.sleep(2)
            continue
            
        cycle_count += 1
        active_count = len(pending_jobs)
        print(f"\n==================================================")
        print(f"[CYCLE #{cycle_count}] Launching {active_count} parallel watcher(s)")
        print(f"Channels: {', '.join([j['channel_name'] for j in pending_jobs])}")
        print(f"==================================================")

        # Run jobs in parallel using distinct profiles
        if active_count == 1:
            try:
                process_single_watch_job(pending_jobs[0], headless=True)
            except Exception as e:
                print(f"[CYCLE ERROR] Job failed: {e}")
        else:
            def _staggered_watch_job(idx: int, j: dict):
                if idx > 0:
                    # Smooth out CPU, RAM and network startup spikes across 3.5s
                    time.sleep(idx * 0.35)
                return process_single_watch_job(j, headless=True)

            with ThreadPoolExecutor(max_workers=active_count) as executor:
                futures = [executor.submit(_staggered_watch_job, idx, job) for idx, job in enumerate(pending_jobs)]
                for f in as_completed(futures):
                    try:
                        f.result()
                    except Exception as e:
                        print(f"[CYCLE ERROR] Worker thread exception: {e}")

        if not worker_running or run_id != worker_generation:
            break

        views_in_current_hit += active_count

        # Check if IP rotation is due after this cycle
        if rotate_ip_enabled and (cycle_count % rotate_every_n_cycles == 0):
            print(f"\n[*] [CYCLE #{cycle_count}] Triggering Mobile IP Rotation via USB ADB...")
            rot_res = auto_mobile_rotator.rotate_once()
            if rot_res.get("success"):
                last_rotated_ip = rot_res.get("new_ip", "Unknown")
                print(f"[SUCCESS] Mobile IP Rotated to: {last_rotated_ip}")
            else:
                print(f"[!] Rotation note: {rot_res.get('error')}")

        # Check if current hit is complete and a cooldown before the next hit is configured
        if hit_size > 0 and views_in_current_hit >= hit_size:
            has_more = db.get_watch_queue_summary().get("pending", 0) > 0
            views_in_current_hit = 0
            if has_more and hit_cooldown_seconds > 0:
                print(f"\n[HIT COMPLETE] Reached {hit_size} views. Waiting {hit_cooldown_seconds}s before next hit...")
                hit_cooldown_remaining = hit_cooldown_seconds
                while hit_cooldown_remaining > 0:
                    if not worker_running or run_id != worker_generation or watcher.is_stop_requested():
                        break
                    time.sleep(1.0)
                    hit_cooldown_remaining -= 1
                hit_cooldown_remaining = 0
                continue

        # Interruptible cooldown between cycles
        jitter = random.uniform(12.0, 20.0)
        print(f"[*] Cycle #{cycle_count} complete. Resting for {int(jitter)}s before next cycle...")
        slept = 0.0
        while slept < jitter:
            if not worker_running or run_id != worker_generation or watcher.is_stop_requested():
                break
            time.sleep(1.0)
            slept += 1.0
        
    hit_cooldown_remaining = 0
    print(f"[WATCH WORKER #{run_id}] Worker stopped.")

def ensure_worker_started():
    global worker_running, worker_thread, worker_generation
    with worker_lock:
        if worker_running and worker_thread and worker_thread.is_alive():
            return
        # If an older thread is still winding down after a stop, wait cleanly before starting a new one
        if worker_thread and worker_thread.is_alive():
            print("[WATCH WORKER] Waiting for previous worker cycle to finish exiting...")
            worker_thread.join(timeout=15)
        watcher.reset_stop()
        worker_generation += 1
        worker_running = True
        worker_thread = threading.Thread(target=background_watch_worker, args=(worker_generation,), daemon=True)
        worker_thread.start()

class LinkAssignment(BaseModel):
    video_url: str
    channel_ids: List[str]

class WatchQueuePayload(BaseModel):
    video_url: Optional[str] = None
    channel_ids: Optional[List[str]] = None
    links: Optional[List[LinkAssignment]] = None
    min_seconds: int = 20
    max_seconds: int = 45
    like_video: bool = True
    like_percentage: int = 70      # 0 to 100% chance to like
    repeat_rounds: int = 1         # Repeat each channel X times
    concurrency: int = 10
    rotate_ip: bool = True
    rotate_cycles: int = 1
    hit_size: int = 0
    hit_cooldown_seconds: int = 0

@app.get("/api/data")
def get_dashboard_data():
    global last_rotated_ip
    profiles = db.get_all_profiles()
    channels = db.get_all_channels()
    summary = db.get_watch_queue_summary()
    
    with db.get_connection() as conn:
        recent_jobs = conn.execute("""
        SELECT q.*, c.name as channel_name, c.handle as channel_handle, p.email as profile_email, p.id as profile_id
        FROM watch_queue q
        JOIN channels c ON q.channel_id = c.id
        JOIN profiles p ON c.profile_id = p.id
        ORDER BY 
            CASE q.status 
                WHEN 'watching' THEN 1 
                WHEN 'completed' THEN 2 
                WHEN 'failed' THEN 3 
                WHEN 'pending' THEN 4 
                ELSE 5 
            END ASC,
            CASE WHEN q.status = 'completed' THEN q.completed_at END DESC,
            q.id ASC
        LIMIT 500
        """).fetchall()
        
    return {
        "worker_running": worker_running,
        "concurrency": worker_concurrency,
        "rotate_ip_enabled": rotate_ip_enabled,
        "rotate_every_n_cycles": rotate_every_n_cycles,
        "hit_size": hit_size,
        "hit_cooldown_seconds": hit_cooldown_seconds,
        "views_in_current_hit": views_in_current_hit,
        "hit_cooldown_remaining": hit_cooldown_remaining,
        "cycle_count": cycle_count,
        "current_ip": last_rotated_ip if last_rotated_ip != "Unknown" else "Detecting...",
        "profiles": profiles,
        "channels": [c for c in channels if not c["name"].startswith("Channel #")],
        "queue": [dict(j) for j in recent_jobs],
        "summary": summary
    }

@app.post("/api/queue-watch")
def queue_watch_task(payload: WatchQueuePayload):
    global worker_thread, worker_running, worker_concurrency, rotate_ip_enabled, rotate_every_n_cycles, hit_size, hit_cooldown_seconds, views_in_current_hit, hit_cooldown_remaining

    # Support both new multi-link assignments and legacy single-link payload
    assignments: List[LinkAssignment] = []
    if payload.links:
        for item in payload.links:
            u = item.video_url.strip()
            if u and item.channel_ids:
                assignments.append(LinkAssignment(video_url=clean_youtube_url(u), channel_ids=list(item.channel_ids)))
    elif payload.video_url and payload.video_url.strip() and payload.channel_ids:
        assignments.append(LinkAssignment(video_url=clean_youtube_url(payload.video_url.strip()), channel_ids=list(payload.channel_ids)))

    if not assignments:
        return JSONResponse({"success": False, "error": "Please provide at least 1 valid link with 1 assigned bot."}, status_code=400)

    # Update runtime parameters from UI
    worker_concurrency = max(1, min(10, payload.concurrency))
    rotate_ip_enabled = payload.rotate_ip
    rotate_every_n_cycles = max(1, payload.rotate_cycles)
    hit_size = max(0, payload.hit_size)
    hit_cooldown_seconds = max(0, payload.hit_cooldown_seconds)
    views_in_current_hit = 0
    hit_cooldown_remaining = 0

    min_s = max(5, payload.min_seconds)
    max_s = max(min_s, payload.max_seconds)
    repeat_rounds = max(1, min(100, payload.repeat_rounds))
    like_pct = max(0, min(100, payload.like_percentage)) if payload.like_video else 0

    batch_jobs = []
    likes_planned = 0
    for round_idx in range(repeat_rounds):
        # Interleave jobs across links per round so multiple links run concurrently
        per_link_lists = []
        for item in assignments:
            ch_list = list(item.channel_ids)
            if round_idx > 0:
                random.shuffle(ch_list)
            per_link_lists.append((item.video_url, ch_list))

        max_len = max(len(chs) for _, chs in per_link_lists)
        for i in range(max_len):
            for url, chs in per_link_lists:
                if i < len(chs):
                    duration = random.randint(min_s, max_s)
                    will_like = (random.randint(1, 100) <= like_pct) if payload.like_video else False
                    if will_like:
                        likes_planned += 1
                    batch_jobs.append((chs[i], url, duration, 1 if will_like else 0))

    queued_count = db.add_watch_jobs_batch(batch_jobs)

    # Start worker safely (prevents duplicate concurrent worker threads)
    ensure_worker_started()

    return {
        "success": True,
        "queued_count": queued_count,
        "links_count": len(assignments),
        "likes_planned": likes_planned,
        "like_percentage": like_pct,
        "repeat_rounds": repeat_rounds,
        "concurrency": worker_concurrency,
        "rotate_every": rotate_every_n_cycles
    }

@app.post("/api/worker/toggle")
def toggle_worker():
    global worker_running, worker_generation
    if worker_running:
        worker_generation += 1
        worker_running = False
        return {"worker_running": False, "message": "Worker will pause after current cycle."}
    else:
        ensure_worker_started()
        return {"worker_running": True, "message": "Worker started."}

@app.post("/api/worker/stop-all")
def stop_all_tasks():
    global worker_running, worker_generation, views_in_current_hit, hit_cooldown_remaining
    worker_generation += 1
    worker_running = False
    views_in_current_hit = 0
    hit_cooldown_remaining = 0
    # Signal all active watchers to abort immediately
    watcher.request_stop()
    # Cancel all pending and watching tasks in DB
    cancelled = db.cancel_all_watch_jobs()
    print(f"\n[EMERGENCY STOP] Stopped worker and cancelled {cancelled} tasks.")
    return {"success": True, "cancelled": cancelled, "message": f"Emergency stop executed. Cancelled {cancelled} tasks."}

@app.post("/api/queue/clear")
def clear_queue_history():
    deleted = db.clear_completed_watch_jobs()
    return {"success": True, "deleted": deleted, "message": f"Cleared {deleted} tasks from queue history."}

@app.get("/", response_class=HTMLResponse)
def serve_ui():
    html_file = Path(__file__).parent / "ui_template.html"
    return HTMLResponse(content=html_file.read_text(encoding="utf-8"))

def is_port_in_use(port: int) -> bool:
    import socket
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        return s.connect_ex(('127.0.0.1', port)) == 0

def start():
    port = 8000
    url = f"http://localhost:{port}"

    if is_port_in_use(port):
        print(f"\n=======================================================")
        print(f"📺 YouTube Short Viewer Hub is ALREADY running at: {url}")
        print(f"=======================================================\n")
        return

    print(f"\n=======================================================")
    print(f"📺 YouTube Short Viewer & Engagement Hub")
    print(f"Server running at: {url}")
    print(f"=======================================================\n")

    uvicorn.run("ui:app", host="127.0.0.1", port=port, reload=False)

if __name__ == "__main__":
    start()
