from browser import BrowserSession
from bs4 import BeautifulSoup
import time

print("[*] Navigating to channel switcher...")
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

        dialog = s.page.locator("ytd-channel-creation-dialog-renderer, tp-yt-paper-dialog").first
        if dialog.is_visible():
            print("[OK] Dialog visible")
            verify_btn = dialog.locator("button:has-text('Verify'), a:has-text('Verify')").first
            if verify_btn.is_visible(timeout=5000):
                print("[*] Clicking Verify button and waiting for navigation...")
                # Use expect_navigation to properly handle the redirect
                with s.page.expect_navigation(wait_until='networkidle', timeout=30000):
                    verify_btn.click()
                print(f"[*] Navigated to: {s.page.url}")
                time.sleep(3)
                s.page.screenshot(path='screenshots/advanced_features_options.png')
                print("[*] Screenshot saved: advanced_features_options.png")
                soup = BeautifulSoup(s.page.content(), 'html.parser')
                print("\n--- Texts on page after Verify click ---")
                for t in soup.stripped_strings:
                    t = t.strip()
                    if len(t) > 2:
                        print(f"  > {t}")
                print("----------------------------------------")
            else:
                print("[!] Verify button not visible in dialog.")
                # Try any button in dialog
                all_btns = dialog.locator("button").all()
                for b in all_btns:
                    try:
                        print(f"  Button text: {b.inner_text()}")
                    except:
                        pass
        else:
            print("[!] Dialog not visible.")
            s.page.screenshot(path='screenshots/advanced_features_options.png')
