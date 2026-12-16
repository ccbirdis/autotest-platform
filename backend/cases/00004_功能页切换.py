# 适用环境：哑资源

from playwright.sync_api import expect


def test_recorded_e69673(page, app_url):
    page.goto(app_url)
    page.locator("section.el-container.w100 > aside.el-aside.aside-content > ul.el-menu.el-menu--vertical > li.el-sub-menu:nth-of-type(2) > div.el-sub-menu__title").click()  # 低置信定位：页面结构变化可能失效
    page.locator("section.el-container.w100 > aside.el-aside.aside-content > ul.el-menu.el-menu--vertical > li.el-sub-menu:nth-of-type(3) > div.el-sub-menu__title").click()  # 低置信定位：页面结构变化可能失效
    page.locator("section.el-container.w100 > aside.el-aside.aside-content > ul.el-menu.el-menu--vertical > li.el-sub-menu:nth-of-type(4) > div.el-sub-menu__title").click()  # 低置信定位：页面结构变化可能失效
