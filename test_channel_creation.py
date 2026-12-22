import time
import os
from pathlib import Path
from bs4 import BeautifulSoup
from browser import BrowserSession

os.makedirs('screenshots', exist_ok=True)
print('[*] Starting channel creation test on profile_1...')

with BrowserSession('profile_1', headless=True) as s:
    s.page.goto('https://www.youtube.com/channel_switcher', wait_until='networkidle', timeout=45000)
    time.sleep(4)
    print(f'[*] Loaded switcher page: {s.page.url}')
    s.page.screenshot(path='screenshots/switcher_before_create.png')
    
    create_btn = s.page.locator("a:has-text('Create a channel'), button:has-text('Create a channel'), ytd-button-renderer:has-text('Create a channel')").first
    if not create_btn.is_visible(timeout=10000):
        print('[!] "Create a channel" button not visible.')
    else:
        print('[*] Clicking "Create a channel" button...')
        create_btn.click()
        time.sleep(5)
        
        # Check if new tab/page opened
        active_page = s.page
        if len(s.context.pages) > 1:
            active_page = s.context.pages[-1]
            print(f'[*] Switched to new popup/page: {active_page.url}')
        else:
            print(f'[*] Current page URL: {active_page.url}')
            
        active_page.screenshot(path='screenshots/current_channel_creation_test.png')
        print('[*] Screenshot saved to screenshots/current_channel_creation_test.png')
        
        soup = BeautifulSoup(active_page.content(), 'html.parser')
        
        # Check for creation dialog
        dialog = active_page.locator('ytd-channel-creation-dialog-renderer, tp-yt-paper-dialog').first
        dialog_visible = dialog.is_visible() if dialog else False
        print(f'[*] Dialog visible: {dialog_visible}')
        
        inputs = active_page.locator('input').all()
        print(f'[*] Input elements found on page: {len(inputs)}')
        
        # Scrape all text on page to see exactly what YouTube says
        all_texts = [t.strip() for t in soup.stripped_strings if len(t.strip()) > 1]
        print('\n--- Visible Text on Page ---')
        for t in all_texts:
            if any(k in t.lower() for k in ['create', 'channel', 'verify', 'verification', 'phone', 'studio', 'limit', 'spam', 'error', 'account', 'handle']):
                print(f'  > {t}')
        print('----------------------------\n')
        
        # Check if verification prompt appears
        has_verification = any('verification' in t.lower() or 'verify' in t.lower() for t in all_texts)
        if has_verification:
            print('[RESULT] YouTube requires verification!')
        elif dialog_visible:
            print('[RESULT] Creation dialog is OPEN and available!')
        else:
            print(f'[RESULT] Page URL is {active_page.url}')
