"""API and failure-injection tests. The synthetic model is passed as a test dependency."""
import io
import json
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from threading import Barrier, Event
from uuid import uuid4

import pytest
from PIL import Image
from pydantic import ValidationError
from reportlab.pdfgen.canvas import Canvas

from vidya.app import COOKIE, create_app
from vidya.learning import EvidenceIssue, Grade, Reply, verified, verify_result
from vidya.mastery import difficulty, profile
from vidya.materials import SAMPLE, Problem, extract, passages, retrieve
from vidya.sentinel import CallFailure, Provider, Sentinel
from vidya.store import Store

LIGHT = "Plants use light energy to make sugars from carbon dioxide and water."
PHRASE = "An elastic spring returns stored energy when the load is removed."
NOTES = PHRASE + " A stronger restoring force resists displacement."
QUESTIONS = {
    "en": ["Why might a lamp increase sugar production when light is scarce?",
           "Which resource limits sugar production in a dim room with ample water and carbon dioxide?",
           "Explain how available light affects the rate of photosynthesis.",
           "Predict the effect of moving a weak lamp closer to an aquatic plant.",
           "What is mistaken about saying extra water always increases photosynthesis?"],
    "hi": ["कम रोशनी में दीपक से शर्करा उत्पादन क्यों बढ़ सकता है?"],
    "gu": ["ઓછા પ્રકાશમાં દીવો ખાંડનું ઉત્પાદન કેમ વધારી શકે છે?"],
}


def make_pdf(count=16, empty=False, middle_gap=False):
    output = io.BytesIO()
    c = Canvas(output)
    for i in range(1, count + 1):
        if not empty and not (middle_gap and i == 2):
            c.drawString(54, 720, f"Spring energy, section {i}")
            c.drawString(54, 690, PHRASE)
        c.showPage()
    c.save()
    return output.getvalue()


def model(provider, instruction, data, image, limit, timeout):
    if "Independently verify" in instruction or "Verify that every translation" in instruction:
        return json.dumps({"supported": True, "reason": "Fixture semantic review"}), 90, 22
    source = data.get("source", [{"id": "p1-1", "text": NOTES}])
    quote = next((line for line in (PHRASE, LIGHT) if line in source[0]["text"]), source[0]["text"][:60])
    ref = {"id": source[0]["id"], "quote": quote}
    if "Translate the question" in instruction:
        item = {"prompt": QUESTIONS["gu"][0], "objective": "પ્રકાશ અને ઊર્જા", "hint": "ઊર્જા જુઓ",
                "guide": "પ્રકાશની ભૂમિકા વિચારો", "explanation": "પ્રકાશ ખાંડ બનાવવા માટે ઊર્જા આપે છે."}
    elif "Identify 1 to 7" in instruction:
        item = {"topics": [{"name": "Spring energy", "description": PHRASE, "evidence": [ref]}]}
    elif "Write one conceptual" in instruction:
        lang = "hi" if data["language"].startswith("Hindi") else "gu" if data["language"].startswith("Gujarati") else "en"
        bank = QUESTIONS[lang]
        prompt = next((q for q in bank if q not in data["priorQuestions"]), bank[0])
        item = {"prompt": prompt if quote != PHRASE else "Why does a released spring return energy?",
                "kind": "Why", "objective": "Relate the resource to the process.",
                "expected": "The energy supply allows the process to proceed.",
                "rubric": [{"skill": "Identify the relevant resource", "points": 6, "evidence": ref},
                           {"skill": "Connect the resource to the outcome", "points": 4, "evidence": ref}],
                "hint": "Think about the energy supply.", "evidence": [ref]}
    elif "Grade by meaning" in instruction:
        answer = data["answer"]
        marks = [6, 4] if answer.startswith("correct") else [6, 0] if answer.startswith("partial") else [0, 0]
        explanation = ("प्रकाश शर्करा बनाने के लिए ऊर्जा देता है।" if data["language"].startswith("Hindi")
                       else "પ્રકાશ ખાંડ બનાવવા માટે ઊર્જા આપે છે." if data["language"].startswith("Gujarati")
                       else LIGHT)
        item = {"abstain": answer == "ambiguous", "marks": [
            {"index": i, "points": value, "reason": "Fixture criterion" } for i, value in enumerate(marks)],
            "understood": ["Identified the resource."] if marks[0] else [],
            "missing": ["Consider the energy source."] if not marks[1] else [],
            "contradiction": None, "outsideSource": None, "misconception": None,
            "explanation": explanation, "nextStep": "Review the passage.", "evidence": [ref]}
    elif "Transcribe only" in instruction:
        assert image
        item = {"reliable": False, "transcription": PHRASE, "uncertain": ["Review the handwritten word."]}
    elif "Rewrite the question" in instruction:
        item = {"rewritten": "spring energy"}
    else:
        covered = "Jupiter" not in data["request"]
        language = data["language"]
        answer = "हाँ, प्रकाश ऊर्जा देता है।" if language.startswith("Hindi") else "પ્રકાશ ઊર્જા આપે છે." if language.startswith("Gujarati") else quote
        item = {"covered": covered, "answer": answer, "evidence": [ref] if covered else []}
    return json.dumps(item, ensure_ascii=False), 100, 40


PROVIDER = Provider("Anthropic", "explicit-test-model", "", (0, 0), True)
FALLBACK = Provider("Groq", "explicit-test-model", "", (0, 0), False, "fallback")


@pytest.fixture
def app(tmp_path):
    return create_app({"TESTING": True, "VIDYA_DB": tmp_path / "vidya.sqlite"}, providers=[PROVIDER], transport=model)


def add(client, *, pdf=None, sample=False):
    form = {"sample": "true"} if sample else {"file": (io.BytesIO(pdf), "springs.pdf")} if pdf else {"notes": NOTES, "title": "Springs"}
    response = client.post("/api/documents", data=form)
    assert response.status_code in (200, 201), response.get_json()
    return response.get_json()["id"]


def action(client, doc, kind, **body):
    return client.post(f"/api/documents/{doc}/do/{kind}", json={"key": uuid4().hex, **body})


def build(client, doc, **kwargs):
    response = action(client, doc, "question", topic="t1", **kwargs)
    assert response.status_code == 200, response.get_json()
    return response.get_json()


def test_j01_j05_assessment_journey(app):
    c = app.test_client()
    doc = add(c, sample=True)
    for score, text in [(0, "wrong one"), (0, "wrong two"), (6, "partial answer"), (10, "correct answer"), (10, "correct paraphrase")]:
        q = build(c, doc)
        assert {"expected", "rubric", "objective", "hint"}.isdisjoint(q)
        key = uuid4().hex
        payload = {"question": q["id"], "answer": text, "key": key, "language": "en"}
        grade = action(c, doc, "grade", **payload)
        assert grade.status_code == 200, grade.get_json()
        result = grade.get_json()
        assert result["score"] == score
        ref = result["evidence"][0]
        page = c.get(f"/api/documents/{doc}/source/{ref['page']}").get_json()
        assert ref["quote"] in " ".join(page["text"].split())
        assert action(c, doc, "grade", **payload).get_json() == result
        attempts = c.get("/api/workspace").get_json()["attempts"]
        if len(attempts) == 2:
            assert c.get("/api/workspace").get_json()["documents"][0]["topics"][0]["profile"]["state"] == "Weak"
    assert len(attempts) == 5
    assert len({a["question"] for a in attempts}) == 5


def test_account_upgrade_login_and_guest_isolation(app):
    from vidya.accounts import LOGIN_COOKIE

    first = app.test_client()
    doc = add(first, sample=True)
    guest = first.get_cookie(COOKIE).value
    credentials = {"email": "Student@example.test", "password": "example passphrase 42"}
    register = {**credentials, "name": "Learner", "confirmation": credentials["password"]}
    assert first.post("/api/auth/register", json=register).status_code == 200
    account = first.get("/api/workspace").get_json()
    assert account["documents"][0]["id"] == doc
    assert account["user"] == {"name": "Learner", "email": "student@example.test"}
    old_browser = app.test_client()
    old_browser.set_cookie(COOKIE, guest)
    assert old_browser.get(f"/api/documents/{doc}/source/1").status_code == 404
    guest_doc = add(old_browser)
    assert old_browser.post("/api/auth/register", json=register).status_code == 409
    assert old_browser.post("/api/auth/login", json={**credentials, "password": "wrong"}).status_code == 401
    assert old_browser.post("/api/auth/login", json=credentials).status_code == 200
    assert old_browser.get("/api/workspace").get_json()["documents"][0]["id"] == doc
    session = old_browser.get_cookie(LOGIN_COOKIE).value
    assert old_browser.post("/api/auth/logout", json={}).status_code == 200
    assert old_browser.get("/api/workspace").get_json()["documents"][0]["id"] == guest_doc
    old_browser.set_cookie(LOGIN_COOKIE, session)
    assert old_browser.get(f"/api/documents/{doc}/source/1").status_code == 404
    stale = {"X-Vidya-Scope": account["scope"]}
    assert old_browser.delete("/api/workspace", headers=stale).status_code == 409
    assert first.delete("/api/workspace").status_code == 200
    assert first.get("/api/workspace").get_json()["user"] == account["user"]
    assert first.get("/api/workspace").get_json()["documents"] == []


def test_account_validation_and_expiry(app):
    c = app.test_client()
    for path in ("/login", "/register", "/guest"):
        assert c.get(path).status_code == 200
    data = {"email": "learner@example.test", "name": "Sam", "password": "a practice password"}
    assert c.post("/api/auth/register", json=data).status_code == 400
    assert c.post("/api/auth/register", json={**data, "password": "tiny", "confirmation": "tiny"}).status_code == 400
    data["confirmation"] = data["password"]
    assert c.post("/api/auth/register", json=data, headers={"Origin": "https://other.test"}).status_code == 403
    assert c.post("/api/auth/register", json=data).status_code == 200
    with app.extensions["vidya_store"].connect() as db:
        assert db.execute("SELECT password_hash FROM account").fetchone()[0] != data["password"]
        db.execute("UPDATE login_session SET expires=0")
    assert c.get("/api/workspace").get_json()["user"] is None


def test_j02_unfamiliar_pdf(app):
    c = app.test_client()
    doc = add(c, pdf=make_pdf())
    assert c.post(f"/api/documents/{doc}/index").status_code == 200
    library = c.get("/api/workspace").get_json()["documents"]
    assert library[0]["pages"] == 16 and library[0]["unreadable"] == []
    assert library[0]["topics"][0]["name"] == "Spring energy"
    assert "spring" in build(c, doc)["prompt"]
    assert "section 16" in c.get(f"/api/documents/{doc}/source/16").get_json()["text"]


def test_upload_preview_and_parallel_evidence_order(app):
    c = app.test_client()
    pdf = make_pdf(48)
    response = c.post("/api/documents", data={"file": (io.BytesIO(pdf), "energy.pdf")})
    doc = response.get_json()["material"]
    assert not doc["topics"]
    assert [p["page"] for p in doc["preview"]] == [1, 25, 48]
    assert all(PHRASE in p["quote"] for p in doc["preview"])
    both = Barrier(2, timeout=5)

    def parallel(provider, instruction, data, *args):
        if "Identify 1 to 7" in instruction:
            both.wait()
        return model(provider, instruction, data, *args)

    app.extensions["vidya_sentinel"].transport = parallel
    url = f"/api/documents/{doc['id']}/index"
    topics = c.post(url).get_json()["topics"]
    assert [r["page"] for r in topics[0]["evidence"]] == [1, 25]
    assert c.post(url).get_json()["topics"] == topics
    assert add(c, pdf=pdf) == doc["id"]


def test_background_index_can_be_rejoined_and_cannot_overwrite_changes(app):
    c = app.test_client()
    doc = add(c, pdf=make_pdf(3, middle_gap=True))
    base = f"/api/documents/{doc}"
    started, resume = Event(), Event()

    def slow(provider, instruction, data, *args):
        if "Identify 1 to 7" in instruction:
            started.set()
            assert resume.wait(8)
        return model(provider, instruction, data, *args)

    app.extensions["vidya_sentinel"].transport = slow
    other = app.test_client()
    other.set_cookie(COOKIE, c.get_cookie(COOKIE).value)
    with ThreadPoolExecutor(max_workers=1) as pool:
        job = pool.submit(other.post, base + "/index")
        try:
            assert started.wait(5)
            assert c.get("/api/workspace").get_json()["documents"][0]["indexing"]
            assert c.post(base + "/index").status_code == 202
            assert c.get(base + "/index").get_json()["pending"]
            assert add(c, sample=True) != doc
            assert c.put(base + "/source/2", json={"transcription": PHRASE}).status_code == 200
        finally:
            resume.set()
        assert job.result().status_code == 409
    assert c.get(base + "/index").get_json()["topics"] == []
    assert c.post(base + "/index").get_json()["topics"]


def test_reuse_only_verified_explanations_for_same_learner_and_context(app):
    calls = []

    def track(provider, instruction, data, *args):
        if "Answer the learner" in instruction:
            calls.append(data["language"])
        return model(provider, instruction, data, *args)

    app.extensions["vidya_sentinel"].transport = track
    c = app.test_client()
    doc = add(c, sample=True)
    first = action(c, doc, "learn", topic="t1").get_json()
    assert first["covered"] and first["evidence"]
    assert action(c, doc, "learn", topic="t1").get_json() == first
    assert len(calls) == 1
    assert action(c, doc, "learn", topic="t1", again=True).status_code == 200
    assert action(c, doc, "learn", topic="t1", language="hi").status_code == 200
    other = app.test_client()
    assert action(other, add(other, sample=True), "learn", topic="t1").status_code == 200
    assert len(calls) == 4
    q = build(c, doc)
    assert action(c, doc, "grade", question=q["id"], answer="partial answer").status_code == 200
    assert action(c, doc, "learn", topic="t1").status_code == 200
    assert len(calls) == 5


def test_revision_sheet_uses_only_completed_questions_and_owned_material(app):
    c = app.test_client()
    doc = add(c, sample=True)
    url = f"/api/documents/{doc}/revision-sheet"
    question = build(c, doc)
    assert app.test_client().get(url).status_code == 404
    practice = c.get(url).get_data(as_text=True)
    assert "Explain this concept in your own words" in practice and LIGHT not in practice
    expected = "The energy supply allows the process to proceed."
    key = c.get(url + "?view=key").get_data(as_text=True)
    assert LIGHT in key and expected not in key
    assert action(c, doc, "grade", question=question["id"], answer="correct paraphrase").status_code == 200
    practice = c.get(url).get_data(as_text=True)
    assert question["prompt"] in practice and expected not in practice
    key = c.get(url + "?view=key")
    assert expected in key.get_data(as_text=True) and key.headers["Cache-Control"] == "no-store"
    assert c.get(url + "?view=other").status_code == 400
    assert c.delete(f"/api/documents/{doc}").status_code == 200
    assert c.get(url).status_code == 404


def test_j03_chat_refusal_and_followup(app):
    c = app.test_client()
    doc = add(c, sample=True)
    supported = action(c, doc, "chat", message="How do leaves make their own food?").get_json()
    assert supported["covered"] and supported["evidence"]
    unsupported = action(c, doc, "chat", message="How many moons does Jupiter have?").get_json()
    assert unsupported["answer"] == "This isn't covered in your study material. Upload additional relevant material if you would like to explore this topic."
    assert unsupported["evidence"] == []
    assert [row["user"] for row in c.get(f"/api/documents/{doc}/history").get_json()["chat"]] == [
        "How do leaves make their own food?", "How many moons does Jupiter have?"]


def test_j04_languages_keep_same_topics_and_history(app):
    c = app.test_client()
    doc = add(c, sample=True)
    for lang, sample_word in [("en", "light"), ("hi", "शर्करा"), ("gu", "ખાંડ")]:
        assert c.put("/api/preferences", json={"language": lang, "difficulty":"Adaptive", "speech": True}).status_code == 200
        q = build(c, doc)
        assert q["language"] == lang and q["topic"] == "t1"
        assert sample_word in q["prompt"]
        result = action(c, doc, "grade", question=q["id"], answer="correct paraphrase").get_json()
        assert sample_word in result["explanation"]
        assert result["evidence"][0]["quote"] == LIGHT
    assert len(c.get("/api/workspace").get_json()["attempts"]) == 3


def test_photo_and_blank_pdf_coverage(app):
    c = app.test_client()
    doc = add(c, pdf=make_pdf(3, middle_gap=True))
    rows = c.get("/api/workspace").get_json()["documents"]
    assert rows[0]["unreadable"] == [2]
    result = c.post(f"/api/documents/{doc}/ocr/2").get_json()
    assert result["uncertain"]
    assert c.get(f"/api/documents/{doc}/source/2").get_json()["text"] == ""
    assert c.put(f"/api/documents/{doc}/source/2", json={"transcription": result["transcription"]}).status_code == 200
    assert c.get(f"/api/documents/{doc}/source/2").get_json()["method"] == "reviewed"
    pages, images = extract(make_pdf(2, empty=True), ".pdf")
    assert all(not p["text"] for p in pages) and list(images) == [1, 2]
    image = io.BytesIO()
    Image.new("RGB", (400, 150), "white").save(image, "PNG")
    response = c.post("/api/documents", data={"file": (io.BytesIO(image.getvalue()), "notes.png")})
    assert response.status_code == 201


def test_scan_beyond_page_twelve_and_recovery(app):
    c = app.test_client()
    pdf = make_pdf(14, empty=True)
    doc = add(c, pdf=pdf)
    base = f"/api/documents/{doc}"
    assert c.get(base + "/image/14").mimetype == "image/jpeg"
    draft = c.post(base + "/ocr/14").get_json()
    assert draft["uncertain"] and not draft["reliable"]
    assert c.get(base + "/source/14").get_json()["text"] == ""
    assert c.put(base + "/source/14", json={"transcription": PHRASE}).status_code == 200
    # Simulate a document imported before every page had a preview.
    with app.extensions["vidya_store"].connect() as db:
        db.execute("DELETE FROM scan WHERE doc=? AND page=14", (doc,))
    assert not c.get(base + "/source/14").get_json()["scanned"]
    assert add(c, pdf=pdf) == doc
    restored = c.get(base + "/source/14").get_json()
    assert restored["scanned"] and restored["text"] == PHRASE
    topics = c.post(base + "/index").get_json()["topics"]
    assert topics[0]["evidence"][0]["page"] == 14


def test_speech_recording_limits_and_language(app, monkeypatch):
    c = app.test_client()
    prefs = {"language": "hi", "difficulty": "Adaptive", "speech": True}
    assert c.put("/api/preferences", json=prefs).status_code == 200
    audio = b"\x04\x01" * 16000

    def send(data=audio):
        return c.post("/api/dictate", content_type="audio/pcm", data=data)

    assert send().status_code == 503
    app.extensions["vidya_sentinel"].speech_provider = FALLBACK
    assert c.post("/api/dictate", json={}).status_code == 400
    for invalid in [b"", audio[:1000], audio[:-1], audio * 121]:
        assert send(invalid).status_code == 400

    class Transcript:
        def raise_for_status(self):
            pass

        def json(self):
            return {"text": "  प्रकाश ऊर्जा देता है।  "}

    def transcribe(url, *, files, data, **kwargs):
        assert files["file"][1].startswith(b"RIFF") and files["file"][1].endswith(audio)
        assert data["language"] == "hi"
        return Transcript()

    monkeypatch.setattr("vidya.sentinel.requests.post", transcribe)
    assert send().get_json()["text"] == "प्रकाश ऊर्जा देता है।"
    assert c.put("/api/preferences", json={**prefs, "speech": False}).status_code == 200
    assert send().status_code == 400


def test_invalid_materials():
    for data, suffix in [(b"", ".pdf"), (b"%PDF-corrupted", ".pdf"), (b" ", ".txt"), (b"\xff", ".txt"),
                         (b"x" * (12 * 1024 * 1024 + 1), ".pdf"), (make_pdf(121), ".pdf")]:
        with pytest.raises(Problem):
            extract(data, suffix)


def test_text_duplicate_delete_and_workspace_isolation(app):
    a, b = app.test_client(), app.test_client()
    doc = add(a)
    assert add(a) == doc
    assert add(b) != doc
    assert a.get(f"/api/documents/{doc}/source/1").get_json()["text"] == NOTES
    assert b.get(f"/api/documents/{doc}/source/1").status_code == 404
    assert b.delete(f"/api/documents/{doc}").status_code == 200
    assert a.get(f"/api/documents/{doc}/source/1").status_code == 200
    assert a.put("/api/preferences", headers={"Origin": "https://outside.invalid"}, json={}).status_code == 403
    assert a.delete(f"/api/documents/{doc}").status_code == 200
    assert a.get(f"/api/documents/{doc}/source/1").status_code == 404
    assert not a.get("/api/workspace").get_json()["documents"]


def test_abstention_is_not_a_zero(app):
    c = app.test_client()
    doc = add(c, sample=True)
    q = build(c, doc)
    result = action(c, doc, "grade", question=q["id"], answer="ambiguous").get_json()
    assert result["abstained"] and "score" not in result
    assert c.get("/api/workspace").get_json()["attempts"] == []


def test_review_rejects_candidate_and_preserves_retry(tmp_path):
    history = []

    def unreliable(provider, system, data, *rest):
        if "Independently verify" in system:
            history.append(data["task"])
            return '{"supported":false,"reason":"The claim is not entailed."}', 10, 10
        return model(provider, system, data, *rest)

    c = create_app({"TESTING": True, "VIDYA_DB": tmp_path / "failure.sqlite"},
                   providers=[PROVIDER], transport=unreliable).test_client()
    doc = add(c, sample=True)
    request_id = uuid4().hex
    response = action(c, doc, "chat", message="What does light do?", key=request_id)
    assert response.status_code == 422
    assert history == ["reply", "reply"]
    assert c.get(f"/api/documents/{doc}/history").get_json()["chat"] == []
    assert action(c, doc, "chat", message="Different input", key=request_id).status_code == 409


@pytest.mark.parametrize("failure", [CallFailure("HTTP 429", True, 10), CallFailure("HTTP 503", True),
                                     CallFailure("network or timeout", True), CallFailure("provider budget")])
def test_bounded_routing_fallback(tmp_path, failure, monkeypatch):
    monkeypatch.setattr("vidya.sentinel.time.sleep", lambda _: None)
    calls = []

    def transport(provider, *args):
        calls.append(provider.service)
        if provider == PROVIDER:
            raise failure
        return '{"covered":false,"answer":"Unavailable in source","evidence":[]}', 20, 10

    sentinel = Sentinel(Store(tmp_path / "sentinel.sqlite"), [PROVIDER, FALLBACK], transport)
    assert sentinel.call("fixture", "rules", {}, Reply).covered is False
    assert calls[-1] == "Groq" and 2 <= len(calls) <= 3
    calls.clear()
    with pytest.raises(Problem):
        sentinel.call("fixture", "vision", {}, Reply, image=b"image")
    assert "Groq" not in calls


def test_invalid_json_repaired_once(tmp_path):
    calls = []

    def transport(provider, rules, *_):
        calls.append(rules)
        return ("broken" if len(calls) == 1 else '{"covered":false,"answer":"No","evidence":[]}'), 20, 10

    sentinel = Sentinel(Store(tmp_path / "routing.sqlite"), [PROVIDER], transport)
    assert sentinel.call("fixture", "rules", {}, Reply).covered is False
    assert len(calls) == 2 and "prior response was invalid" in calls[-1]


def test_missing_provider_preserves_document(tmp_path):
    c = create_app({"TESTING": True, "VIDYA_DB": tmp_path / "offline.sqlite"}, providers=[]).test_client()
    doc = add(c)
    assert c.post(f"/api/documents/{doc}/index").status_code == 503
    assert c.get(f"/api/documents/{doc}/source/1").get_json()["text"] == NOTES


def test_quote_page_validation_and_rubric_ceiling():
    p = passages([{"text": NOTES, "method": "text"}])
    assert verified([{"id": "p1-1", "quote": PHRASE, "page": 99}], p)[0]["page"] == 1
    with pytest.raises(EvidenceIssue):
        verified([{"id": "p2-1", "quote": PHRASE}], p)
    with pytest.raises(EvidenceIssue):
        verified([{"id": "p1-1", "quote": "A spring creates free energy."}], p)
    result = {"abstain":False, "marks":[{"points":7,"index":0}], "evidence":[]}
    with pytest.raises(EvidenceIssue):
        verify_result("grade", result, p, [{"points":6}])
    with pytest.raises(ValidationError):
        Grade.model_validate({"abstain":"true"})


def test_retrieval_and_mastery_controlled_clock():
    readings = passages([{"text": "irrelevant chapter", "method":"text"} for _ in range(14)] + [{"text":NOTES,"method":"text"}])
    assert retrieve(readings, "elastic spring", limit=1)[0]["page"] == 15
    start = datetime(2026, 12, 12, 12, tzinfo=UTC)

    def entry(n, score, day, mode="practice", assisted=False):
        return {"question":n, "score":score, "date":(start + timedelta(days=day)).isoformat(), "mode":mode, "assisted":assisted}

    assert profile([])["state"] == "Not assessed"
    wrong = [entry("a", 0, 0), entry("b", 1, 0)]
    assert profile(wrong)["state"] == "Weak"
    assert profile(wrong + [entry("c", 10, 1, assisted=True)])["state"] == "Weak"
    assert difficulty(wrong) == "Foundation"
    history = [entry(1, 8, 0), entry(2, 9, 1, "revision"), entry(3, 10, 4, "revision")]
    assert profile(history)["interval"] == 7
    assert profile(history)["due"] == (start + timedelta(days=11)).isoformat()
    assert profile(history + [entry(4, 3, 5)])["interval"] == 1
    assert difficulty(history) == "Advanced"
    assert profile(history + [entry(4, 10, 6, "transfer")])["state"] == "Mastered"
    assert SAMPLE.stat().st_size > 0


def test_translation_keeps_question_id_and_original_rubric(app):
    c = app.test_client()
    doc = add(c, sample=True)
    q = build(c, doc)
    assert c.put("/api/preferences", json={"language":"gu","speech":True,"difficulty":"Adaptive"}).status_code == 200
    translated = c.post(f"/api/documents/{doc}/question/{q['id']}/translate").get_json()
    assert translated["id"] == q["id"] and translated["language"] == "gu"
    assert "ખાંડ" in translated["prompt"] and translated["evidence"] == q["evidence"]
    assert "rubric" not in translated
    assert c.get(f"/api/documents/{doc}/history").get_json()["question"] == translated
    assert action(c, doc, "grade", question=q["id"], answer="correct paraphrase").get_json()["score"] == 10


def test_attempt_transaction_and_retry_after_write_failure(app):
    c = app.test_client()
    doc = add(c, sample=True)
    q = build(c, doc)
    store = app.extensions["vidya_store"]
    with store.connect() as db:
        db.execute("CREATE TRIGGER fail_attempt BEFORE INSERT ON attempt "
                   "BEGIN SELECT RAISE(ABORT, 'test write interruption'); END")
    payload = {"key": uuid4().hex, "question": q["id"], "answer": "correct paraphrase"}
    assert action(c, doc, "grade", **payload).status_code == 503
    assert c.get("/api/workspace").get_json()["attempts"] == []
    with store.connect() as db:
        saved = db.execute("SELECT input,output FROM operation WHERE id=?", (payload["key"],)).fetchone()
        assert json.loads(saved[0])["answer"] == payload["answer"] and saved[1] is None
        db.execute("DROP TRIGGER fail_attempt")
    assert action(c, doc, "grade", **payload).get_json()["score"] == 10
    assert len(c.get("/api/workspace").get_json()["attempts"]) == 1


def test_concurrent_duplicate_submission(app):
    first = app.test_client()
    doc = add(first, sample=True)
    q = build(first, doc)
    cookie = first.get_cookie(COOKIE).value
    payload = {"key": uuid4().hex, "question": q["id"], "answer": "correct paraphrase"}

    def submit():
        duplicate = app.test_client()
        duplicate.set_cookie(COOKIE, cookie)
        return action(duplicate, doc, "grade", **payload).get_json()

    with ThreadPoolExecutor(max_workers=2) as pool:
        a, b = pool.submit(submit), pool.submit(submit)
        assert a.result() == b.result()
    assert len(first.get("/api/workspace").get_json()["attempts"]) == 1


def test_forged_model_quote_causes_no_score(tmp_path):
    def fabricated(provider, instruction, data, *rest):
        raw, *usage = model(provider, instruction, data, *rest)
        if "Grade by meaning" in instruction:
            grade = json.loads(raw)
            grade["evidence"] = [{"id":"p1-1", "quote":"Plants use sound waves to create carbon dioxide."}]
            raw = json.dumps(grade)
        return raw, *usage

    c = create_app({"TESTING":True, "VIDYA_DB":tmp_path / "invalid.sqlite"},
                   providers=[PROVIDER], transport=fabricated).test_client()
    doc = add(c, sample=True)
    q = build(c, doc)
    assert action(c, doc, "grade", question=q["id"], answer="correct paraphrase").status_code == 422
    assert c.get("/api/workspace").get_json()["attempts"] == []


def test_all_providers_unavailable(tmp_path):
    def exhausted(*_):
        raise CallFailure("provider budget")
    sentinel = Sentinel(Store(tmp_path / "offline.sqlite"), [PROVIDER, FALLBACK], exhausted)
    with pytest.raises(Problem, match="Your work is saved"):
        sentinel.call("test", "rules", {}, Reply)
    with sentinel.store.connect() as db:
        assert db.execute("SELECT COUNT(*) FROM usage WHERE outcome='provider budget'").fetchone()[0] == 2


def test_index_resumes_after_the_last_verified_batch(tmp_path):
    started = []
    interrupted = [True]
    reviewing_first = Event()

    def transport(provider, instruction, data, *rest):
        if "Independently verify" in instruction and data["source"][0]["id"] == "p1-1":
            reviewing_first.set()
        if "Identify 1 to 7" in instruction:
            first = data["source"][0]["id"]
            started.append(first)
            if first == "p25-1" and interrupted[0]:
                assert reviewing_first.wait(5)
                raise CallFailure("provider budget")
        return model(provider, instruction, data, *rest)

    c = create_app({"TESTING":True, "VIDYA_DB":tmp_path / "checkpoint.sqlite"},
                   providers=[PROVIDER], transport=transport).test_client()
    doc = add(c, pdf=make_pdf(28))
    assert c.post(f"/api/documents/{doc}/index").status_code == 503
    store = c.application.extensions["vidya_store"]
    with store.connect() as db:
        checkpoint = json.loads(db.execute("SELECT input FROM operation WHERE kind='index'").fetchone()[0])
        assert checkpoint["offset"] == 24
    interrupted[0] = False
    sentinel = c.application.extensions["vidya_sentinel"]
    sentinel.health.clear()
    assert c.post(f"/api/documents/{doc}/index").status_code == 200
    assert sorted(started[:2]) == ["p1-1", "p25-1"] and started[2:] == ["p25-1"]
    with store.connect() as db:
        assert db.execute("SELECT COUNT(*) FROM operation WHERE kind='index'").fetchone()[0] == 0
