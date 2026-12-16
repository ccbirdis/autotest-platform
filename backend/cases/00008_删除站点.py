# 适用环境：哑资源

from playwright.sync_api import expect


def test_recorded_469b80(page, app_url):
    page.goto(app_url)
    print("__UIA_STEPS__ 4", flush=True)
    print("__UIA_STEP__ 1 click css:div.el-sub-menu__title", flush=True)
    page.locator("div.el-sub-menu__title").nth(0).click()
    print("__UIA_STEP__ 2 click text:站点管理", flush=True)
    page.get_by_text("站点管理", exact=True).first.click()
    print("__UIA_STEP__ 3 click text:删除", flush=True)
    page.locator(".el-table__body tr").filter(has_text="1 测试专用 站点2 广东省 广州市 黄埔区 GIS详情 编").first.get_by_text("删除", exact=True).first.click()
    print("__UIA_STEP__ 4 click role:确定", flush=True)
    page.locator(".el-dialog:visible, [role=dialog]:visible").last.get_by_role("button", name="确定").first.click()
