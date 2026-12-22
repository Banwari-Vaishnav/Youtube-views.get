import time
import random
from pathlib import Path
from typing import List, Dict, Any, Tuple
from bs4 import BeautifulSoup
from playwright.sync_api import Page, TimeoutError as PlaywrightTimeout

import db
from config import SCREENSHOTS_DIR
from browser import BrowserSession

FIRST_NAMES = [
    "Alex", "Lucas", "Liam", "Emma", "Sophia", "Marcus", "Chloe", "Nathan",
    "Ethan", "Isabella", "Oliver", "Maya", "Daniel", "Harper", "Ryan", "Ava",
    "Leo", "Mia", "Caleb", "Zoe", "Julian", "Grace", "Jack", "Lily", "Aaron",
    "Hannah", "Owen", "Ella", "Noah", "Aria", "Henry", "Nora", "Mason", "Ruby",
    "Samuel", "Layla", "Wyatt", "Stella", "Benjamin", "Claire", "Isaac", "Elena",
    "Carter", "Audrey", "Gabriel", "Scarlett", "Luke", "Penelope", "Connor", "Alice",
    "Dylan", "Victoria", "James", "Madeline", "Eli", "Ruby", "Logan", "Naomi", "Jordan"
]

LAST_NAMES = [
    "Morgan", "Vance", "Mitchell", "Brooks", "Hayes", "Bennett", "Evans", "Foster",
    "Ward", "Davis", "Jenkins", "Ross", "Reed", "Cooper", "Reynolds", "Coleman",
    "Peterson", "Griffin", "Richardson", "Miller", "Taylor", "Anderson", "Thomas",
    "Jackson", "White", "Harris", "Martin", "Thompson", "Garcia", "Martinez",
    "Robinson", "Clark", "Rodriguez", "Lewis", "Lee", "Walker", "Hall", "Allen",
    "Young", "Hernandez", "King", "Wright", "Lopez", "Hill", "Scott", "Green",
    "Adams", "Baker", "Gonzalez", "Nelson", "Carter", "Phillips", "Campbell", "Parker"
]

def generate_realistic_name(existing_names: set) -> str:
    for _ in range(500):
        first = random.choice(FIRST_NAMES)
        last = random.choice(LAST_NAMES)
        full_name = f"{first} {last}"
        if full_name not in existing_names:
            existing_names.add(full_name)
            return full_name
    return f"{random.choice(FIRST_NAMES)} {random.choice(LAST_NAMES)} {random.randint(10, 99)}"

def sync_channels_from_youtube(profile_id: str) -> List[Dict[str, str]]:
    """
    Scrapes existing channels from YouTube for this profile and updates the database.
    """
    print(f"\n[*] Syncing channels from YouTube for {profile_id}...")
    found_channels = []
    
    with BrowserSession(profile_id=profile_id, headless=True) as session:
        session.page.goto("https://www.youtube.com/channel_switcher", wait_until="networkidle", timeout=45000)
        time.sleep(3)
        
        soup = BeautifulSoup(session.page.content(), "html.parser")
        
        # In YouTube's channel switcher, channels are listed with their handle
        # Parse channel cards/items
        card_items = session.page.locator("ytd-account-item-renderer, a.ytd-channel-switcher-page-renderer, #channel-title").all()
        
        # Fallback to text parsing
        raw_strings = [s.strip() for s in soup.stripped_strings]
        for idx, text in enumerate(raw_strings):
            if text.startswith("@") and idx > 0:
                channel_name = raw_strings[idx - 1]
                handle = text
                if channel_name not in ["Create a channel", "All channels", "YouTube", "Account"]:
                    found_channels.append({"name": channel_name, "handle": handle})

    # Deduplicate while preserving order
    unique_channels = []
    seen = set()
    for ch in found_channels:
        if ch["name"] not in seen:
            seen.add(ch["name"])
            unique_channels.append(ch)

    print(f"[OK] Found {len(unique_channels)} real channel(s) on YouTube for {profile_id}:")
    for uc in unique_channels:
        print(f"     - {uc['name']} ({uc['handle']})")

    # Update database channels
    db_channels = db.get_all_channels(profile_id=profile_id)
    for idx, uc in enumerate(unique_channels):
        if idx < len(db_channels):
            target = db_channels[idx]
            db.update_channel(target["id"], name=uc["name"], handle=uc["handle"], status="active", niche="Personal")

    return unique_channels

def create_single_brand_channel(page: Page, channel_name: str) -> bool:
    """
    Creates a new YouTube Brand Channel using the in-page dialog.
    """
    print(f"\n[*] Navigating to channel switcher to create: '{channel_name}'...")
    page.goto("https://www.youtube.com/channel_switcher", wait_until="networkidle", timeout=45000)
    time.sleep(3)

    create_btn = page.locator("a:has-text('Create a channel'), button:has-text('Create a channel'), ytd-button-renderer:has-text('Create a channel')").first
    if not create_btn.is_visible(timeout=10000):
        print("[!] 'Create a channel' button not visible on page.")
        return False

    create_btn.click()
    time.sleep(3)

    dialog = page.locator("ytd-channel-creation-dialog-renderer, tp-yt-paper-dialog").first
    dialog.wait_for(state="visible", timeout=10000)

    # Inputs: [0] = Name, [1] = Handle
    inputs = dialog.locator("input").all()
    if not inputs:
        print("[!] No input fields found in creation dialog.")
        return False

    # Type Name
    inputs[0].click()
    page.keyboard.press("Control+A")
    page.keyboard.press("Backspace")
    page.keyboard.type(channel_name, delay=35)
    time.sleep(1)

    # Press Tab to trigger handle generation and button enablement
    page.keyboard.press("Tab")
    time.sleep(2)

    # Click the enabled Create Channel button
    submit_btn = dialog.locator("button[aria-label='Create channel'], button:has-text('Create channel')").first
    submit_btn.wait_for(state="visible", timeout=5000)

    # Wait for button to enable (aria-disabled == 'false')
    for _ in range(10):
        if submit_btn.get_attribute("aria-disabled") == "false":
            break
        time.sleep(0.5)

    print(f"[*] Submitting creation for '{channel_name}'...")
    submit_btn.click()
    
    # Wait for backend provisioning
    print("[*] Waiting for YouTube backend to provision the new channel (10-15s)...")
    time.sleep(12)
    return True

def create_channels_for_profile(profile_id: str, count: int = 20, headful: bool = False):
    """
    Syncs existing channels, then creates new ones up to the target count.
    """
    profile = db.get_profile(profile_id)
    if not profile:
        print(f"[!] Profile '{profile_id}' not found.")
        return

    # First, sync whatever channels already exist
    existing = sync_channels_from_youtube(profile_id)
    existing_count = len(existing)
    
    if existing_count >= count:
        print(f"[OK] Profile {profile_id} already has {existing_count} channels (target is {count}). Done!")
        return

    needed = count - existing_count
    print(f"\n=======================================================")
    print(f"Creating {needed} more channels for {profile_id} (Currently: {existing_count}/{count})")
    print(f"Gmail Account: {profile['email']}")
    print(f"=======================================================\n")

    existing_names = set(c["name"] for c in existing)

    with BrowserSession(profile_id=profile_id, headless=not headful) as session:
        for idx in range(needed):
            new_name = generate_realistic_name(existing_names)
            current_num = existing_count + idx + 1
            print(f"\n[{current_num}/{count}] Creating: '{new_name}'...")
            
            success = create_single_brand_channel(session.page, new_name)
            if success:
                print(f"[SUCCESS] Channel '{new_name}' created successfully on YouTube!")
                
                # Cooldown between channel creations to keep Google happy
                cooldown = random.uniform(20.0, 35.0)
                print(f"[*] Resting for {int(cooldown)} seconds before creating the next channel...")
                time.sleep(cooldown)
            else:
                print(f"[!] Failed to create channel '{new_name}'. Stopping creation loop to protect account.")
                break

    # Final sync to capture newly created channels in DB
    sync_channels_from_youtube(profile_id)
    print(f"\n[DONE] Channel creation completed for {profile_id}!")

if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description="YouTube Automated Channel Creator")
    parser.add_argument("profile_id", type=str, help="Target profile (e.g. profile_1)")
    parser.add_argument("--count", type=int, default=20, help="Target total channel count (default 20)")
    parser.add_argument("--headful", action="store_true", help="Show browser window")
    parser.add_argument("--sync-only", action="store_true", help="Only sync existing channels without creating new ones")
    args = parser.parse_args()

    if args.sync_only:
        sync_channels_from_youtube(args.profile_id)
    else:
        create_channels_for_profile(args.profile_id, count=args.count, headful=args.headful)
