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
    binary = os.environ.get("OPENROD_BINARY")
    command = [binary] if binary else [sys.executable, "examples/design/workbench.py"]
    with subprocess.Popen(
        command + ["--port", "0"],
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

                page.locator("#bendtest").click()
                expect(page.locator("#bendplot polyline")).to_have_count(2)
                expect(page.locator("#bendnote")).to_contain_text("实线 1 N")
                page.locator("#gravity").check()
                page.locator("#tipforce").fill("0")
                page.locator("#bendtest").click()
                expect(page.locator("#bendnote")).to_contain_text("含自重")
                expect(page.locator("#bendnote")).not_to_contain_text("下挠 0.00 mm")
                expect(page.locator("#blankStats tbody tr")).to_have_count(6)
                page.locator("#specimen").select_option("bare")
                page.locator("#bendtest").click()
                expect(page.locator("#bendnote")).to_contain_text("裸胚")
                with page.expect_download() as dl:
                    page.locator("#bendcsv").click()
                lines = Path(dl.value.path()).read_text().splitlines()
                last = lines[-1].split(",")
                assert last[:3] == ["bare","true","0"]
                assert abs(float(last[3])-1980) < 1e-6
                page.locator("#measurements summary").click()
                page.locator("#observations").fill("0,0\n1980," + str(float(last[-1])+2))
                expect(page.locator("#residual")).to_contain_text("1.414 mm")
                expect(page.locator("#residual")).to_contain_text("2.000 mm")
                page.locator("#observations").fill("2000,3")
                expect(page.locator("#residual")).to_contain_text("第 1 行")
                page.get_by_text("目录材料 / 配件质量",exact=True).click()
                page.locator("#dps-toward_butt_mm").fill("50")
                page.locator("#dps-toward_tip_mm").fill("50")
                page.locator("#dps-extra_EI_Nm2").fill("10")
                page.locator("#dps-basis").fill("synthetic test")
                page.locator("#mandrel-root").fill("10.5")
                expect(page.locator("#bendplot")).to_be_hidden()
                expect(status).to_contain_text("上次结果")
                page.get_by_role("button", name="计算竿体", exact=True).click()
                expect(status).to_contain_text("竿体已重新计算")
                expect(page.locator("#eiplot polyline")).to_have_count(2)
                paths = page.locator("#eiplot polyline").evaluate_all("els=>els.map(e=>e.getAttribute('points'))")
                assert paths[0] != paths[1]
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
                page.get_by_text("自定义挥竿动作",exact=True).click()
                page.get_by_role("button",name="填入示例动作").click()
                expect(page.locator("#motion-stroke_deg")).to_be_disabled()
                page.get_by_role("button", name="运行抛投", exact=True).click()
                expect(status).to_contain_text("抛投计算完成", timeout=20000)
                expect(page.get_by_text("最高理论饵速", exact=False)).to_be_visible()
                expect(page.locator("#castscene circle")).to_have_count(11)
                frames = page.locator("#castframe")
                frames.fill(frames.get_attribute("max"))
                expect(page.locator("#framestats")).to_contain_text("竿底 (120.0, 10.0) mm")
                expect(page.locator("#framestats")).to_contain_text("转角 40.0°")
                frames.fill("0")
                page.locator("#playcast").click()
                expect(page.locator("#framestats")).not_to_contain_text("0.00000 s")
                page.locator("#peakTorque").click()
                with page.expect_download() as drive_dl:
                    page.locator("#driveCSV").click()
                import csv
                drive = list(csv.DictReader(Path(drive_dl.value.path()).read_text().splitlines()))
                assert len(drive) == 2401
                peak_moment = max(drive, key=lambda r: abs(float(r["torque_Nm"])))
                expect(page.locator("#driveStats")).to_contain_text(f'{float(peak_moment["torque_Nm"]):.4f} N·m')
                expect(page.locator("#framestats")).to_contain_text(f'{float(peak_moment["time_s"]):.5f} s')
                page.locator("#peakT").click()
                expect(page.locator("#playcast")).to_have_text("播放")
                peak = page.locator("#castout strong").nth(1).inner_text()
                expect(page.locator("#framestats")).to_contain_text("张力 "+peak)
                page.locator("#castframe").fill("0")
                expect(page.locator("#framestats")).to_contain_text("0.00000 s")
                page.locator("#motion-payload_g").fill("9")
                expect(page.locator("#replay")).to_be_hidden()
                page.locator("#motion-payload_g").fill("8")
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
                def expand(section):
                    panel = page.locator(f'details[data-section="{section}"]')
                    if not panel.evaluate("e=>e.open"):
                        panel.locator("summary").first.click()
                expand("catalog")
                page.get_by_role("button",name="复制碳布 ud150",exact=True).click()
                page.locator("#cloth1-identity").fill("Test Mill")
                page.locator("#cloth1-sku").fill("Carbon-X")
                page.locator("#cloth1-source").fill("Sample sheet A")
                page.get_by_role("button",name="复制配件 dps",exact=True).click()
                page.locator("#part1-identity").fill("Test Parts")
                page.locator("#part1-model").fill("Seat-Y")
                page.locator("#part1-length").fill("120")
                page.locator("#part1-od").fill("21")
                page.locator("#part1-source").fill("Sample sheet B")
                expand("plies")
                page.locator("#ply-material-0").select_option("cloth1")
                expand("parts")
                page.locator("#part-model-0").select_option("part1")
                page.locator("#calculate").click()
                expect(status).to_contain_text("竿体已重新计算")
                go("导出文件","export-files")
                page.get_by_role("button",name="更新预览").click()
                expect(status).to_contain_text("裁片预览已更新")
                with page.expect_download() as dl:
                    page.get_by_role("button", name="下载制造 ZIP").click()
                with ZipFile(BytesIO(Path(dl.value.path()).read_bytes())) as zipf:
                    import xml.etree.ElementTree as ET
                    cards = page.locator(".rollcard")
                    assert cards.count() == len([n for n in zipf.namelist() if n.startswith("roll-")])
                    for idx, card in enumerate(cards.all(), 1):
                        svg = ET.fromstring(zipf.read(f"roll-{idx}.svg"))
                        expected = [r.get("points") for r in svg.findall(".//{*}polygon")]
                        actual = card.locator("polygon").evaluate_all("els=>els.map(e=>e.getAttribute('points'))")
                        assert actual == expected and actual
                        control = card.locator("button").last
                        control.click()
                        expect(control).to_have_attribute("aria-pressed","true")
                        expect(card.locator(".rollinfo")).to_contain_text(control.inner_text().split(" · ")[0])
                    bom = zipf.read("bom.csv").decode("utf-8-sig")
                    assert all(v in bom for v in ["Test Mill","Carbon-X","Sample sheet A","Test Parts","Seat-Y","Sample sheet B"])
                    assert "Carbon-X" in zipf.read("layup.csv").decode("utf-8-sig")
                    assert "Seat-Y" in zipf.read("assembly.csv").decode("utf-8-sig")
                    assert zipf.testzip() is None and "roll-1.svg" in zipf.namelist()
                go("竿体设计","design")
                page.locator("#finish summary").click()
                expect(page.locator("#seatFit")).to_contain_text("140–260 mm")
                expect(page.locator("#rodview ellipse")).to_have_count(8)
                page.locator("#grip").select_option("eva")
                page.locator("#hoodLength").fill("37")
                page.locator("#gripLength").fill("180")
                expect(page.locator("#fitnote")).to_contain_text("重叠")
                page.locator("#gripLength").fill("120")
                expect(page.locator("#fitnote")).to_be_empty()
                page.locator("#gripMass").fill("12.5")
                page.locator("#hoodMass").fill("2")
                page.locator("#hoodMode").select_option("density")
                expect(page.locator("#hoodMass")).to_be_disabled()
                expect(page.locator("#sleeveInfo")).to_contain_text("0.100 至 0.300")
                page.locator("#shaftTol").fill("0.15")
                expect(page.locator("#fitnote")).to_contain_text("正间隙")
                page.locator("#shaftTol").fill("0.05")
                page.locator("#calculate").click()
                expect(status).to_contain_text("竿体已重新计算")
                go("导出文件","export-files")
                with page.expect_download() as dl:
                    page.get_by_role("button", name="保存设计 JSON").click()
                data = json.loads(Path(dl.value.path()).read_bytes())
                assert data["case"]["finish"]["hoodLength"] == 37
                assert data["case"]["motion"]["mode"] == "lure"
                assert data["case"]["motion"]["poses"][-1] == [.28,120,10,40]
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
                expect(page.locator("#castscene circle")).to_have_count(3)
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
                expect(page.locator("#ply-material-0")).to_have_value("cloth1")
                expect(page.locator("#part-model-0")).to_have_value("part1")
                expect(page.locator("#grip")).to_have_value("eva")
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
