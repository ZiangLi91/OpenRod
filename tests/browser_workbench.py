"""Manual browser smoke test: PYTHONPATH=src python tests/browser_workbench.py.

Requires Playwright and Chromium installed separately. Can override CHROMIUM_PATH.
"""

from io import BytesIO
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from urllib.parse import urlparse
from zipfile import ZipFile

from playwright.sync_api import expect, sync_playwright


def main():
    root = Path(__file__).resolve().parents[1]
    with subprocess.Popen(
        [sys.executable, "examples/design/workbench.py", "--port", "0"],
        cwd=root, stdout=subprocess.PIPE, text=True,
    ) as server:
        try:
            address = server.stdout.readline().split("：", 1)[1].strip()
            with sync_playwright() as p:
                exe = os.environ.get("CHROMIUM_PATH") or shutil.which("chromium")
                browser = p.chromium.launch(executable_path=exe, args=["--no-sandbox"] if os.geteuid() == 0 else [])
                page = browser.new_page(viewport={"width": 1440, "height": 1000})
                errors = []
                page.on("pageerror", lambda error: errors.append(str(error)))
                page.goto(address)
                status = page.locator("#status")
                expect(status).to_contain_text("模板已计算")
                expect(page.get_by_role("navigation",name="工作台分页").get_by_role("link",name="竿体设计",exact=False)).to_have_attribute("aria-current","page")
                expect(page.locator("#casting")).to_be_hidden()
                expect(page.locator("#search")).to_be_hidden()
                nav = page.get_by_role("navigation",name="工作台分页")
                def go(label, page_id):
                    nav.get_by_role("link",name=label,exact=False).click()
                    expect(page.locator("#"+page_id)).to_be_visible()
                    assert page.url.endswith("#"+page_id)
                    assert page.locator(".page:visible").count() == 1
                initial = page.locator("#metrics strong").first.inner_text()
                expect(page.locator("#design-details details[open]")).to_have_count(0)
                if os.environ.get("OPENROD_SCREENSHOTS"):
                    page.screenshot(path=os.environ["OPENROD_SCREENSHOTS"]+"/desktop.png")

                page.locator("#mandrel-root").fill("10.5")
                expect(status).to_contain_text("上次结果")
                page.get_by_role("button", name="计算竿体", exact=True).click()
                expect(status).to_contain_text("竿体已重新计算")
                changed = page.locator("#metrics strong").first.inner_text()
                assert float(changed.split()[0]) > float(initial.split()[0])
                page.get_by_text("导环、轮座及其他配件", exact=True).click()
                page.locator("#part-1-0").fill("808.5")
                page.get_by_role("button", name="计算竿体", exact=True).click()
                expect(status).to_contain_text("竿体已重新计算")
                page.get_by_text("查看各铺层和导环位置",exact=True).click()
                expect(page.locator("#layoutplot")).to_be_visible()
                assert any("808.5" in t for t in page.locator("#layoutplot title").all_text_contents())
                page.locator("#mandrel-tip").fill("150")
                page.get_by_role("button", name="计算竿体", exact=True).click()
                expect(status).to_contain_text("芯模梢径")
                page.locator("#mandrel-tip").fill("1.4")
                go("抛投模拟","casting")
                expect(page.locator("#motion-payload_g")).to_have_value("8")
                expect(page.locator("#motion-dt_s")).to_be_hidden()
                page.get_by_role("button", name="运行抛投", exact=True).click()
                expect(status).to_contain_text("抛投计算完成", timeout=20000)
                expect(page.get_by_text("最高理论饵速", exact=False)).to_be_visible()
                go("找方案","search")
                expect(page.get_by_text("高级：改参与比较的候选值",exact=True)).to_be_visible()
                page.get_by_role("button", name="开始搜索").click()
                expect(page.locator("#searchout")).to_contain_text("72 组", timeout=15000)
                page.get_by_role("checkbox",name="显示全部组合（含未达标）").check()
                expect(page.get_by_role("navigation",name="候选列表分页")).to_contain_text("第 1 / 8 页")
                page.get_by_role("button",name="下一页",exact=True).click()
                expect(page.get_by_role("navigation",name="候选列表分页")).to_contain_text("第 2 / 8 页")
                assert page.locator("#sweep-table tbody tr").count() == 10
                page.get_by_role("button", name="应用推荐方案").click()
                expect(status).to_contain_text("已应用并重新计算")
                expect(page.locator("#design")).to_be_visible()
                root_value=page.locator("#mandrel-root").input_value()
                go("导出文件","export-files")
                page.get_by_role("button",name="更新预览").click()
                expect(status).to_contain_text("裁片预览已更新")
                with page.expect_download() as dl:
                    page.get_by_role("button", name="下载制造 ZIP").click()
                with ZipFile(BytesIO(Path(dl.value.path()).read_bytes())) as zipf:
                    assert zipf.testzip() is None and "roll-1.svg" in zipf.namelist()
                with page.expect_download() as dl:
                    page.get_by_role("button", name="保存设计 JSON").click()
                data = json.loads(Path(dl.value.path()).read_bytes())
                assert data["case"]["motion"]["mode"] == "lure"
                go("竿体设计","design")
                expect(page.locator("#mandrel-root")).to_have_value(root_value)
                page.get_by_role("button",name="台钓竿").click()
                expect(page.locator("#rod-length")).to_have_value("4500")
                page.get_by_role("button",name="路亚竿").click()
                expect(page.locator("#mandrel-root")).to_have_value(root_value)
                page.get_by_role("button",name="台钓竿").click()
                expect(page.locator("#rod-length")).to_have_value("4500")
                go("抛投模拟","casting")
                page.get_by_role("button", name="运行抛投", exact=True).click()
                expect(status).to_contain_text("抛投计算完成", timeout=20000)
                go("找方案","search")
                page.get_by_role("button", name="开始搜索").click()
                expect(page.locator("#searchout")).to_contain_text("36 组", timeout=15000)
                page.go_back()
                expect(page.locator("#casting")).to_be_visible()
                page.go_forward()
                expect(page.locator("#search")).to_be_visible()
                with tempfile.TemporaryDirectory() as tmp:
                    imported = Path(tmp)/"design.json"
                    imported.write_text(json.dumps(data))
                    page.locator("#file").set_input_files(imported)
                    expect(status).to_contain_text("已导入并重新计算")
                page.reload()
                expect(page.locator("#search")).to_be_visible()
                expect(status).to_contain_text("已恢复这支竿的草稿")
                go("竿体设计","design")
                expect(page.locator("#rod-length")).to_have_value("1980")
                expect(page.locator("#mandrel-root")).to_have_value(root_value)
                page.set_viewport_size({"width":390,"height":844})
                if os.environ.get("OPENROD_SCREENSHOTS"):
                    page.screenshot(path=os.environ["OPENROD_SCREENSHOTS"]+"/mobile.png")
                expect(page.locator("#metrics strong").first).to_be_visible()
                page.set_viewport_size({"width":320,"height":760})
                for label,page_id in [("抛投模拟","casting"),("找方案","search"),("导出文件","export-files"),("竿体设计","design")]:
                    go(label,page_id)
                    assert page.evaluate("document.documentElement.scrollWidth === innerWidth"), page_id
                page.once("dialog",lambda dialog:dialog.dismiss())
                page.get_by_role("button",name="恢复模板").click()
                expect(page.locator("#mandrel-root")).to_have_value(root_value)
                page.once("dialog",lambda dialog:dialog.accept())
                page.get_by_role("button",name="恢复模板").click()
                expect(page.locator("#design-state")).to_have_text("原始模板")
                expect(page.locator("#mandrel-root")).to_have_value("10")
                assert not errors, errors
                browser.close()
            print(f"Browser OK on {urlparse(address).hostname}. Mass after edit: {initial} → {changed}. Two cast modes, sweeps, invalid input, apply, ZIP, JSON round trip, mobile width.")
        finally:
            server.terminate()


if __name__ == "__main__":
    main()
