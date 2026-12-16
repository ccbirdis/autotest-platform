# 适用环境：哑资源

from playwright.sync_api import expect


def test_recorded_36ca9f(page, app_url):
    page.goto(app_url)
    print("__UIA_STEPS__ 6", flush=True)
    print("__UIA_STEP__ 1 click role:省级：", flush=True)
    page.get_by_role("textbox", name="省级：").first.click()
    print("__UIA_STEP__ 2 click text:广东省", flush=True)
    page.get_by_text("广东省", exact=True).first.click()
    print("__UIA_STEP__ 3 click role:市级：", flush=True)
    page.get_by_role("textbox", name="市级：").first.click()
    print("__UIA_STEP__ 4 click text:广州市", flush=True)
    page.get_by_text("广州市", exact=True).first.click()
    print("__UIA_STEP__ 5 click role:区县：", flush=True)
    page.get_by_role("textbox", name="区县：").first.click()
    print("__UIA_STEP__ 6 click text:黄埔区", flush=True)
    page.get_by_text("黄埔区", exact=True).first.click()
