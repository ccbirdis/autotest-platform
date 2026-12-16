# 适用环境：哑资源

from playwright.sync_api import expect


def test_recorded_e4fee1(page, app_url):
    page.goto(app_url)
    print("__UIA_STEPS__ 8", flush=True)
    print("__UIA_STEP__ 1 click css:div.el-sub-menu__title", flush=True)
    page.locator("div.el-sub-menu__title").nth(0).click()
    print("__UIA_STEP__ 2 click text:站点管理", flush=True)
    page.get_by_text("站点管理", exact=True).first.click()
    print("__UIA_STEP__ 3 click role:新增", flush=True)
    page.get_by_role("button", name="新增").first.click()
    print("__UIA_STEP__ 4 fill placeholder:请输入站点名称 = z'd", flush=True)
    page.locator(".el-dialog:visible, [role=dialog]:visible").last.get_by_placeholder("请输入站点名称").fill("站点2")
    print("__UIA_STEP__ 5 click css:img.mapicon", flush=True)
    page.locator(".el-dialog:visible, [role=dialog]:visible").last.locator("img.mapicon").click()
    print("__UIA_STEP__ 6 click css:canvas.amap-layer @(654,233)", flush=True)
    page.locator(".el-dialog:visible, [role=dialog]:visible").last.locator("canvas.amap-layer").click(position={"x": 654, "y": 233})
    print("__UIA_STEP__ 7 click css:button.el-dialog__headerbtn", flush=True)
    page.locator(".el-dialog:visible, [role=dialog]:visible").last.locator("button.el-dialog__headerbtn").click()
    print("__UIA_STEP__ 8 click role:确 定", flush=True)
    page.locator(".el-dialog:visible, [role=dialog]:visible").last.get_by_role("button", name="确 定").first.click()
    # 把这次新建的数据留给后续用例：用例签名加 vars 参数，然后 vars.set("site_name", 值)
