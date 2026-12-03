"""Optional UI smoke test. Run from repo root after docker compose up.
Requires: pip install playwright && python -m playwright install chromium
"""
from playwright.sync_api import sync_playwright

with sync_playwright() as p:
    browser = p.chromium.launch(headless=True)
    page = browser.new_page(viewport={'width': 1440, 'height': 1080})
    errors = []
    page.on('pageerror', lambda error: errors.append(str(error)))
    page.goto('http://localhost:3000', wait_until='networkidle')
    page.get_by_role('button', name='Tiếng Việt', exact=True).click()
    assert page.get_by_role('heading', name='Keep what inspires you.').is_visible()
    page.get_by_role('button', name='Dark mode').click()
    assert page.locator('html').get_attribute('data-theme') == 'dark'
    page.get_by_role('tab', name='Multiple videos').click()
    page.locator('#video-url').fill('https://youtu.be/test1\nhttps://youtu.be/test2')
    assert page.get_by_role('button', name='Start download').is_enabled()
    page.get_by_role('tab', name='Channel & playlist').click()
    page.get_by_role('button', name='Filters', exact=True).click()
    assert page.get_by_text('Maximum scan count', exact=True).is_visible()
    page.locator('nav').get_by_role('button', name='Settings', exact=True).click()
    page.get_by_text('Downloads & storage', exact=True).wait_for()
    assert page.get_by_role('button', name='Save changes').is_visible()
    page.locator('nav').get_by_role('button', name='History', exact=True).click()
    assert page.get_by_placeholder('Search videos or links…').is_visible()
    page.locator('nav').get_by_role('button', name='Downloader').click()
    page.get_by_role('button', name='English', exact=True).click()
    page.get_by_role('button', name='Light mode').click()
    page.screenshot(path='artifacts/desktop.png', full_page=True)
    page.set_viewport_size({'width': 390, 'height': 844})
    page.screenshot(path='artifacts/mobile.png', full_page=True)
    assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
    page.get_by_role('button', name='Menu', exact=True).click()
    page.locator('nav').get_by_role('button', name='Cài đặt', exact=True).click()
    page.get_by_text('Tải xuống & lưu trữ', exact=True).wait_for()
    assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
    assert not errors, errors
    print('Desktop/mobile interactions: PASS; JavaScript errors: 0')
    browser.close()
