from browser import BrowserSession
from bs4 import BeautifulSoup
import time

with BrowserSession('profile_1', headless=True) as s:
    s.page.goto('https://www.youtube.com/channel_switcher', wait_until='networkidle', timeout=45000)
    time.sleep(3)
    btn = s.page.locator("a:has-text('Create a channel'), button:has-text('Create a channel'), ytd-button-renderer:has-text('Create a channel')").first
    print('Tag:', btn.evaluate('el => el.tagName'))
    print('HTML:', btn.evaluate('el => el.outerHTML.slice(0, 300)'))
    
    print('[*] Clicking Create a channel button...')
    btn.click()
    print('[*] Clicked! Waiting 5s...')
    time.sleep(5)
    
    # Check current pages
    print(f'[*] Context pages count: {len(s.context.pages)}')
    for idx, p in enumerate(s.context.pages):
        print(f'   Page {idx}: {p.url}')
        
    p = s.context.pages[-1]
    soup = BeautifulSoup(p.content(), 'html.parser')
    for t in soup.stripped_strings:
        if any(w in t.lower() for w in ['verify', 'verification', 'studio', 'limit', 'spam', 'create', 'channel', 'error']):
            print('Text on page:', t)
            
    p.screenshot(path='screenshots/after_click_test.png')
    print('[*] Screenshot saved to screenshots/after_click_test.png')
