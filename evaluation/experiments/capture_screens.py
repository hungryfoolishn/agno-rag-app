"""浏览器截图验收：Document Intelligence 关键页面（只读）。"""
from pathlib import Path

from playwright.sync_api import sync_playwright

OUT = Path("/data/python/agno-rag-app/docs/document-intelligence-v1/screenshots")
OUT.mkdir(parents=True, exist_ok=True)
BASE = "http://127.0.0.1:8060"

pages = [
    ("01-chat", "/", None),
    ("02-knowledge-assets", "/#/di/assets", None),
    ("03-entities", "/#/di/entities", None),
    ("04-keywords", "/#/di/keywords", None),
    ("05-attributes", "/#/di/attributes", None),
    ("06-retrieval-lab", "/#/di/lab", None),
]

with sync_playwright() as p:
    b = p.chromium.launch()
    ctx = b.new_context(viewport={"width": 1440, "height": 900})
    page = ctx.new_page()
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)

    for name, path, wait in pages:
        page.goto(BASE + path, timeout=30000)
        page.wait_for_timeout(2500)
        page.screenshot(path=str(OUT / f"{name}.png"), full_page=False)
        print(f"✅ {name}")

    # 文档编辑页（第一个文档）
    page.goto(BASE + "/#/di/assets", timeout=30000)
    page.wait_for_timeout(2500)
    link = page.locator(".doc-link").first
    if link.count():
        link.click()
        page.wait_for_timeout(3000)
        page.screenshot(path=str(OUT / "07-document-editor-basic.png"))
        print("✅ 07-document-editor-basic")
        # 知识描述 tab
        page.locator(".di-tab").nth(1).click()
        page.wait_for_timeout(1200)
        page.screenshot(path=str(OUT / "08-document-editor-knowledge.png"))
        print("✅ 08-document-editor-knowledge")
        # 章节结构
        page.locator(".di-tab").nth(2).click()
        page.wait_for_timeout(1200)
        page.screenshot(path=str(OUT / "09-document-editor-sections.png"))
        print("✅ 09-document-editor-sections")
        # 版本历史
        page.locator(".di-tab").nth(5).click()
        page.wait_for_timeout(1200)
        page.screenshot(path=str(OUT / "10-document-editor-versions.png"))
        print("✅ 10-document-editor-versions")

    # 检索 Lab 执行一次对照（写操作安全：只读检索）
    page.goto(BASE + "/#/di/lab", timeout=30000)
    page.wait_for_timeout(2000)
    try:
        page.fill(".lab-query", "昆仑数据库的慢查询阈值是多少")
        page.click("text=⚖️ 对照检索")
        page.wait_for_timeout(20000)
        page.screenshot(path=str(OUT / "11-lab-compare.png"))
        print("✅ 11-lab-compare")
    except Exception as e:
        print("lab interactive skip:", str(e)[:80])

    b.close()
    print("\nconsole/page errors:", len(errors))
    for e in errors[:10]:
        print("  ERR:", e[:150])
