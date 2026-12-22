from browser import BrowserSession
from bs4 import BeautifulSoup
import time

print("[*] Going directly to YouTube Studio feature eligibility...")
with BrowserSession('profile_1', headless=True) as s:
    # Navigate directly to YouTube Studio Advanced Features page
    s.page.goto('https://studio.youtube.com', wait_until='networkidle', timeout=45000)
    time.sleep(4)
    print(f"[*] Studio URL: {s.page.url}")
    s.page.screenshot(path='screenshots/studio_home.png')

    # Try direct URL to features
    s.page.goto('https://studio.youtube.com/channel//settings', wait_until='networkidle', timeout=30000)
    time.sleep(4)
    print(f"[*] Settings URL: {s.page.url}")
    s.page.screenshot(path='screenshots/studio_settings.png')

    # Look for Channel > Feature eligibility link in settings
    soup = BeautifulSoup(s.page.content(), 'html.parser')
    all_texts = [t.strip() for t in soup.stripped_strings if len(t.strip()) > 2]
    print("\n--- Studio Settings Texts ---")
    for t in all_texts:
        print(f"  > {t}")
    print("----------------------------")

    # Also try feature eligibility page
    s.page.goto('https://studio.youtube.com/channel//monetization', wait_until='networkidle', timeout=30000)
    time.sleep(4)
    print(f"[*] Monetization URL: {s.page.url}")
    s.page.screenshot(path='screenshots/studio_monetization.png')
    soup2 = BeautifulSoup(s.page.content(), 'html.parser')
    for t in soup2.stripped_strings:
        t = t.strip()
        if any(k in t.lower() for k in ['verify', 'eligib', 'feature', 'phone', 'advanced', 'channel']):
            print(f"  Monetization > {t}")
