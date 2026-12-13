"""Drive the real application API for manually assessed live judge scenarios."""
import argparse
import io
import json
import os
from pathlib import Path
from textwrap import wrap
from uuid import uuid4

from reportlab.pdfgen.canvas import Canvas

from evaluation.cases import SOURCES
from vidya.app import COOKIE, create_app


def unfamiliar_pdf():
    output = io.BytesIO()
    c = Canvas(output)
    for i in range(16):
        category, source, _ = SOURCES[i % len(SOURCES)]
        c.setFont("Helvetica-Bold", 14)
        c.drawString(58, 745, f"Comparative reasoning handbook / {i + 1}: {category.title()}")
        c.setFont("Helvetica", 12)
        for row, line in enumerate(wrap(source, 72)):
            c.drawString(58, 705 - row * 18, line)
        c.showPage()
    c.save()
    return output.getvalue()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--state", type=Path, required=True, help="Private folder with the temporary workspace and usage ledger")
    parser.add_argument("command", choices=["setup", "question", "answer", "ask", "language", "translate",
                                            "unfamiliar", "index", "status", "resume-sample"])
    parser.add_argument("text", nargs="?", default="")
    parser.add_argument("--topic", default="t1")
    parser.add_argument("--mode", default="practice", choices=["practice", "transfer", "revision", "viva"])
    args = parser.parse_args()
    state_dir = args.state.resolve()
    state_dir.mkdir(exist_ok=True, parents=True)
    os.environ.setdefault("AI_MONTHLY_BUDGET_USD", "15")
    app = create_app({"VIDYA_DB": state_dir / "judge.sqlite"})
    if not any(model.role in ("primary", "fallback") for model in app.extensions["vidya_sentinel"].providers):
        parser.error("Configure an API key, available model ID and pricing rates before running live judge checks.")
    c = app.test_client()
    state_path = state_dir / "session.json"
    state = json.loads(state_path.read_text(encoding="utf8")) if state_path.exists() else {}
    if state.get("cookie"):
        c.set_cookie(COOKIE, state["cookie"])

    def call(fn, path, **kwargs):
        response = fn(path, **kwargs)
        value = response.get_json()
        if response.status_code >= 300:
            parser.exit(1, json.dumps({"httpStatus": response.status_code, **value}, ensure_ascii=False) + "\n")
        return value

    def operation(kind, **data):
        return call(c.post, f"/api/documents/{doc}/do/{kind}", json={"key": uuid4().hex, **data})

    cmd = args.command
    if cmd != "setup" and not state.get("doc"):
        parser.error("Run setup first.")
    doc = state.get("doc")
    if cmd == "setup":
        info = call(c.post, "/api/documents", data={"sample": "true"})
        state.update(doc=info["id"], sample=info["id"], cookie=c.get_cookie(COOKIE).value)
    elif cmd == "question":
        info = operation("question", topic=args.topic, mode=args.mode)
        state["question"] = info["id"]
    elif cmd == "answer":
        if not state.get("question"):
            parser.error("Generate a question before submitting a live answer.")
        info = operation("grade", question=state["question"], answer=args.text)
    elif cmd == "ask":
        info = operation("chat", message=args.text, topic=args.topic)
    elif cmd == "language":
        info = call(c.put, "/api/preferences", json={"language":args.text,"difficulty":"Adaptive","speech":False})
    elif cmd == "translate":
        if not state.get("question"):
            parser.error("Generate a question before translating it.")
        info = call(c.post, f"/api/documents/{doc}/question/{state['question']}/translate")
    elif cmd == "unfamiliar":
        info = call(c.post, "/api/documents", data={"file":(io.BytesIO(unfamiliar_pdf()),"reasoning-handbook.pdf")})
        state["doc"] = info["id"]
        state["question"] = None
    elif cmd == "index":
        info = call(c.post, f"/api/documents/{doc}/index")
    elif cmd == "resume-sample":
        state["doc"] = state["sample"]
        state["question"] = None
        info = {"openedSample":True}
    else:
        info = call(c.get, "/api/workspace")

    state_path.write_text(json.dumps(state, ensure_ascii=False), encoding="utf8")
    with (state_dir / "events.jsonl").open("a", encoding="utf8") as ledger:
        ledger.write(json.dumps({"action":cmd,"text":args.text,"topic":args.topic,"result":info}, ensure_ascii=False) + "\n")
    print(json.dumps(info, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
