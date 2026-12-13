"""Optional Chromium tests with an isolated fixture-only tutor transport."""
import os
from pathlib import Path
from threading import Event, Thread

import pytest
from playwright.sync_api import expect, sync_playwright
from test_workflows import PHRASE, PROVIDER, make_pdf, model
from werkzeug.serving import make_server

from vidya.app import create_app

CHROME = os.getenv("VIDYA_TEST_BROWSER")
pytestmark = pytest.mark.skipif(not CHROME, reason="Set VIDYA_TEST_BROWSER to a Chromium executable.")


def test_full_ui_learning_journey(tmp_path):
    assert Path(CHROME).is_file()
    app = create_app({"TESTING":True, "VIDYA_DB":tmp_path / "fixture.sqlite"}, providers=[PROVIDER], transport=model)
    server = make_server("127.0.0.1", 0, app, threaded=True)
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(executable_path=CHROME, args=["--no-sandbox"])
            page = browser.new_page(viewport={"width":1200, "height":900})
            page.set_default_timeout(12000)
            errors = []
            page.on("pageerror", lambda error: errors.append(str(error)))
            page.goto(f"http://127.0.0.1:{server.server_port}")
            page.locator(".hero [data-action=sample]").click()
            page.get_by_role("button", name="Check my understanding").click()
            expect(page.get_by_role("heading", name="Why might a lamp increase sugar production when light is scarce?")).to_be_visible()
            draft = page.get_by_role("textbox", name="Your answer")
            # Some speech services deliver the last phrase only after stop().
            page.evaluate("""() => {
                window.SpeechRecognition = class {
                    start() { this.onstart(); }
                    stop() {
                        window.deliverFinal = () => {
                            const result = Object.assign([{transcript:'first answer'}], {isFinal:true});
                            this.onresult({resultIndex:0, results:[result]});
                            this.onend();
                        };
                    }
                };
            }""")
            draft.fill("wrong")
            page.get_by_role("button", name="Dictate", exact=True).click()
            page.get_by_role("button", name="Stop dictation").click()
            expect(page.get_by_role("button", name="Submit answer")).to_be_disabled()
            page.evaluate("window.deliverFinal()")
            expect(draft).to_have_value("wrong first answer")
            page.reload()
            expect(draft).to_have_value("wrong first answer")
            page.get_by_role("button", name="Submit answer").click()
            expect(page.get_by_text("Incorrect · Independent")).to_be_visible()
            page.get_by_role("button", name="New question").click()
            expect(page.get_by_role("heading", name="Which resource limits sugar production in a dim room with ample water and carbon dioxide?")).to_be_visible()
            draft.fill("wrong second answer")
            page.get_by_role("button", name="Submit answer").click()
            expect(page.get_by_role("button", name="Practise my weak topics")).to_be_visible()
            page.get_by_role("button", name="My understanding").click()
            expect(page.get_by_text("Weak · 0/10 independent estimate")).to_be_visible()
            page.get_by_role("button", name="Practise my weak topics").click()
            expect(page.get_by_role("heading", name="Explain how available light affects the rate of photosynthesis.")).to_be_visible()
            page.get_by_role("combobox", name="Learning language").select_option("gu")
            page.get_by_role("button", name="Translate current question").click()
            expect(page.get_by_role("heading", name="ઓછા પ્રકાશમાં દીવો ખાંડનું ઉત્પાદન કેમ વધારી શકે છે?")).to_be_visible()
            draft.fill("correct paraphrase")
            page.get_by_role("button", name="Submit answer").click()
            expect(page.get_by_text("પ્રકાશ ખાંડ બનાવવા માટે ઊર્જા આપે છે.", exact=True)).to_be_visible()
            page.get_by_role("button", name="Ask Vidya", exact=True).click()
            page.get_by_role("textbox", name="Your message").fill("Does Jupiter have moons?")
            page.get_by_role("button", name="Send", exact=True).click()
            expect(page.get_by_text("આ વિષય તમારી અભ્યાસ સામગ્રીમાં આવરી લેવાયો નથી.", exact=False)).to_be_visible()
            markup = page.evaluate("""async () => {
                const { prose } = await import('/static/views.js');
                return prose('<svg> and $x^2$ with code ' + String.fromCharCode(96) + '<source>' + String.fromCharCode(96));
            }""")
            assert "&lt;svg&gt;" in markup and "<math" in markup and "<msup>" in markup
            assert "<code>&lt;source&gt;</code>" in markup
            highlighted = page.evaluate("""async () => {
                const { sourceText } = await import('/static/views.js');
                return sourceText('The rate (A+B) increases, then falls.', 'rate (A+B) increases');
            }""")
            assert highlighted == "The <mark>rate (A+B) increases</mark>, then falls."
            display = page.evaluate(r"""async () => {
                const { study, sourceText } = await import('/static/views.js');
                const topic = {id:'t1', name:'Light', evidence:[{page:1, quote:'Some light'}]};
                const answer = {answer:'Light matters.\n- Light provides energy.\n- Water matters.',
                    evidence:[{page:3, quote:'Shade'}, {page:1, quote:'Light energy'}]};
                const host = document.createElement('div');
                host.innerHTML = study({mode:'learn', prefs:{language:'en'}, explanation:answer},
                    {id:'d', topics:[topic]}, topic);
                const pages = [...host.querySelectorAll('.citations button')];
                const source = sourceText('Some light.\r\nLight energy comes\r\nfrom the sun.',
                    JSON.parse(pages[0].dataset.quotes), 'pdf');
                return {pages:pages.map(b => b.dataset.page), source,
                    bullets:host.querySelectorAll('.prose li').length};
            }""")
            assert display["pages"] == ["1", "3"] and display["bullets"] == 2
            assert display["source"] == "<p><mark>Some light</mark>.</p><p><mark>Light energy</mark> comes from the sun.</p>"
            page.get_by_role("button", name="Library", exact=True).click()
            page.locator("input[type=file]").set_input_files({
                "name":"mixed.pdf", "mimeType":"application/pdf", "buffer":make_pdf(3, middle_gap=True),
            })
            page.locator("form[data-form=upload] button").click()
            page.get_by_role("button", name="Review page 2").click()
            page.get_by_role("button", name="Draft with vision").click()
            expect(page.locator("#ocr-status")).to_contain_text("handwritten word")
            expect(page.locator("textarea[name=transcription]")).to_have_value(PHRASE)
            page.get_by_role("button", name="Save transcription").click()
            page.get_by_role("button", name="Find topics").click()
            expect(page.locator(".canvas-content")).to_contain_text("Spring energy")
            # The learner can read, navigate and reconnect without a second AI run.
            release = Event()
            calls = []

            def delayed(provider, instruction, data, *rest):
                if "Identify 1 to 7" in instruction:
                    calls.append("index")
                    assert release.wait(20)
                return model(provider, instruction, data, *rest)

            app.extensions["vidya_sentinel"].transport = delayed
            page.get_by_role("button", name="Library", exact=True).click()
            page.locator("input[type=file]").set_input_files({
                "name":"indexing.pdf", "mimeType":"application/pdf", "buffer":make_pdf(16),
            })
            page.locator("form[data-form=upload] button").click()
            try:
                expect(page.locator(".source-preview")).to_contain_text("section 16")
                page.locator(".source-preview").get_by_role("button", name="Page 16").click()
                expect(page.locator("#drawer-content")).to_contain_text("section 16")
                page.keyboard.press("Escape")
                page.get_by_role("button", name="Library", exact=True).click()
                page.get_by_role("button", name="Try sample material").click()
                expect(page.locator(".canvas-content")).to_contain_text("Light and photosynthesis")
                page.get_by_role("button", name="Library", exact=True).click()
                page.locator('.row[data-title="indexing"]').get_by_role("button", name="Open").click()
                page.reload()
                expect(page.locator(".busy")).to_contain_text("Finding topics")
            finally:
                release.set()
            expect(page.locator(".canvas-content")).to_contain_text("Spring energy")
            assert calls == ["index"]
            assert not errors, errors
    finally:
        server.shutdown()
        thread.join(timeout=5)
        server.server_close()
