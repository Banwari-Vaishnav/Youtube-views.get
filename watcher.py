import time
import random
import threading
from pathlib import Path
from typing import Dict, Any, Optional
from playwright.sync_api import Page, TimeoutError as PlaywrightTimeout

import db
from config import SCREENSHOTS_DIR
from browser import BrowserSession
from studio import switch_to_brand_channel

# Global stop event for instant user cancellation
stop_event = threading.Event()

def request_stop():
    stop_event.set()

def reset_stop():
    stop_event.clear()

def is_stop_requested() -> bool:
    return stop_event.is_set()

def human_jitter_sleep(min_s: float = 1.0, max_s: float = 3.0):
    time.sleep(random.uniform(min_s, max_s))

def watch_youtube_short(page: Page, video_url: str, duration_sec: int, like_video: bool = False) -> int:
    """
    Navigates to the YouTube Short, simulates watching for duration_sec,
    and checks stop_event every second for immediate cancellation.
    """
    if is_stop_requested():
        return 0

    # Block heavy fonts and ad/analytics trackers to minimize CPU & bandwidth
    try:
        def _route_optimizer(route):
            req = route.request
            if req.resource_type == "font":
                return route.abort()
            url_low = req.url.lower()
            if any(t in url_low for t in ("google-analytics.com", "doubleclick.net", "adservice.google.com", "stats.g.doubleclick.net", "play.google.com/log")):
                return route.abort()
            return route.continue_()
            
        page.route("**/*", _route_optimizer)
    except Exception:
        pass

    print(f"[*] Navigating to Short: {video_url}")
    page.goto(video_url, wait_until="domcontentloaded", timeout=45000)
    human_jitter_sleep(1.5, 2.5)

    # Guard against YouTube redirects leaving the browser on home/studio instead of the Short
    if "/shorts/" not in page.url and "watch?v=" not in page.url:
        print(f"[!] Page landed on '{page.url}', retrying navigation to {video_url}...")
        page.goto(video_url, wait_until="domcontentloaded", timeout=45000)
        human_jitter_sleep(1.5, 2.5)

    if is_stop_requested():
        return 0

    # 1. Ensure player is hydrated, drop video quality to 144p/240p (saves ~80% CPU/bandwidth), and ensure playback is actually running
    try:
        video_player = page.locator("video, #shorts-player, ytd-shorts-player").first
        video_player.wait_for(state="attached", timeout=8000)
        is_playing = page.evaluate("""() => {
            try {
                const p = document.getElementById('shorts-player') || document.getElementById('movie_player');
                if (p && p.setPlaybackQualityRange) p.setPlaybackQualityRange('tiny', 'small');
                if (p && p.setPlaybackQuality) p.setPlaybackQuality('tiny');
                const v = document.querySelector('video');
                if (v) {
                    v.muted = true;
                    if (v.paused) {
                        if (p && p.playVideo) p.playVideo();
                        v.play().catch(() => {});
                    }
                    return !v.paused;
                }
            } catch (e) {}
            return false;
        }""")
        time.sleep(0.8)
        still_paused = page.evaluate("() => { const v = document.querySelector('video'); return v ? v.paused : false; }")
        if still_paused:
            # Fallback: click the dedicated player play button or press 'k' (YouTube play/pause shortcut)
            play_btn = page.locator("button.ytp-large-play-button, button.ytp-play-button[aria-label*='Play' i]").first
            if play_btn.is_visible(timeout=1500):
                play_btn.click(force=True)
            else:
                page.keyboard.press("k")
            time.sleep(0.8)
    except Exception:
        pass

    # 2. Watch loop with instant 1-second stop responsiveness
    print(f"[*] Watching Short for {duration_sec}s (can be stopped anytime)...")
    start_time = time.time()
    elapsed = 0

    while elapsed < duration_sec:
        if is_stop_requested():
            print("[STOP] User aborted task! Stopping playback immediately.")
            return int(time.time() - start_time)

        time.sleep(1)
        elapsed = int(time.time() - start_time)

        if elapsed % 7 == 0:
            try:
                page.mouse.move(random.randint(400, 800), random.randint(300, 600))
            except Exception:
                pass

    actual_duration = int(time.time() - start_time)
    print(f"[*] Finished watching. Total watch time: {actual_duration}s")

    # 3. Optional Like (only if not aborted)
    if like_video and not is_stop_requested():
        try:
            print("[*] Checking like button state...")
            # Wake up overlay with mouse movement
            try:
                page.mouse.move(600, 400)
                time.sleep(0.5)
            except Exception:
                pass

            # Target like button directly (modern Shorts view-model, active reel, or standard player)
            like_btn = page.locator(
                "ytd-reel-video-renderer[is-active] like-button-view-model button, "
                "like-button-view-model button, "
                "button[aria-label*='like this video' i], "
                "button[aria-label*='unlike' i], "
                "#like-button button, "
                "ytd-like-button-renderer button"
            ).first
            like_btn.wait_for(state="attached", timeout=10000)

            # Wait up to 3s for aria-pressed to hydrate to a definitive 'true' or 'false'
            pressed = ""
            label = ""
            for _ in range(6):
                pressed = str(like_btn.get_attribute("aria-pressed") or "").lower().strip()
                label = str(like_btn.get_attribute("aria-label") or "").lower().strip()
                if pressed in ("true", "false"):
                    break
                time.sleep(0.5)

            is_already_liked = (pressed == "true") or ("unlike" in label) or ("remove like" in label)

            if is_already_liked:
                print(f"[*] Pre-like check: ALREADY LIKED by this channel (pressed={pressed}). Skipping click to preserve like.")
            elif pressed != "false":
                print(f"[!] Pre-like check: Ambiguous button state (pressed='{pressed}', label='{label}'). Skipping click to avoid accidental unlike.")
            else:
                # Re-verify after a short pause before clicking so stale state never causes an unlike
                time.sleep(0.4)
                recheck_pressed = str(like_btn.get_attribute("aria-pressed") or "").lower().strip()
                if recheck_pressed != "false":
                    print(f"[*] Pre-like recheck: state is '{recheck_pressed}'. Skipping click to preserve like.")
                else:
                    print(f"[*] Pre-like check: NOT liked yet (pressed='false'). Clicking Like button...")
                    like_btn.click(force=True)
                    time.sleep(3.5)
                    new_pressed = str(like_btn.get_attribute("aria-pressed") or "").lower().strip()
                    if new_pressed == "false":
                        print("[!] First click stayed 'false', retrying click once...")
                        like_btn.click(force=True)
                        time.sleep(3.5)
                        new_pressed = str(like_btn.get_attribute("aria-pressed") or "").lower().strip()
                    print(f"[OK] Like action registered! (Final state: {new_pressed})")
        except Exception as e:
            print(f"[!] Note while attempting like (url={page.url}): {e}")
    else:
        print("[*] Target is watch-only (no like requested for this session).")

    return actual_duration

# Cache to avoid repeatedly loading /channel_switcher on every single job
_profile_active_channel: Dict[str, str] = {}
_profile_channel_lock = threading.Lock()

def process_single_watch_job(job: Dict[str, Any], headless: bool = True) -> bool:
    if is_stop_requested():
        db.update_watch_job_status(job["id"], status="cancelled", error_message="Cancelled by user")
        return False

    job_id = job["id"]
    profile_id = job["profile_id"]
    channel_name = job["channel_name"]
    video_url = job["video_url"]
    target_duration = job["target_duration"]
    like_video = bool(job.get("like_video", 0))

    print(f"\n==================================================")
    print(f"[START] Processing Watch Job #{job_id}")
    print(f"Account: {profile_id} | Channel: '{channel_name}'")
    print(f"Target Duration: {target_duration}s | Like: {like_video}")
    print(f"Video URL: {video_url}")
    print(f"==================================================")

    db.update_watch_job_status(job_id, status="watching")
    db.log_activity(f"Started watching {video_url} as '{channel_name}' ({target_duration}s)", profile_id=profile_id, channel_id=job["channel_id"])

    session = None
    try:
        session = BrowserSession(profile_id=profile_id, headless=headless)
        session.open()

        if is_stop_requested():
            db.update_watch_job_status(job_id, status="cancelled", error_message="Cancelled by user")
            return False

        # Only switch channel if this dedicated profile is not already confirmed on the target channel
        with _profile_channel_lock:
            cached_channel = _profile_active_channel.get(profile_id)
        if cached_channel != channel_name:
            try:
                switch_to_brand_channel(session.page, target_channel_name=channel_name, open_studio=False)
                with _profile_channel_lock:
                    _profile_active_channel[profile_id] = channel_name
            except Exception as e:
                print(f"[!] Channel switch warning for '{channel_name}': {e}. Proceeding directly to Short...")

        if is_stop_requested():
            db.update_watch_job_status(job_id, status="cancelled", error_message="Cancelled by user")
            return False

        # Watch & Like
        actual_duration = watch_youtube_short(session.page, video_url, target_duration, like_video)

        if is_stop_requested():
            db.update_watch_job_status(job_id, status="cancelled", actual_duration=actual_duration, error_message="Cancelled by user")
            return False

        # Mark completed
        db.update_watch_job_status(job_id, status="completed", actual_duration=actual_duration)
        db.log_activity(f"Job #{job_id} finished watching ({actual_duration}s)", profile_id=profile_id, channel_id=job["channel_id"])
        print(f"[SUCCESS] Job #{job_id} completed successfully! ({actual_duration}s watched)")
        return True

    except Exception as e:
        err_msg = str(e)
        print(f"[ERROR] Watch Job #{job_id} failed: {err_msg}")
        db.update_watch_job_status(job_id, status="failed", error_message=err_msg)
        return False

    finally:
        if session:
            try:
                session.close()
            except Exception:
                pass
