"""Regression: exercise the actual browser Start Download request through Next -> API.
Run from repo root against docker compose. Creates one small archived-video test job.
"""
from playwright.sync_api import sync_playwright

with sync_playwright() as p:
    browser = p.chromium.launch(headless=True)
    page = browser.new_page(viewport={'width': 1280, 'height': 900})
    page.goto('http://localhost:3000', wait_until='networkidle')
    page.get_by_role('button', name='Tiếng Việt', exact=True).click()
    page.locator('#video-url').fill('https://www.youtube.com/watch?v=jNQXAC9IVRw')
    with page.expect_response(lambda r: r.url.endswith('/api/jobs') and r.request.method == 'POST') as event:
        page.get_by_role('button', name='Start download', exact=True).click()
    response = event.value
    assert response.status == 201, response.text()
    assert response.request.all_headers().get('origin') == 'http://localhost:3000'
    job = response.json()
    assert job['total'] == 1 and len(job['tasks']) == 1
    assert not page.get_by_text('Cross-origin request rejected', exact=True).is_visible()
    print('Browser Start Download: HTTP 201; job', job['id'])
    browser.close()
