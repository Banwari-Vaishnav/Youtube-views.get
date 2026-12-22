from browser import BrowserSession
import time
from bs4 import BeautifulSoup

print("[*] Starting inspection of Verify flow...")
with BrowserSession('profile_1', headless=True) as s:
    s.page.goto('https://www.youtube.com/channel_switcher', wait_until='networkidle', timeout=45000)
    time.sleep(3)
    create_btn = s.page.locator("a:has-text('Create a channel'), button:has-text('Create a channel')").first
    if create_btn.is_visible():
        create_btn.click()
        time.sleep(3)
        verify_btn = s.page.locator("button:has-text('Verify'), a:has-text('Verify')").first
        if verify_btn.is_visible():
            print("Verify button found!")
            print("HTML:", verify_btn.evaluate("el => el.outerHTML"))
            print("[*] Clicking Verify...")
            verify_btn.click()
            time.sleep(5)
            
            print(f"[*] Total context pages: {len(s.context.pages)}")
            for idx, p in enumerate(s.context.pages):
                print(f"   Page {idx}: {p.url}")
                p.screenshot(path=f"screenshots/verify_step_{idx}.png")
                
            active_p = s.context.pages[-1]
            soup = BeautifulSoup(active_p.content(), 'html.parser')
            print("\n--- Texts on active page after clicking Verify ---")
            for t in soup.stripped_strings:
                if len(t.strip()) > 2:
                    print("  >", t.strip())
            print("--------------------------------------------------")
        else:
            print("[!] Verify button not visible.")
    else:
        print("[!] Create button not visible.")
