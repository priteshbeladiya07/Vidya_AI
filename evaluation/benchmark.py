"""Run manually labeled answerability and grading cases against configured models."""
import argparse
import json
import os
import tempfile
import time
from pathlib import Path

from dotenv import load_dotenv

from evaluation.cases import GRADE_CASES, GRADE_SOURCE, RUBRIC, SOURCES
from vidya.learning import Tutor
from vidya.materials import Problem, passages
from vidya.sentinel import Sentinel
from vidya.store import Store

ROOT = Path(__file__).resolve().parents[1]


def exercise(tutor):
    results = []
    for domain, text, examples in SOURCES:
        chunks = passages([{"text": text, "method":"text"}])
        for prompt, expected in examples:
            language = "hi" if any("\u0900" <= c <= "\u097f" for c in prompt) else "gu" if any(
                "\u0a80" <= c <= "\u0aff" for c in prompt) else "en"
            record = {"category":"answerability", "domain":domain, "prompt":prompt, "language":language, "expected":expected}
            started = time.monotonic()
            try:
                value = tutor().reply(None, chunks, language, prompt, [], "chat", {})
                record["actual"] = value["covered"]
                refs = value["evidence"]
                record["evidence"] = refs
                record["citationCount"] = len(refs)
                record["validCitationCount"] = sum(ref["page"] == 1 and ref["quote"] in text for ref in refs)
            except Problem as error:
                record["error"] = str(error)
            record["seconds"] = round(time.monotonic() - started, 2)
            results.append(record)
    chunks = passages([{"text":" ".join(GRADE_SOURCE),"method":"text"}])
    refs = [{"id": chunks[0]["id"], "quote": sentence} for sentence in GRADE_SOURCE]
    q = {"prompt":"Why might a brighter lamp increase sugar production, and what conditions must hold?",
         "expected":"Light supplies energy for photosynthesis, and water and carbon dioxide must be adequate.",
         "evidence":refs, "mode":"practice", "difficulty":"Intermediate",
         "rubric":[{**part, "evidence":ref} for part, ref in zip(RUBRIC, refs, strict=True)]}
    for answer, expected_grade, language in GRADE_CASES:
        record = {"category":"grading", "answer":answer, "language":language, "expected":expected_grade}
        started = time.monotonic()
        try:
            value = tutor().grade(q, answer, chunks, language, False)
            record["actual"] = value.get("score")
            refs = value.get("evidence", [])
            record["citationCount"] = len(refs)
            record["validCitationCount"] = sum(ref["page"] == 1 and ref["quote"] in chunks[0]["text"] for ref in refs)
        except Problem as error:
            record["error"] = str(error)
        record["seconds"] = round(time.monotonic() - started, 2)
        results.append(record)
    return results


def summarize(rows):
    answerability = [row for row in rows if row["category"] == "answerability"]
    grading = [row for row in rows if type(row.get("actual")) is int]
    citations = sum(row.get("citationCount", 0) for row in rows)
    valid_citations = sum(row.get("validCitationCount", 0) for row in rows)
    metrics = {
        "cases":len(rows), "errors":sum("error" in item for item in rows),
        "gradedCases":len(grading),
        "meanAbsoluteGradingError":sum(abs(r["actual"] - r["expected"]) for r in grading) / len(grading) if grading else None,
        "citationCount": citations,
        "citationValidity": valid_citations / citations if citations else None,
        "refusalAccuracy":ratio(answerability, lambda r: r.get("actual") is False, lambda r: r["expected"] is False),
        "falseRefusalRate":ratio(answerability, lambda r: r.get("actual") is False, lambda r: r["expected"] is True),
        "meanSeconds":sum(r["seconds"] for r in rows) / len(rows),
    }
    return metrics


def ratio(rows, hit, include):
    selected = [r for r in rows if include(r)]
    return sum(hit(r) for r in selected) / len(selected) if selected else None


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--live", action="store_true", help="Allow real model requests using local credentials")
    parser.add_argument("--budget", type=float, default=5, help="Local evaluation ceiling in USD, up to 15")
    parser.add_argument("--output", type=Path, default=ROOT / "evaluation" / "live-results.json")
    args = parser.parse_args()
    if not args.live:
        parser.error("Pass --live to explicitly enable paid model requests.")
    if not 0 < args.budget <= 15:
        parser.error("Choose a budget above 0 and up to USD 15.")
    load_dotenv(ROOT / ".env")
    os.environ["AI_MONTHLY_BUDGET_USD"] = str(args.budget)
    os.environ["AI_SESSION_REQUESTS_PER_HOUR"] = "250"
    with tempfile.TemporaryDirectory(prefix="vidya-evaluation-") as directory:
        store = Store(Path(directory) / "usage.sqlite")
        sentinel = Sentinel(store)
        if not any(provider.role in ("primary", "fallback") for provider in sentinel.providers):
            parser.error("No runtime provider is configured. Enter the server-side credentials, model ID, and rates in .env.")
        records = exercise(lambda: Tutor(sentinel, "evaluation"))
        with store.connect() as db:
            usage = [dict(row) for row in db.execute(
                "SELECT provider, COUNT(*) requests, SUM(reserved) estimatedUsd, SUM(input_tokens) inputTokens, "
                "SUM(output_tokens) outputTokens FROM usage GROUP BY provider")]
    result = {"status":"executed", "models":[{"service": p.service, "model":p.model, "role":p.role}
                                            for p in sentinel.providers],
              "metrics":summarize(records), "usage":usage, "results":records}
    args.output.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("Wrote", args.output)


if __name__ == "__main__":
    main()
