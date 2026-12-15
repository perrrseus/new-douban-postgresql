import os
import socket
from threading import Thread
from time import monotonic, sleep

import pytest
import uvicorn

from app.main import create_app


@pytest.fixture
def running_site(catalog):
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        port = listener.getsockname()[1]
        server = uvicorn.Server(uvicorn.Config(create_app(), log_level="warning"))
        thread = Thread(target=server.run, kwargs={"sockets": [listener]}, daemon=True)
        thread.start()
        try:
            deadline = monotonic() + 10
            while not server.started and thread.is_alive() and monotonic() < deadline:
                sleep(0.05)
            assert server.started
            yield f"http://127.0.0.1:{port}/"
        finally:
            server.should_exit = True
            thread.join(timeout=10)


@pytest.mark.browser
def test_core_browser_workflows(running_site):
    from playwright.sync_api import expect, sync_playwright

    def click(page, name):
        page.get_by_role("button", name=name, exact=True).click()

    def register(page, username, nickname):
        page.goto(running_site + "#register")
        page.get_by_label("用户名").fill(username)
        page.get_by_label("昵称").fill(nickname)
        page.get_by_label("密码").fill("fixture-browser-pass")
        click(page, "创建账号")
        expect(page.get_by_role("link", name=nickname + " · 个人记录")).to_be_visible()

    executable = os.environ.get("DOUBAN_BROWSER_EXECUTABLE")
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(executable_path=executable)
        alice = browser.new_page()
        bob = browser.new_page()
        errors = []
        for page in (alice, bob):
            page.on("pageerror", lambda error: errors.append(str(error)))
        try:
            register(alice, "alice", "甲")
            alice.get_by_label("电影名称").fill("Alpha")
            alice.get_by_label("标签").select_option(label="剧情")
            click(alice, "搜索")
            alice.get_by_role("link", name="试验电影 Alpha").click()
            alice.get_by_label("星级").select_option("4")
            click(alice, "提交评分")
            expect(alice.get_by_text("平均分 4 · 1 人评分")).to_be_visible()
            alice.get_by_label("星级").select_option("5")
            click(alice, "修改评分")
            expect(alice.get_by_text("平均分 5 · 1 人评分")).to_be_visible()
            alice.get_by_label("观看状态").select_option("watched")
            click(alice, "保存状态")
            expect(alice.get_by_text("状态已保存")).to_be_visible()
            alice.get_by_label("短评内容").fill("浏览器验证短评")
            click(alice, "发表短评")
            expect(alice.get_by_text("短评已保存")).to_be_visible()
            alice.get_by_role("link", name="甲 · 个人记录").click()
            expect(alice.get_by_role("heading", name="个人记录")).to_be_visible()
            expect(alice.get_by_text("· 看过")).to_be_visible()

            alice.get_by_role("navigation").get_by_role("link", name="豆列").click()
            alice.get_by_label("豆列名称").fill("周末电影")
            click(alice, "创建豆列")
            alice.get_by_label("选择电影").select_option(label="试验电影 Alpha")
            alice.get_by_label("推荐语").fill("周末观看")
            click(alice, "收录电影")
            expect(alice.get_by_text("周末观看")).to_be_visible()
            alice.get_by_role("link", name="甲 · 个人记录").click()
            expect(alice.get_by_role("heading", name="个人记录")).to_be_visible()
            expected_records = {
                "观看状态": "· 看过", "评分": "· 5 星",
                "短评": "浏览器验证短评", "豆列": "周末电影",
            }
            for title, content in expected_records.items():
                section = alice.locator("section").filter(
                    has=alice.get_by_role("heading", name=title, exact=True)
                )
                expect(section.get_by_text(content, exact=title in {"短评", "豆列"})).to_be_visible()
                if title != "豆列":
                    expect(section.get_by_role("link", name="试验电影 Alpha")).to_be_visible()
            alice.get_by_role("link", name="周末电影", exact=True).click()
            expect(alice.get_by_text("周末观看")).to_be_visible()

            register(bob, "bob", "乙")
            bob.get_by_role("link", name="试验电影 Alpha").click()
            click(bob, "点赞")
            expect(bob.get_by_text("有用 1")).to_be_visible()
            click(bob, "取消点赞")
            expect(bob.get_by_text("有用 0")).to_be_visible()
            bob.get_by_role("navigation").get_by_role("link", name="社区").click()
            click(bob, "关注")
            expect(bob.get_by_role("heading", name="我的关注动态")).to_be_visible()
            expect(bob.get_by_text("浏览器验证短评")).to_be_visible()
            bob.get_by_role("navigation").get_by_role("link", name="豆列").click()
            bob.get_by_role("link", name="周末电影").click()
            expect(bob.get_by_text("周末观看")).to_be_visible()
            expect(bob.get_by_role("button", name="移除", exact=True)).to_have_count(0)

            click(alice, "移除")
            expect(alice.get_by_text("豆列还没有收录电影")).to_be_visible()
            click(alice, "删除豆列")
            expect(alice.get_by_text("暂无豆列")).to_be_visible()
            click(bob, "退出")
            expect(bob.get_by_role("link", name="登录", exact=True)).to_be_visible()
            bob.get_by_role("link", name="登录", exact=True).click()
            bob.get_by_label("用户名").fill("bob")
            bob.get_by_label("密码").fill("fixture-browser-pass")
            click(bob, "登录")
            expect(bob.get_by_role("link", name="乙 · 个人记录")).to_be_visible()
            assert not errors
        finally:
            browser.close()
