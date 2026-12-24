"""선택 사항. 기존 Playwright와 Chromium으로 로컬 파일만 확인한다."""
from pathlib import Path
from playwright.sync_api import sync_playwright

root=Path(__file__).resolve().parents[1]
with sync_playwright() as pw:
    browser=pw.chromium.launch()
    for width in (390,1280):
        page=browser.new_page(viewport={'width':width,'height':880}, reduced_motion='reduce')
        errors=[]
        page.on("pageerror",lambda err:errors.append(str(err)))
        page.route('https://**/*',lambda route:route.abort())
        page.goto((root/'index.html').as_uri())
        for i, count in enumerate([1,2,2,2,2,4,5]):
            page.locator('nav button').nth(i).click()
            assert page.locator('#count').inner_text()==f'로컬 {count}행'
            assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
            if i==4:
                assert 'BLOCKED CONFLICT'==page.locator('#code').inner_text()
        page.locator('#five').click()
        assert '54,750' in page.locator('#stats').inner_text()
        page.locator('#ten').click()
        assert '109,500' in page.locator('#stats').inner_text()
        page.locator('#play').click()
        assert page.locator('#stepno').inner_text()=='1 / 7'
        page.locator('#play').click()
        page.locator('#next').click()
        page.locator('#prev').click()
        assert page.locator('#prev').is_disabled()
        assert not errors, errors
        print(width,'px / 7 stages / counts, overflow, conflict, scale, playback controls / OK')
        page.close()
    browser.close()
