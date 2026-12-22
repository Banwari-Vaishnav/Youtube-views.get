import time
import random
from pathlib import Path
from datetime import datetime
from typing import Optional, Dict, Any
from playwright.sync_api import Page, TimeoutError as PlaywrightTimeout
from config import SCREENSHOTS_DIR
import db

class YouTubeAutomationError(Exception):
    pass

class LoginRequiredError(YouTubeAutomationError):
    pass

def human_delay(min_sec: float = 1.0, max_sec: float = 2.5):
    """Sleep with small human-like jitter."""
    time.sleep(random.uniform(min_sec, max_sec))

def dismiss_dialogs(page: Page):
    """Dismiss common YouTube Studio introductory modals/tooltips."""
    selectors_to_dismiss = [
        "tp-yt-paper-dialog button:has-text('Dismiss')",
        "tp-yt-paper-dialog button:has-text('Got it')",
        "button[aria-label='Close']",
        "#close-button",
    ]
    for sel in selectors_to_dismiss:
        try:
            btn = page.locator(sel).first
            if btn.is_visible(timeout=1000):
                btn.click()
                human_delay(0.5, 1.0)
        except Exception:
            pass

def verify_login(page: Page, profile_id: str) -> bool:
    """Ensure session is active and not redirected to Google login."""
    page.goto("https://studio.youtube.com", wait_until="domcontentloaded", timeout=45000)
    human_delay(2.0, 3.5)
    
    current_url = page.url
    if "accounts.google.com" in current_url:
        screenshot_path = SCREENSHOTS_DIR / f"login_required_{profile_id}_{int(time.time())}.png"
        page.screenshot(path=str(screenshot_path))
        db.update_profile(profile_id, status="needs_login", notes=f"Session expired or login required. Screenshot: {screenshot_path.name}")
        raise LoginRequiredError(f"Profile {profile_id} is not logged in. Redirected to Google Sign-in: {current_url}")
        
    dismiss_dialogs(page)
    return True

def switch_to_brand_channel(page: Page, target_channel_name: str, open_studio: bool = True) -> bool:
    """
    Switches to the requested Brand Channel using YouTube's channel switcher page.
    Set open_studio=False for regular YouTube watching so YouTube Studio's late
    redirect never hijacks subsequent Shorts navigation.
    """
    print(f"[*] Navigating to channel switcher for target: '{target_channel_name}'...")
    page.goto("https://www.youtube.com/channel_switcher", wait_until="domcontentloaded", timeout=45000)

    # Check if we are signed in
    if "accounts.google.com" in page.url:
        raise LoginRequiredError("Session expired during channel switch.")

    # Wait for channel list items to render
    try:
        page.locator("ytd-account-item-renderer").first.wait_for(state="visible", timeout=15000)
    except Exception:
        pass
    human_delay(0.8, 1.5)

    if "accounts.google.com" in page.url:
        raise LoginRequiredError("Session expired during channel switch.")

    def _finish_switch():
        try:
            page.wait_for_url(lambda u: "channel_switcher" not in u, timeout=15000)
        except Exception:
            pass
        if open_studio:
            human_delay(1.5, 2.5)
            page.goto("https://studio.youtube.com", wait_until="domcontentloaded", timeout=45000)
            human_delay(2.0, 3.0)
            dismiss_dialogs(page)
        else:
            # Brief cookie settle before navigating straight to the Short URL
            human_delay(0.4, 0.8)

    # First attempt: direct match on channel name inside account items
    try:
        channel_locator = page.locator(f"ytd-account-item-renderer:has-text('{target_channel_name}'), a:has-text('{target_channel_name}')").first
        if channel_locator.is_visible(timeout=5000):
            channel_locator.click()
            print(f"[OK] Clicked channel '{target_channel_name}'. Waiting for switch...")
            _finish_switch()
            return True
    except Exception as e:
        print(f"[!] Exact match search error: {e}")

    # Fallback: check all channel cards and find closest match
    try:
        cards = page.locator("ytd-account-item-renderer").all()
        for card in cards:
            text = card.inner_text().strip()
            if target_channel_name.lower() in text.lower():
                card.click()
                print(f"[OK] Clicked matched channel card '{text}'.")
                _finish_switch()
                return True
    except Exception as e:
        print(f"[!] Fallback channel search error: {e}")

    print(f"[?] Channel '{target_channel_name}' not distinctly found in switcher list. Proceeding with active channel.")
    if open_studio:
        page.goto("https://studio.youtube.com", wait_until="domcontentloaded", timeout=45000)
    return False

def upload_video_to_studio(page: Page, job: Dict[str, Any]) -> str:
    """
    Executes the full YouTube Studio upload pipeline for a queued job.
    Returns the created video link.
    """
    job_id = job["id"]
    video_path = Path(job["video_path"])
    title = job["title"][:100]  # Max 100 characters for YouTube title
    description = job.get("description", "")[:5000]
    tags = job.get("tags", "")
    visibility = job.get("visibility", "PUBLIC").upper()
    made_for_kids = bool(job.get("made_for_kids", 0))

    if not video_path.exists():
        raise FileNotFoundError(f"Video file not found at: {video_path}")

    print(f"\n---> Starting Upload Job #{job_id}: '{title}' to Channel '{job.get('channel_name')}'")
    page.goto("https://studio.youtube.com", wait_until="domcontentloaded", timeout=45000)
    human_delay(2.0, 3.0)
    dismiss_dialogs(page)

    # 1. Click CREATE button
    create_button = None
    for selector in ["#create-icon", "button:has-text('Create')", "[aria-label='Create']", "#upload-button"]:
        try:
            btn = page.locator(selector).first
            if btn.is_visible(timeout=3000):
                create_button = btn
                break
        except Exception:
            pass

    if not create_button:
        # In case the channel is brand new with an empty dashboard upload button
        empty_upload = page.locator("button:has-text('Upload videos'), #upload-icon").first
        if empty_upload.is_visible(timeout=3000):
            create_button = empty_upload
            
    if not create_button:
        raise YouTubeAutomationError("Could not locate 'Create' or 'Upload' button on Studio dashboard.")

    create_button.click()
    human_delay(1.0, 2.0)

    # 2. Click "Upload videos" option from dropdown menu (if dropdown opened)
    try:
        upload_menu_item = page.locator("tp-yt-paper-item:has-text('Upload videos'), [test-id='upload-video-button']").first
        if upload_menu_item.is_visible(timeout=2000):
            upload_menu_item.click()
            human_delay(1.0, 2.0)
    except Exception:
        pass

    # 3. Handle File Input
    file_input = page.locator("input[type='file']").first
    file_input.wait_for(state="attached", timeout=15000)
    print(f"[*] Attaching file: {video_path.name}...")
    file_input.set_input_files(str(video_path))
    human_delay(3.0, 5.0)

    # 4. Wait for Upload Details dialog to load
    dialog = page.locator("ytcp-uploads-dialog")
    dialog.wait_for(state="visible", timeout=30000)
    print("[*] Upload dialog opened. Filling metadata...")

    # 5. Set Title
    try:
        title_box = page.locator("ytcp-mention-textbox[label*='Title' i] #textbox, #textbox[aria-label*='title' i]").first
        title_box.wait_for(state="visible", timeout=15000)
        title_box.click()
        # Clear existing text (often filename by default)
        page.keyboard.press("Control+A")
        page.keyboard.press("Backspace")
        human_delay(0.3, 0.7)
        title_box.fill(title)
        human_delay(0.5, 1.0)
    except Exception as e:
        print(f"[!] Warning while setting title: {e}")

    # 6. Set Description
    if description:
        try:
            desc_box = page.locator("ytcp-mention-textbox[label*='Description' i] #textbox, #textbox[aria-label*='Description' i]").first
            if desc_box.is_visible(timeout=5000):
                desc_box.click()
                desc_box.fill(description)
                human_delay(0.5, 1.0)
        except Exception as e:
            print(f"[!] Warning while setting description: {e}")

    # 7. Audience (Made for Kids)
    try:
        # Scroll down to audience section
        audience_sel = "[name='VIDEO_MADE_FOR_KIDS_MFK']" if made_for_kids else "[name='VIDEO_MADE_FOR_KIDS_NOT_MFK']"
        audience_radio = page.locator(audience_sel).first
        audience_radio.scroll_into_view_if_needed(timeout=5000)
        audience_radio.click()
        human_delay(0.5, 1.0)
    except Exception as e:
        print(f"[!] Warning setting audience option: {e}")

    # 8. Tags (Optional)
    if tags:
        try:
            show_more = page.locator("#toggle-button, button:has-text('Show more')").first
            if show_more.is_visible(timeout=3000):
                show_more.click()
                human_delay(0.8, 1.5)

            tags_input = page.locator("input[placeholder*='Add tag' i], #text-input[aria-label*='Tags' i]").first
            if tags_input.is_visible(timeout=4000):
                tags_input.scroll_into_view_if_needed()
                tags_input.click()
                tags_input.fill(tags)
                page.keyboard.press("Enter")
                human_delay(0.5, 1.0)
        except Exception as e:
            print(f"[!] Warning setting tags: {e}")

    # 9. Step through wizard to Visibility tab
    for step_num in range(1, 4):
        next_button = page.locator("#next-button").first
        next_button.wait_for(state="visible", timeout=10000)
        next_button.click()
        human_delay(1.5, 2.5)

    # 10. Select Visibility on Final Tab
    print(f"[*] Setting visibility to: {visibility}...")
    try:
        if visibility == "PUBLIC":
            page.locator("[name='PUBLIC'], tp-yt-paper-radio-button[name='PUBLIC']").first.click()
        elif visibility == "UNLISTED":
            page.locator("[name='UNLISTED'], tp-yt-paper-radio-button[name='UNLISTED']").first.click()
        elif visibility == "PRIVATE":
            page.locator("[name='PRIVATE'], tp-yt-paper-radio-button[name='PRIVATE']").first.click()
        human_delay(1.0, 2.0)
    except Exception as e:
        print(f"[!] Warning setting visibility: {e}")

    # 11. Extract Video Link if rendered
    video_url = ""
    try:
        link_elem = page.locator("a.ytcp-video-info, .video-url-fadeable a").first
        if link_elem.is_visible(timeout=3000):
            video_url = link_elem.get_attribute("href") or ""
    except Exception:
        pass

    # 12. Click Save / Publish
    done_button = page.locator("#done-button").first
    done_button.wait_for(state="visible", timeout=10000)
    done_button.click()
    print("[*] Clicked Save/Publish button. Waiting for confirmation...")
    human_delay(4.0, 6.0)

    # 13. Wait for post-upload dialog (e.g. "Video published" or "Upload complete")
    try:
        close_btn = page.locator("ytcp-uploads-still-processing-dialog #close-button, ytcp-video-share-dialog #close-button, #close-button").first
        if close_btn.is_visible(timeout=10000):
            close_btn.click()
            human_delay(1.0, 2.0)
    except Exception:
        pass

    print(f"[SUCCESS] Upload completed successfully! Video Link: {video_url or 'Published'}")
    return video_url or "https://studio.youtube.com"
