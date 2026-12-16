export const SAMPLE_CODE = `from playwright.sync_api import expect


def test_todo_add(page, app_url):
    page.goto(app_url)
    page.get_by_placeholder("What needs to be done?").fill("买牛奶")
    page.keyboard.press("Enter")
    expect(page.locator(".todo-list li")).to_have_count(1)`
