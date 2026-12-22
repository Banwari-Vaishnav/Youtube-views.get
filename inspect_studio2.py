from browser import BrowserSession
from bs4 import BeautifulSoup
import time

print("[*] Going directly to YouTube Studio...")
with BrowserSession('profile_1', headless=True) as s:
    s.page.goto('https://studio.youtube.com', wait_until='domcontentloaded', timeout=45000)
    time.sleep(6)
    
    # Studio may open new pages/tabs - find the active one
    all_pages = s.context.pages
    print(f"[*] Context pages: {len(all_pages)}")
    for idx, p in enumerate(all_pages):
        print(f"   Page {idx}: {p.url}")
    
    # Use the last page (most likely the active studio tab)
    active = all_pages[-1]
    active.bring_to_front()
    time.sleep(2)
    
    print(f"[*] Active page URL: {active.url}")
    try:
        active.screenshot(path='screenshots/studio_home.png')
        print("[*] Screenshot saved: studio_home.png")
    except Exception as e:
        print(f"[!] Screenshot error: {e}")
    
    soup = BeautifulSoup(active.content(), 'html.parser')
    all_texts = [t.strip() for t in soup.stripped_strings if len(t.strip()) > 2]
    print("\n--- Studio Home Texts (filtered) ---")
    for t in all_texts:
        if any(k in t.lower() for k in ['verify', 'feature', 'eligib', 'phone', 'advanced', 'channel', 'create', 'studio', 'settings']):
            print(f"  > {t}")
    print("------------------------------------")

    # Navigate to settings on the active page
    print("\n[*] Navigating to Studio Settings...")
    active.goto('https://studio.youtube.com/channel//settings', wait_until='domcontentloaded', timeout=30000)
    time.sleep(5)
    
    # Refresh pages list
    all_pages = s.context.pages
    active = all_pages[-1]
    print(f"[*] Settings URL: {active.url}")
    
    try:
        active.screenshot(path='screenshots/advanced_features_options.png')
        print("[*] Screenshot saved: advanced_features_options.png")
    except Exception as e:
        print(f"[!] Screenshot error: {e}")
    
    soup2 = BeautifulSoup(active.content(), 'html.parser')
    all_texts2 = [t.strip() for t in soup2.stripped_strings if len(t.strip()) > 2]
    print("\n--- Studio Settings Texts ---")
    for t in all_texts2:
        print(f"  > {t}")
    print("-----------------------------")
