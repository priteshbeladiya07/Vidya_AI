"""Exercise the real Waitress server and capture optional screenshots."""
import argparse
import os
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from urllib.error import URLError
from urllib.request import urlopen

from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parents[1]


def port_number():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def exercise(base, executable, screenshot_dir):
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(executable_path=executable, args=["--no-sandbox"])
        desktop = browser.new_page(viewport={"width": 1440, "height": 1000})
        errors = []
        desktop.on("pageerror", lambda e: errors.append(str(e)))
        assert desktop.goto(base).status == 200
        desktop.get_by_role("heading", name="Don't just learn. Understand.").wait_for()
        if screenshot_dir:
            desktop.screenshot(path=str(screenshot_dir / "landing.png"), full_page=True)
        desktop.get_by_role("button", name="Try sample material").click()
        desktop.get_by_role("heading", name="Light and photosynthesis").wait_for(timeout=20000)
        if screenshot_dir:
            desktop.screenshot(path=str(screenshot_dir / "study-room.png"), full_page=True)
        citation = desktop.get_by_role("button", name="Page 1", exact=True)
        citation.focus()
        citation.press("Enter")
        desktop.locator("dialog[open] mark").wait_for()
        assert "Plants use light energy" in desktop.locator("dialog[open] mark").inner_text()
        if screenshot_dir:
            desktop.screenshot(path=str(screenshot_dir / "source-evidence.png"), full_page=True)
        desktop.get_by_role("button", name="Next page").click()
        desktop.get_by_text("Page 2 of 3").wait_for()
        desktop.keyboard.press("Escape")
        assert not desktop.locator("dialog[open]").count()
        assert citation.evaluate("(el) => document.activeElement === el")
        desktop.get_by_role("combobox", name="Learning language").select_option("hi")
        desktop.get_by_role("status").get_by_text("Learning language updated.").wait_for()
        desktop.reload()
        expect(desktop.get_by_role("combobox", name="Learning language")).to_have_value("hi")
        desktop.get_by_role("button", name="Check my understanding").click()
        desktop.get_by_role("alert").get_by_text("configured model", exact=False).wait_for()
        desktop.get_by_role("button", name="Library", exact=True).click()
        desktop.get_by_label("Title").fill("Browser workflow notes")
        desktop.get_by_label("Notes", exact=True).fill("Some materials expand when warmed. Heat can increase particle motion.")
        desktop.get_by_role("button", name="Save notes").click()
        desktop.get_by_role("heading", name="Browser workflow notes").wait_for()
        desktop.get_by_role("button", name="Library", exact=True).click()
        desktop.get_by_role("searchbox", name="Search library").fill("workflow")
        assert desktop.get_by_role("heading", name="Browser workflow notes").is_visible()
        assert not desktop.get_by_role("heading", name="Light & Leaves").is_visible()
        desktop.get_by_role("button", name="Delete Browser workflow notes").click()
        desktop.get_by_role("dialog").get_by_role("button", name="Delete", exact=True).click()
        desktop.get_by_text("Material deleted.").wait_for()
        assert not desktop.get_by_role("heading", name="Browser workflow notes").count()

        mobile = browser.new_page(viewport={"width": 390, "height": 844}, is_mobile=True, has_touch=True)
        mobile.on("pageerror", lambda e: errors.append(str(e)))
        assert mobile.goto(base).status == 200
        mobile.get_by_role("button", name="Try sample material").tap()
        mobile.get_by_role("heading", name="Light and photosynthesis").wait_for(timeout=20000)
        for width in (320, 390, 768, 1024):
            mobile.set_viewport_size({"width": width, "height": 844})
            actual = mobile.evaluate("({view:innerWidth, content:document.documentElement.scrollWidth})")
            assert actual["content"] <= actual["view"], actual
        mobile.set_viewport_size({"width":390,"height":844})
        if screenshot_dir:
            mobile.screenshot(path=str(screenshot_dir / "mobile-study-room.png"), full_page=True)
        mobile.get_by_role("button", name="Workspace menu").tap()
        mobile.get_by_role("button", name="Settings", exact=True).tap()
        mobile.get_by_role("heading", name="Make it yours.").wait_for()
        assert not errors, errors
        print("Browser smoke passed: Chromium desktop, mobile and intermediate widths; real upload, citation, keyboard, language persistence, deletion and missing-provider states.")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--browser", help="Optional path to installed Chromium or Chrome")
    parser.add_argument("--screenshots", type=Path)
    args = parser.parse_args()
    screenshots = args.screenshots.resolve() if args.screenshots else None
    if screenshots:
        screenshots.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="vidya-browser-") as temporary:
        port = port_number()
        env = {**os.environ, "VIDYA_HOST":"127.0.0.1", "VIDYA_DB":str(Path(temporary) / "db.sqlite"),
               "VIDYA_ORIGIN":"", "VIDYA_SECURE_COOKIE":"false", "ENABLE_AI_FALLBACK":"false",
               "ANTHROPIC_API_KEY":"", "GEMINI_API_KEY":"", "GROQ_API_KEY":""}
        server = subprocess.Popen([sys.executable, "run.py", "--port", str(port)], cwd=ROOT, env=env,
                                  creationflags=subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0)
        try:
            base = f"http://127.0.0.1:{port}/"
            for _ in range(50):
                if server.poll() is not None:
                    raise RuntimeError("The production server exited during startup.")
                try:
                    with urlopen(base, timeout=1):
                        break
                except URLError:
                    time.sleep(.2)
            else:
                raise RuntimeError("The production server did not start.")
            exercise(base, args.browser, screenshots)
        finally:
            server.terminate()
            server.wait(timeout=10)


if __name__ == "__main__":
    main()
