from browser import BrowserSession
from bs4 import BeautifulSoup
import time

print("[*] Navigating to channel switcher and clicking Verify...")
with BrowserSession('profile_1', headless=True) as s:
    s.page.goto('https://www.youtube.com/channel_switcher', wait_until='networkidle', timeout=45000)
    time.sleep(4)

    # Click "Create a channel" to trigger the dialog
    create_btn = s.page.locator("a:has-text('Create a channel'), button:has-text('Create a channel'), ytd-button-renderer:has-text('Create a channel')").first
    if not create_btn.is_visible(timeout=8000):
        print("[!] 'Create a channel' button not visible.")
    else:
        create_btn.click()
        time.sleep(4)
        s.page.screenshot(path='screenshots/before_verify_click.png')
        print("[*] Screenshot: before_verify_click.png")

        # Find and click the Verify button in the dialog
        dialog = s.page.locator("ytd-channel-creation-dialog-renderer, tp-yt-paper-dialog").first
        if dialog.is_visible():
            print("[OK] Dialog visible")
            verify_btn = dialog.locator("button:has-text('Verify'), a:has-text('Verify')").first
            if verify_btn.is_visible(timeout=5000):
                print("[*] Clicking Verify button...")
                verify_btn.click()
                time.sleep(6)
            else:
                # Try page-level
                print("[!] Verify button not in dialog, trying page-level...")
                v2 = s.page.locator("button:has-text('Verify'), a:has-text('Verify')").first
                if v2.is_visible(timeout=5000):
                    print("[*] Found page-level Verify, clicking...")
                    v2.click()
                    time.sleep(6)
                else:
                    print("[!] No Verify button found anywhere.")
        else:
            print("[!] Dialog not visible after clicking Create a channel.")

        # Check for new pages/tabs
        print(f"[*] Context pages count: {len(s.context.pages)}")
        for idx, p in enumerate(s.context.pages):
            print(f"   Page {idx}: {p.url}")
            p.screenshot(path=f'screenshots/advanced_features_options_{idx}.png')
            print(f"   Screenshot: advanced_features_options_{idx}.png")
            soup = BeautifulSoup(p.content(), 'html.parser')
            texts = [t.strip() for t in soup.stripped_strings if len(t.strip()) > 2]
            print(f"   --- Texts ---")
            for t in texts:
                print(f"   > {t}")
            print(f"   -------------")

    # Also try navigating directly to YouTube Studio feature eligibility
    print("\n[*] Also checking YouTube Studio channel features page...")
    s.page.goto('https://studio.youtube.com/channel//settings', wait_until='networkidle', timeout=30000)
    time.sleep(4)
    s.page.screenshot(path='screenshots/studio_settings.png')
    print(f"[*] Studio URL: {s.page.url}")
    soup = BeautifulSoup(s.page.content(), 'html.parser')
    for t in soup.stripped_strings:
        t = t.strip()
        if any(k in t.lower() for k in ['verify', 'feature', 'advanced', 'phone', 'eligib', 'video', 'id']):
            print(f"  Studio > {t}")
