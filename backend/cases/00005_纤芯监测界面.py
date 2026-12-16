# 适用环境：哑资源

from playwright.sync_api import expect


def test_recorded_729d81(page, app_url):
    page.goto(app_url)
    print("__UIA_STEPS__ 7", flush=True)
    print("__UIA_STEP__ 1 click css:div.el-sub-menu__title", flush=True)
    page.locator("div.el-sub-menu__title").nth(4).click()
    print("__UIA_STEP__ 2 click text:纤芯监测", flush=True)
    page.get_by_text("纤芯监测", exact=True).first.click()
    print("__UIA_STEP__ 3 click text:广东省", flush=True)
    page.get_by_text("广东省", exact=True).nth(1).click()
    print("__UIA_STEP__ 4 click text:广州市", flush=True)
    page.get_by_text("广州市", exact=True).nth(1).click()
    print("__UIA_STEP__ 5 click text:黄埔区", flush=True)
    page.get_by_text("黄埔区", exact=True).first.click()
    print("__UIA_STEP__ 6 click text:fengze–wanyu", flush=True)
    page.get_by_text("fengze–wanyu", exact=True).first.click()
    print("__UIA_STEP__ 7 click text:01", flush=True)
    page.get_by_text("01", exact=True).first.click()
