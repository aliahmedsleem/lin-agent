from contextlib import closing
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
from playwright.sync_api import expect, sync_playwright
from lin import connect
from web import Workspace

def main():
    with TemporaryDirectory() as tmp:
        path = Path(tmp)/"private/lin.db"
        with closing(connect(path)):
            pass
        with Workspace(0,path,"demo",True,"local-synthetic-test-key") as s:
            Thread(target=s.serve_forever,daemon=True).start()
            try:
                with sync_playwright() as p:
                    browser = p.chromium.launch(executable_path=os.getenv("CHROMIUM_EXECUTABLE"))
                    for width in (320,390,768,1440):
                        page = browser.new_page(viewport={"width":width,"height":850},
                                                is_mobile=width<=390,has_touch=width<=390)
                        errors, remote = [], []
                        page.on("pageerror",lambda error: errors.append(str(error)))
                        page.on("request",lambda req: remote.append(req.url) if not req.url.startswith(s.origin+"/") else None)
                        page.goto(s.origin)
                        def fits():
                            assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
                        fits()
                        page.locator("#key").fill("local-synthetic-test-key")
                        page.locator("#unlock button").click()
                        page.locator("#prompt").fill("هلا لين")
                        page.locator("#submit").click()
                        expect(page.locator("#messages")).to_contain_text("نسخة العرض")
                        fits()
                        if width == 390 and os.getenv("LIN_SCREENSHOT"):
                            page.screenshot(path=os.environ["LIN_SCREENSHOT"],full_page=True)
                        page.locator("[data-view=memory]").click()
                        page.locator("#note").fill("ملاحظة مثال")
                        page.locator("#remember button").click()
                        page.locator("#notelist li").wait_for()
                        fits()
                        page.once("dialog",lambda dialog: dialog.accept())
                        page.locator("#notelist button").click()
                        expect(page.locator("#notelist li")).to_have_count(0)
                        page.locator("#lessonKind").select_option("procedure")
                        page.locator("#lessonTitle").fill("نهاية اليوم "+str(width))
                        page.locator("#lessonText").fill("اكتب شنو خلصت اليوم.")
                        page.locator("#lessonForm button").click()
                        expect(page.locator("#lessonList")).to_contain_text("اكتب شنو خلصت")
                        fits()
                        page.locator("[data-view=chat]").click()
                        page.locator("#prompt").fill("شنو خطوات نهاية اليوم "+str(width)+"؟")
                        page.locator("#submit").click()
                        expect(page.locator("#messages")).to_contain_text("اكتب شنو خلصت")
                        page.locator("[data-view=skills]").click()
                        page.locator("#skillname").fill("disk"+str(width))
                        page.locator("#teach button").click()
                        row = page.locator("#skilllist li").filter(has_text="disk"+str(width))
                        row.get_by_role("button").click()
                        expect(page.locator("#status")).to_contain_text("GiB")
                        fits()
                        page.locator("[data-view=continuity]").click()
                        page.locator("#address").fill("اسم تجريبي")
                        page.locator("#saveProfile button").click()
                        expect(page.locator("#status")).to_contain_text("انحفظ ملف الشخصية")
                        page.locator("#pointTitle").fill("Demo"+str(width))
                        page.locator("#pointDecision").fill("قرار نموذجي")
                        page.locator("#pointStep").fill("نكمل من هنا")
                        page.locator("#savePoint button").click()
                        expect(page.locator("#points")).to_contain_text("نكمل من هنا")
                        fits()
                        page.reload()
                        page.locator("#key").fill("local-synthetic-test-key")
                        page.locator("#unlock button").click()
                        page.locator("#prompt").fill("وين وقفنا بمشروع Demo"+str(width)+"؟")
                        page.locator("#submit").click()
                        expect(page.locator("#messages")).to_contain_text("نكمل من هنا")
                        assert not errors, errors
                        assert not remote, remote
                        page.close()
                        print(f"PASS {width}px: unlock/chat/memory/skills")
                    browser.close()
            finally:
                s.shutdown()
if __name__ == "__main__":
    main()
