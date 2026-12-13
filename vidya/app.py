"""Vidya's HTTP boundary and persistent learning workflow."""
import json
import os
import re
import sqlite3
import threading
import uuid
from collections import Counter
from contextlib import contextmanager
from pathlib import Path

from dotenv import load_dotenv
from flask import Flask, g, jsonify, render_template, request
from werkzeug.exceptions import HTTPException

from .accounts import GUEST_COOKIE as COOKIE
from .accounts import identify, install_accounts
from .learning import LANGUAGES, Tutor
from .mastery import difficulty, profile, utcnow
from .materials import (
    MAX_BYTES,
    MAX_CHARS,
    SAMPLE,
    Problem,
    extract,
    fingerprint,
    normalize,
    passages,
)
from .sentinel import Sentinel
from .store import Store, encode

ROOT = Path(__file__).resolve().parents[1]
KEY = re.compile(r"[A-Za-z0-9_-]{16,80}")
DEFAULTS = {"language": "en", "difficulty": "Adaptive", "speech": True}
DIFFICULTIES = ("Adaptive", "Foundation", "Intermediate", "Advanced")


def text_field(data, name, size, default=None):
    value = data.get(name, default)
    if not isinstance(value, str) or not value.strip() or len(value) > size:
        raise Problem(f"Enter a value for {name} (up to {size:,} characters).")
    return value.strip()


def metadata(doc):
    unreadable = [i for i, p in enumerate(doc["pages"], 1) if not p["text"]]
    preview = []
    if not doc["topics"]:
        readable = [(i, p) for i, p in enumerate(doc["pages"], 1) if p["text"]]
        if readable:
            for index in sorted({0, len(readable) // 2, len(readable) - 1}):
                number, page = readable[index]
                text = normalize(page["text"][:480])
                quote = text if len(text) <= 240 else text[:240].rsplit(" ", 1)[0]
                preview.append({"page": number, "quote": quote, "more": len(quote) < len(text)})
    return {"id": doc["id"], "title": doc["title"], "pages": len(doc["pages"]), "unreadable": unreadable,
            "preview": preview, "topics": doc["topics"], "created": doc["created"], "sample": doc["hash"] == SAMPLE_HASH}


def public_question(q, language=None):
    variant = q.get("translations", {}).get(language)
    if variant:
        q = {**q, "prompt": variant["prompt"], "language": language}
    return {k: q[k] for k in ("id", "topic", "prompt", "kind", "language", "difficulty", "mode", "evidence")} | {"maxMarks": 10}


def sample_index(pages):
    chunks = passages(pages)
    result = []
    for i, page in enumerate(pages, 1):
        ref = next(c for c in chunks if c["page"] == i)
        lines = [line.strip() for line in page["text"].splitlines() if line.strip()]
        result.append({"id": f"t{i}", "name": lines[0], "description": lines[1],
                       "evidence": [{"id": ref["id"], "page": i, "quote": normalize(lines[1]), "method": "pdf"}]})
    return result


# Only the public, bundled sample is shared. Learner uploads stay in their workspace.
SAMPLE_DATA = SAMPLE.read_bytes() if SAMPLE.exists() else b""
SAMPLE_HASH = fingerprint(SAMPLE_DATA) if SAMPLE_DATA else ""
SAMPLE_PAGES = extract(SAMPLE_DATA, ".pdf")[0] if SAMPLE_DATA else []
SAMPLE_TOPICS = sample_index(SAMPLE_PAGES)


def create_app(config=None, *, providers=None, transport=None):
    load_dotenv(ROOT / ".env")
    app = Flask(__name__, template_folder=str(ROOT / "templates"), static_folder=str(ROOT / "static"))
    app.config.update(MAX_CONTENT_LENGTH=MAX_BYTES + 65536, MAX_FORM_MEMORY_SIZE=MAX_CHARS * 4 + 65536,
                      MAX_FORM_PARTS=12, VIDYA_DB=os.getenv("VIDYA_DB", str(ROOT / "data" / "vidya.sqlite3")),
                      VIDYA_ORIGIN=os.getenv("VIDYA_ORIGIN", "").rstrip("/"),
                      VIDYA_SECURE_COOKIE=os.getenv("VIDYA_SECURE_COOKIE", "").lower() == "true")
    if config:
        app.config.update(config)
    store = Store(app.config["VIDYA_DB"])
    index_guard = threading.Lock()
    indexing = set()

    @contextmanager
    def index_job(doc):
        # Network waits must not block uploads or study actions in the whole workspace.
        key = (g.workspace, doc)
        with index_guard:
            started = key not in indexing
            if started:
                indexing.add(key)
        try:
            yield started
        finally:
            if started:
                with index_guard:
                    indexing.remove(key)
    ai = Sentinel(store, providers, **({"transport": transport} if transport else {}))
    app.extensions.update(vidya_store=store, vidya_sentinel=ai)
    install_accounts(app, store)

    @app.before_request
    def session():
        if not request.path.startswith("/api/") and request.endpoint != "account_page":
            return
        if request.method != "GET":
            origin = request.headers.get("Origin")
            allowed = app.config["VIDYA_ORIGIN"] or request.host_url.rstrip("/")
            if request.headers.get("Sec-Fetch-Site") == "cross-site" or (origin and origin != allowed):
                raise Problem("Open Vidya directly to make changes.", 403)
        identify(store, DEFAULTS)
        if request.headers.get("X-Vidya-Scope", g.scope) != g.scope:
            return jsonify(error="Your workspace changed. Reload this page to continue.", scopeChanged=True), 409

    @app.after_request
    def headers(response):
        if getattr(g, "new_cookie", None):
            response.set_cookie(COOKIE, g.new_cookie, max_age=365 * 86400, httponly=True,
                                secure=app.config["VIDYA_SECURE_COOKIE"], samesite="Lax")
        response.headers["Content-Security-Policy"] = "default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self'; connect-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'; form-action 'self'"
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "same-origin"
        if request.path.startswith("/api/") or request.endpoint == "account_page":
            response.headers["Cache-Control"] = "no-store"
        return response

    @app.errorhandler(Problem)
    def client_error(error):
        return jsonify(error=str(error)), error.status

    @app.errorhandler(HTTPException)
    def http_error(error):
        message = "Choose a file smaller than 12 MB." if error.code == 413 else "The requested operation could not be completed."
        return jsonify(error=message), error.code

    @app.errorhandler(sqlite3.Error)
    def write_error(error):
        app.logger.warning("Workspace database operation failed (%s)", type(error).__name__)
        return jsonify(error="Vidya could not save this change. Keep this page open and try again."), 503

    @app.get("/")
    def home():
        return render_template("index.html")

    def document(doc):
        result = store.document(g.workspace, doc)
        if not result:
            raise Problem("This material could not be found in your library.", 404)
        return result

    @app.get("/api/documents/<doc>/revision-sheet")
    def revision_sheet(doc):
        material = document(doc)
        view = request.args.get("view", "practice")
        if view not in ("practice", "key"):
            raise Problem("Choose a practice sheet or an answer key.")
        language = g.prefs["language"]
        items = []
        with store.connect() as db:
            for topic in material["topics"]:
                # Only completed questions may contribute a worked answer to the sheet.
                row = db.execute(
                    "SELECT q.body FROM attempt a JOIN question q ON "
                    "(q.workspace,q.doc,q.id)=(a.workspace,a.doc,a.question) "
                    "WHERE a.workspace=? AND a.doc=? AND a.topic=? "
                    "ORDER BY a.created DESC,a.rowid DESC LIMIT 1",
                    (g.workspace, doc, topic["id"]),
                ).fetchone()
                item = {"name": topic["name"], "answer": topic["description"], "evidence": topic["evidence"]}
                if row:
                    question = json.loads(row["body"])
                    variant = question.get("translations", {}).get(language, {})
                    item.update(prompt=variant.get("prompt", question["prompt"]),
                                answer=variant.get("explanation", question["expected"]), evidence=question["evidence"])
                items.append(item)
        return render_template("revision-sheet.html", title=material["title"], language=language,
                               items=items, view=view)

    @app.get("/api/workspace")
    def workspace():
        with index_guard:
            running = {doc for owner, doc in indexing if owner == g.workspace}
        with store.connect() as db:
            records = db.execute("SELECT id,title,hash,pages,topics,created FROM document WHERE workspace=? ORDER BY created DESC, rowid DESC",
                                 (g.workspace,)).fetchall()
        docs = [metadata({**dict(row), "pages": json.loads(row["pages"]), "topics": json.loads(row["topics"])}) for row in records]
        attempts = store.attempts(g.workspace)
        for doc in docs:
            doc["indexing"] = doc["id"] in running and not doc["topics"]
            for topic in doc["topics"]:
                history = [a for a in attempts if a["doc"] == doc["id"] and a["topic"] == topic["id"]]
                topic["profile"] = profile(history)
                diagnoses = Counter(normalize(a["misconception"]["reasoning"]).casefold() for a in history if a.get("misconception"))
                topic["recurring"] = [reason for reason, count in diagnoses.items() if count >= 2]
        return jsonify(documents=docs, attempts=attempts, preferences=g.prefs, user=g.user, scope=g.scope,
                       modelReady=any(p.role in ("primary", "fallback") for p in ai.providers),
                       visionReady=any(p.vision for p in ai.providers), speechReady=bool(ai.speech_provider))

    @app.post("/api/dictate")
    def dictate():
        if not g.prefs["speech"] or request.mimetype != "audio/pcm":
            raise Problem("Enable dictation and record your answer in the study room.")
        samples = request.stream.read(120 * 32000 + 1)
        return jsonify(text=ai.transcribe_audio(g.workspace, samples, g.prefs["language"]))

    @app.put("/api/preferences")
    def preferences():
        data = request.get_json()
        if (not isinstance(data, dict) or data.get("language") not in tuple(LANGUAGES)
                or data.get("difficulty") not in DIFFICULTIES or type(data.get("speech")) is not bool):
            raise Problem("Choose a supported language, difficulty and speech preference.")
        prefs = {key: data[key] for key in DEFAULTS}
        with store.connect() as db:
            db.execute("UPDATE workspace SET prefs=? WHERE id=?", (encode(prefs), g.workspace))
        return jsonify(prefs)

    @app.delete("/api/workspace")
    def reset():
        with store.lock(g.workspace), store.connect() as db:
            db.execute("UPDATE usage SET workspace=? WHERE workspace=?", ("deleted", g.workspace))
            if g.user:
                db.execute("DELETE FROM document WHERE workspace=?", (g.workspace,))
                db.execute("UPDATE workspace SET prefs='{}' WHERE id=?", (g.workspace,))
                return jsonify(deleted=True)
            db.execute("DELETE FROM workspace WHERE id=?", (g.workspace,))
        response = jsonify(deleted=True)
        g.new_cookie = None
        response.delete_cookie(COOKIE)
        return response

    @app.post("/api/documents")
    def upload():
        file = request.files.get("file")
        if request.form.get("sample") == "true":
            data, suffix, title = SAMPLE_DATA, ".pdf", "Light & Leaves"
        elif file and file.filename:
            filename = file.filename.replace("\\", "/").rsplit("/", 1)[-1]
            title = (request.form.get("title") or Path(filename).stem).strip()[:120] or "Study material"
            data, suffix = file.stream.read(MAX_BYTES + 1), Path(filename).suffix.lower()
        else:
            title = (request.form.get("title", "").strip() or "Untitled study notes")[:120]
            data = text_field(request.form, "notes", MAX_CHARS).encode()
            suffix = ".txt"
        digest = fingerprint(data)
        with store.lock(g.workspace), store.connect() as db:
            existing = db.execute("SELECT id,pages FROM document WHERE workspace=? AND hash=?", (g.workspace, digest)).fetchone()
            if existing:
                if suffix == ".pdf" and digest != SAMPLE_HASH:
                    # An older library may only have previews for its first twelve scans.
                    scans_needed = {i for i, page in enumerate(json.loads(existing["pages"]), 1)
                                    if page["method"] in ("unreadable", "reviewed")}
                    saved = db.execute("SELECT page FROM scan WHERE workspace=? AND doc=?",
                                       (g.workspace, existing["id"]))
                    scans_needed.difference_update(row["page"] for row in saved)
                    if scans_needed:
                        _, recovered = extract(data, suffix)
                        db.executemany("INSERT OR IGNORE INTO scan VALUES(?,?,?,?)",
                                       [(g.workspace, existing["id"], n, recovered[n])
                                        for n in scans_needed if n in recovered])
                return jsonify(id=existing["id"], duplicate=True)
            count = db.execute("SELECT COUNT(*) FROM document WHERE workspace=?", (g.workspace,)).fetchone()[0]
            if count >= 20:
                raise Problem("Your library can hold up to 20 materials. Remove one to add another.", 409)
            pages, scans = (SAMPLE_PAGES, {}) if digest == SAMPLE_HASH else extract(data, suffix)
            doc = uuid.uuid4().hex
            topics = SAMPLE_TOPICS if digest == SAMPLE_HASH else []
            db.execute("INSERT INTO document(workspace,id,hash,title,pages,topics) VALUES(?,?,?,?,?,?)",
                       (g.workspace, doc, digest, title, encode(pages), encode(topics)))
            db.executemany("INSERT INTO scan VALUES(?,?,?,?)",
                           [(g.workspace, doc, page, image) for page, image in scans.items()])
            created = db.execute("SELECT created FROM document WHERE workspace=? AND id=?", (g.workspace, doc)).fetchone()[0]
        material = metadata(dict(id=doc, hash=digest, title=title, pages=pages, topics=topics, created=created))
        return jsonify(id=doc, duplicate=False, material=material), 201

    @app.delete("/api/documents/<doc>")
    def remove(doc):
        with store.lock(g.workspace), store.connect() as db:
            db.execute("DELETE FROM document WHERE workspace=? AND id=?", (g.workspace, doc))
        return jsonify(deleted=True)

    @app.get("/api/documents/<doc>/source/<int:page>")
    def source(doc, page):
        material = document(doc)
        if not 1 <= page <= len(material["pages"]):
            raise Problem("That source page could not be found.", 404)
        record = material["pages"][page - 1]
        with store.connect() as db:
            has_image = db.execute("SELECT 1 FROM scan WHERE workspace=? AND doc=? AND page=?",
                                   (g.workspace, doc, page)).fetchone() is not None
        return jsonify(title=material["title"], page=page, count=len(material["pages"]),
                       scanned=has_image, **record)

    @app.get("/api/documents/<doc>/image/<int:page>")
    def image(doc, page):
        with store.connect() as db:
            row = db.execute("SELECT bytes FROM scan WHERE workspace=? AND doc=? AND page=?",
                             (g.workspace, doc, page)).fetchone()
        if not row:
            raise Problem("This source image is unavailable.", 404)
        return app.response_class(row["bytes"], mimetype="image/jpeg")

    @app.get("/api/documents/<doc>/index")
    def index_status(doc):
        with index_guard:
            if (g.workspace, doc) in indexing:
                return jsonify(pending=True), 202
        return jsonify(topics=document(doc)["topics"])

    @app.post("/api/documents/<doc>/index")
    def index(doc):
        with index_job(doc) as started:
            if not started:
                return jsonify(pending=True), 202
            material = document(doc)
            if material["topics"]:
                return jsonify(topics=material["topics"])
            if not any(p["text"] for p in material["pages"]):
                raise Problem("Review or transcribe at least one page before finding topics.")
            checkpoint_id = "$index"
            with store.connect() as db:
                checkpoint = db.execute("SELECT input FROM operation WHERE workspace=? AND doc=? AND id=?",
                                        (g.workspace, doc, checkpoint_id)).fetchone()

            @contextmanager
            def unchanged_source():
                with store.connect() as db:
                    db.execute("BEGIN IMMEDIATE")
                    current = db.execute("SELECT pages FROM document WHERE workspace=? AND id=?",
                                         (g.workspace, doc)).fetchone()
                    if not current or json.loads(current["pages"]) != material["pages"]:
                        raise Problem("The source changed. Reopen it to find topics from the latest version.", 409)
                    yield db

            def save(batch):
                with unchanged_source() as db:
                    db.execute(
                        "INSERT INTO operation(workspace,doc,id,kind,input) VALUES(?,?,?,?,?) "
                        "ON CONFLICT(workspace,doc,id) DO UPDATE SET input=excluded.input",
                        (g.workspace, doc, checkpoint_id, "index", encode(batch)),
                    )

            topics = Tutor(ai, g.workspace, seconds=210).index(
                material["pages"], json.loads(checkpoint["input"]) if checkpoint else None, save,
            )
            with unchanged_source() as db:
                db.execute("UPDATE document SET topics=? WHERE workspace=? AND id=?", (encode(topics), g.workspace, doc))
                db.execute("DELETE FROM operation WHERE workspace=? AND doc=? AND id=?",
                           (g.workspace, doc, checkpoint_id))
            return jsonify(topics=topics)

    @app.post("/api/documents/<doc>/ocr/<int:page>")
    def ocr(doc, page):
        with store.lock(g.workspace):
            document(doc)
            with store.connect() as db:
                row = db.execute("SELECT bytes FROM scan WHERE workspace=? AND doc=? AND page=?", (g.workspace, doc, page)).fetchone()
            if not row:
                raise Problem("No image is available for this page. You can enter a transcription instead.", 404)
            return jsonify(Tutor(ai, g.workspace).transcribe(row["bytes"]))

    @app.put("/api/documents/<doc>/source/<int:page>")
    def correct(doc, page):
        data = request.get_json()
        if not isinstance(data, dict):
            raise Problem("Enter a transcription.")
        corrected = text_field(data, "transcription", 18000)
        with store.lock(g.workspace):
            material = document(doc)
            pages = material["pages"]
            if not 1 <= page <= len(pages) or pages[page - 1]["method"] not in ("image", "unreadable", "reviewed"):
                raise Problem("Only scanned or unreadable pages can be corrected.")
            pages[page - 1] = {"text": corrected, "method": "reviewed"}
            if sum(len(p["text"]) for p in pages) > MAX_CHARS:
                raise Problem("The correction would exceed the material's text limit.")
            with store.connect() as db:
                if db.execute("SELECT 1 FROM question WHERE workspace=? AND doc=? LIMIT 1", (g.workspace, doc)).fetchone():
                    raise Problem("This material has recorded questions. Upload the corrected notes as a new material to preserve existing evidence.", 409)
                db.execute("UPDATE document SET pages=?,topics='[]' WHERE workspace=? AND id=?",
                           (encode(pages), g.workspace, doc))
                db.execute("DELETE FROM operation WHERE workspace=? AND doc=?", (g.workspace, doc))
        return jsonify(corrected=True)

    def get_question(doc, key):
        with store.connect() as db:
            row = db.execute("SELECT body,hints,topic FROM question WHERE workspace=? AND doc=? AND id=?",
                             (g.workspace, doc, key)).fetchone()
        if not row:
            raise Problem("Generate a question before submitting an answer.", 404)
        return {**json.loads(row["body"]), "id": key, "hints": row["hints"], "topic": row["topic"]}

    @app.post("/api/documents/<doc>/hint/<key>")
    def hint(doc, key):
        with store.lock(g.workspace):
            question = get_question(doc, key)
            level = min(4, question["hints"] + 1)
            with store.connect() as db:
                db.execute("UPDATE question SET hints=? WHERE workspace=? AND doc=? AND id=?", (level, g.workspace, doc, key))
            localized = question.get("translations", {}).get(g.prefs["language"], {})
            result = {"level": level, "hint": localized.get("hint", question["hint"]) if level == 1 else localized.get(
                "objective", question["objective"]),
                      "evidence": question["evidence"] if level >= 2 else []}
            if level >= 3:
                rubric = question["rubric"]
                result["hint"] = (localized.get("guide", " · ".join(c["skill"] for c in rubric)) if level == 3
                                  else localized.get("explanation", question["expected"]))
            return jsonify(result)

    @app.get("/api/documents/<doc>/history")
    def history(doc):
        document(doc)
        with store.connect() as db:
            chats = db.execute("SELECT input,output FROM operation WHERE workspace=? AND doc=? AND kind='chat' "
                               "AND output IS NOT NULL ORDER BY rowid DESC LIMIT 20", (g.workspace, doc)).fetchall()
            q = db.execute("SELECT id,body FROM question WHERE workspace=? AND doc=? ORDER BY rowid DESC LIMIT 1",
                           (g.workspace, doc)).fetchone()
        return jsonify(chat=[{"user": json.loads(c["input"])["message"], **json.loads(c["output"])} for c in reversed(chats)],
                       question=public_question({"id": q["id"], **json.loads(q["body"])}, g.prefs["language"]) if q else None)

    @app.post("/api/documents/<doc>/question/<key>/translate")
    def translate(doc, key):
        with store.lock(g.workspace):
            question = get_question(doc, key)
            language = g.prefs["language"]
            translations = question.setdefault("translations", {})
            if question["language"] != language and language not in translations:
                translations[language] = Tutor(ai, g.workspace).translate(question, language)
                saved = {k: v for k, v in question.items() if k not in ("id", "hints")}
                with store.connect() as db:
                    db.execute("UPDATE question SET body=? WHERE workspace=? AND doc=? AND id=?",
                               (encode(saved), g.workspace, doc, key))
            return jsonify(public_question(question, language))

    @app.post("/api/documents/<doc>/do/<kind>")
    def operate(doc, kind):
        data = request.get_json()
        if not isinstance(data, dict) or kind not in ("question", "grade", "chat", "learn"):
            raise Problem("Choose a supported study action.")
        key = text_field(data, "key", 80)
        if not KEY.fullmatch(key):
            raise Problem("This request has no valid retry identifier.")
        data["language"] = data.get("language", g.prefs["language"])
        if data["language"] not in tuple(LANGUAGES):
            raise Problem("Choose English, Hindi or Gujarati.")
        with store.lock(g.workspace):
            material = document(doc)
            if not any(page["text"] for page in material["pages"]):
                raise Problem("Provide a readable source before starting a study action.")
            topic = next((t for t in material["topics"] if t["id"] == data.get("topic")), None)
            cache_id = None
            if topic and kind == "learn" and data.get("style", "learn") == "learn":
                cache_id = f"$learn:{topic['id']}:{data['language']}"
            with store.connect() as db:
                existing = db.execute("SELECT * FROM operation WHERE workspace=? AND doc=? AND id=?", (g.workspace, doc, key)).fetchone()
                if existing:
                    if existing["kind"] != kind or json.loads(existing["input"]) != data:
                        raise Problem("The retry differs from the saved request.", 409)
                    if existing["output"] is not None:
                        return jsonify(json.loads(existing["output"]))
                else:
                    if kind == "grade":
                        text_field(data, "answer", 12000)
                    if kind == "chat":
                        text_field(data, "message", 5000)
                    db.execute("INSERT INTO operation(workspace,doc,id,kind,input) VALUES(?,?,?,?,?)",
                               (g.workspace, doc, key, kind, encode(data)))
                if cache_id and not data.get("again"):
                    cached = db.execute("SELECT output FROM operation WHERE workspace=? AND doc=? AND id=?",
                                        (g.workspace, doc, cache_id)).fetchone()
                    if cached:
                        db.execute("UPDATE operation SET output=? WHERE workspace=? AND doc=? AND id=?",
                                   (cached["output"], g.workspace, doc, key))
                        return jsonify(json.loads(cached["output"]))
            chunks = passages(material["pages"])
            tutor = Tutor(ai, g.workspace)
            result, new_question, marked = run_operation(store, tutor, material, chunks, topic, kind, key, data)
            with store.connect() as db:
                if cache_id and result.get("covered"):
                    db.execute("INSERT INTO operation(workspace,doc,id,kind,input,output) VALUES(?,?,?,'explanation','{}',?) "
                               "ON CONFLICT(workspace,doc,id) DO UPDATE SET output=excluded.output",
                               (g.workspace, doc, cache_id, encode(result)))
                if new_question is not None:
                    db.execute("INSERT INTO question(workspace,doc,id,topic,body) VALUES(?,?,?,?,?)",
                               (g.workspace, doc, key, new_question["topic"], encode(new_question)))
                if marked is not None:
                    # A new assessment changes the context used for explanations.
                    db.execute("DELETE FROM operation WHERE workspace=? AND doc=? AND kind='explanation'", (g.workspace, doc))
                    db.execute("INSERT INTO attempt(workspace,doc,question,topic,result,created) VALUES(?,?,?,?,?,?)",
                               (g.workspace, doc, marked["id"], marked["topic"], encode(result), utcnow()))
                db.execute("UPDATE operation SET output=? WHERE workspace=? AND doc=? AND id=?",
                           (encode(result), g.workspace, doc, key))
            return jsonify(result)

    def run_operation(store, tutor, material, chunks, topic, kind, key, data):
        doc, lang = material["id"], data["language"]
        if kind in ("question", "learn") and topic is None:
            raise Problem("Select an indexed topic first.")
        if kind == "question":
            mode = data.get("mode", "practice")
            level = data.get("difficulty", g.prefs["difficulty"])
            if mode not in ("practice", "transfer", "revision", "viva") or level not in DIFFICULTIES:
                raise Problem("Choose a valid practice mode and difficulty.")
            attempts = [a for a in store.attempts(g.workspace, doc) if a["topic"] == topic["id"]]
            level = difficulty(attempts) if level == "Adaptive" else level
            with store.connect() as db:
                rows = db.execute("SELECT body FROM question WHERE workspace=? AND doc=? AND topic=? ORDER BY rowid DESC LIMIT 12",
                                  (g.workspace, doc, topic["id"])).fetchall()
            previous = [json.loads(row["body"])["prompt"] for row in rows]
            gap = next((a["misconception"]["reasoning"] for a in reversed(attempts) if a.get("misconception")), None)
            question = tutor.question(topic, chunks, lang, level, mode, previous, gap)
            question["topic"] = topic["id"]
            return public_question({"id": key, **question}), question, None
        if kind == "grade":
            key = text_field(data, "question", 80)
            answer = text_field(data, "answer", 12000)
            question = get_question(doc, key)
            with store.connect() as db:
                row = db.execute("SELECT result FROM attempt WHERE workspace=? AND doc=? AND question=?",
                                 (g.workspace, doc, key)).fetchone()
            if row:
                return json.loads(row["result"]), None, None
            result = tutor.grade(question, answer, chunks, lang, question["hints"] > 0)
            return result, None, question if not result.get("abstained") else None
        history = []
        if kind == "chat":
            with store.connect() as db:
                rows = db.execute("SELECT input,output FROM operation WHERE workspace=? AND doc=? AND kind='chat' "
                                  "AND output IS NOT NULL ORDER BY rowid DESC LIMIT 4", (g.workspace, doc)).fetchall()
            history = [{"user": json.loads(r["input"])["message"], "tutor": json.loads(r["output"])["answer"]} for r in reversed(rows)]
        style = data.get("style", "learn" if kind == "learn" else "chat")
        if style not in ("chat", "learn", "repair", "socratic", "teachback"):
            raise Problem("Choose an available learning mode.")
        message = text_field(data, "message", 5000) if kind == "chat" else topic["name"]
        previous = [a for a in store.attempts(g.workspace, doc) if topic and a["topic"] == topic["id"]]
        learner = {"state": profile(previous)["state"], "reasoningGap": next(
            (a["misconception"]["reasoning"] for a in reversed(previous) if a.get("misconception")), None)}
        return tutor.reply(topic, chunks, lang, message, history, style, learner), None, None

    return app
