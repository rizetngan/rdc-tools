from pathlib import Path
from playwright.sync_api import sync_playwright

ROOT=Path(__file__).resolve().parent
OUT=ROOT/"preview-output";OUT.mkdir(exist_ok=True)
with sync_playwright() as p:
    browser=p.chromium.launch(headless=True)
    for w,h,theme in [(1280,900,"light"),(1050,800,"dark"),(820,900,"light"),(390,844,"light")]:
        page=browser.new_page(viewport={"width":w,"height":h},device_scale_factor=1)
        errors=[];page.on("pageerror",lambda e:errors.append(str(e)))
        page.goto((ROOT/"RDC-Device-Center-Prototype.html").as_uri())
        if theme=="dark":page.locator("#theme").click()
        for view in ["home","devices","accounts","relations"]:
            page.locator("#nav [data-page="+view+"]").click()
            assert page.locator("#"+view).is_visible(),view
            assert page.evaluate("document.documentElement.scrollWidth<=innerWidth"),(w,view)
            if w==1280 or w==1050:
                page.screenshot(path=OUT/f"RDC-Design-{view}-{theme}-{w}.png",full_page=True)
        # Changing viewed GPT must not change local connection.
        page.locator("#gptSelect").select_option("g2")
        assert "工作 GPT" in page.locator("#relationDetail").inner_text()
        assert page.locator("#relationDetail .mapRow:not(.mapHead)").count()==2
        page.locator("#nav [data-page=home]").click()
        assert "work-a@example.test" in page.locator("#localHero").inner_text()
        assert "工作 GPT" in page.locator("#gptHero").inner_text()
        page.locator("#nav [data-page=devices]").click()
        page.locator("#deviceScope").select_option("remote")
        assert page.locator("#deviceList .devicecard").count()==4
        page.locator("#deviceSearch").fill("MacBook")
        assert page.locator("#deviceList .devicecard").count()==1
        assert "MacBook Pro" in page.locator("#deviceDetail").inner_text()
        assert page.locator("#deviceDetail [data-route='mac:b']").is_enabled()
        assert page.locator("#deviceDetail [data-route='mac:d']").is_disabled()
        page.locator("#deviceDetail [data-route='mac:b']").click()
        assert page.locator("#shade").is_visible()
        assert "DEV-02B" in page.locator("#promptText").input_value()
        page.keyboard.press("Escape")
        assert not page.locator("#shade").is_visible()
        page.locator("#nav [data-page=accounts]").click()
        page.locator("#accountScope").select_option("low")
        assert page.locator("#accountGrid .accountcard").count()==1
        page.locator("#nav [data-page=home]").click()
        page.locator("#localHero [data-action=local-switch]").click()
        page.locator("[data-demo-switch=b]").click()
        assert "work-b@example.test" in page.locator("#localHero").inner_text()
        assert page.locator("#gptSelect").input_value()=="g2"
        assert not errors,errors
        print(f"PASS {w} {theme}: four panels, horizontal overflow, independent GPT/local switch, target path, remote filter, quota filter and dialog.")
        page.close()
    browser.close()
