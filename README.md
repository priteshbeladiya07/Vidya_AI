<img src="static/vidya-logo.png" alt="Vidya AI" width="180">

# Vidya AI

**Don't just learn. Understand.**

[Edvinci AI Hackathon 2026 · PS-01 · AI for Learning](https://www.edvinci.com/hackathons/edvinci-ai-hackathon-2026/problems/1)

Vidya AI turns your PDFs, photos and notes into a personal tutor. Answer questions in your own words, see which parts of your reasoning need work and open the exact page that supports the feedback.

[What it does](#what-it-does) · [How to run it](#how-to-run-it) · [How it uses AI](#how-it-uses-ai) · [Sample PDF](static/sample-materials/light-and-leaves.pdf)

![The Vidya AI study room with its sample material and learning path](docs/screenshots/study-room.png)

[Live tutor response](docs/screenshots/live-tutor.png) · [Live understanding history](docs/screenshots/live-understanding.png) · [Landing page](docs/screenshots/landing.png) · [Source drawer](docs/screenshots/source-evidence.png) · [Mobile study room](docs/screenshots/mobile-study-room.png) · [Download the original sample PDF](static/sample-materials/light-and-leaves.pdf)

## What it does

- Upload a PDF, UTF-8 TXT, JPG or PNG, or paste your notes. Read excerpts from a text-based PDF while Vidya finds topics in the background. The library shows which pages need review.
- Find topics, generate conceptual questions, and assess free-text answers against a private rubric. View missing concepts, possible misconceptions and source quotations. Retest with a new scenario.
- Ask follow-ups in English, Hindi or Gujarati. The source drawer highlights matching text and keeps the original quotation.
- Choose **Dictate** in Test yourself or Ask Vidya. Stop dictation and edit the transcript before submitting. If browser recognition fails, compatible browsers offer **Record with Groq** when Groq is configured. This starts a new recording of up to two minutes.
- For handwritten notes, upload a JPG, PNG or scanned PDF in **Library**. Choose **Review page**, then **Draft with vision** or type the text yourself. Check uncertain words and save each transcription. **Find topics** uses the reviewed text. If you choose **Use readable pages**, pages awaiting review are excluded. Complete corrections before generating questions, which lock the source for existing citations.
- Let question difficulty adapt to your recent independent answers or select a fixed level. **My understanding** shows weak topics. **Revisit** schedules reviews at intervals of one, three and seven days as you improve.
- Study as a guest or register with a name, email, and password. Registration keeps the guest library, learning history, and preferences. Signing in to an existing account opens its own workspace. Sign out from the sidebar to return to guest mode.
- Open **Revision sheet** in the library or study room for any indexed material. Print the practice sheet, then switch to the answer key to check the source quotations. A topic uses your most recently completed question when available and a free-recall prompt otherwise. Both views support the browser’s Save as PDF option.

## How to run it

Use Python 3.12 and a modern browser. Extract the ZIP or clone the repository, then open a terminal in the folder containing `run.py`. The web interface ships with the project. No frontend build is required.

### Windows PowerShell

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe run.py
```

### macOS or Linux

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python run.py
```

Open [http://127.0.0.1:8765](http://127.0.0.1:8765). Choose **Try sample material** to explore **Light & Leaves** as a guest. Click **Page 1** to see the highlighted passage, then browse pages 2 and 3. This walkthrough works without an API key.

Press Ctrl+C to stop the server. If port 8765 is busy, append `--port 8766` to the launch command and open [http://127.0.0.1:8766](http://127.0.0.1:8766). Waitress creates the SQLite database at `data/vidya.sqlite3` on first use.

### Enable AI features

Finding topics in new materials, generating questions, grading, tutor chat and vision transcription require a configured provider and internet access. To enable these features, stop the server and copy [`.env.example`](.env.example) to `.env` beside `run.py` if you do not already have one. Use `Copy-Item .env.example .env` in PowerShell or `cp .env.example .env` on macOS or Linux.

| Setting | What to enter |
| --- | --- |
| `ANTHROPIC_API_KEY` | Your private Anthropic API key |
| `ANTHROPIC_PRIMARY_MODEL` | A Sonnet model ID enabled for your account |
| `ANTHROPIC_PRIMARY_RATES` | The model's input and output prices in USD per million tokens, separated by a comma |
| `ANTHROPIC_VISION` | Set to `true` for handwritten or scanned pages if your model supports images |

Restart the server with the same launch command. Open the sample and choose **Check my understanding** to generate a question. Each configured model requires its own rates. An optional lightweight model can rewrite search queries and a review model can check results. [Anthropic API and model access](https://platform.claude.com/docs/en/api/messages)

**Keep `.env` and `data/` private.** They are excluded from Git and the distribution ZIP. Share only the blank `.env.example` template. API usage may incur charges.

Gemini and Groq are independent fallback providers. Configure their model IDs, keys, and rates and set `ENABLE_AI_FALLBACK=true` after testing the providers. Enable the vision flag only for a model that supports images. Confirm available balance, limits, pricing, and model capabilities in the provider consoles. [Gemini API](https://aistudio.google.com/api-reference/generate-content) · [Groq API](https://console.groq.com/docs/api-reference)

The SQLite usage ledger tracks reservations, actual tokens returned by providers, and estimated cost. The estimate depends on configured rates. Provider consoles remain the source for actual billing. The default global request and cost ceilings and per-workspace request limits are adjustable in `.env`.

## How it uses AI

1. **Find relevant passages.** PDFium extracts text and retains page numbers. For a scan, a vision model can draft text for the learner to check and save. Vidya divides the approved material into passages and asks a model to identify topics with supporting quotations.
2. **Tutor from the source.** Vidya retrieves passages using the question, topic and recent conversation. Claude or a configured fallback uses those passages to explain concepts, answer questions and generate practice. When the material lacks evidence, the tutor says so.
3. **Grade by meaning.** Before showing a question, Vidya saves a private answer and a ten-point rubric. The model compares the learner’s reasoning with each criterion, gives partial credit and identifies gaps.
4. **Verify the feedback.** The server matches quotations to the original text, derives page numbers and checks scoring limits. A separate AI request reviews whether the evidence supports the response. If verification fails, Vidya can retry or withhold the result.
5. **Personalize practice.** Python rules use saved scores and hint use to adjust difficulty and schedule reviews. A fresh assessment clears cached explanations so future feedback can reflect the learner’s progress.

The browser uses JavaScript modules and a Flask API. SQLite stores each workspace’s documents, questions, assessments and settings. See the [architecture](docs/architecture.md), [retrieval and evidence checks](docs/grounding.md), [provider routing](docs/fallback-agent.md) and [mastery rules](docs/mastery-model.md).

## Development and tests

Activate the environment with `.\.venv\Scripts\Activate.ps1` in PowerShell or `source .venv/bin/activate` on macOS or Linux. The JavaScript syntax checks below require Node.js. The Python workflow tests use a simulated model and do not require paid API calls.

```sh
python -m pip install -r requirements-dev.txt
ruff check
python -m mypy --check-untyped-defs --ignore-missing-imports --follow-imports=silent vidya evaluation run.py
python -m compileall -q vidya evaluation scripts run.py
node --check static/app.js
node --check static/views.js
python -m pytest -q
python -m playwright install chromium
python scripts/browser_check.py
```

Set `VIDYA_TEST_BROWSER` to an installed Chromium executable before running pytest to include the fixture-backed browser learning test. The standalone production smoke accepts `--browser "path/to/chrome"`. Use `--screenshots docs/screenshots` to regenerate the captures. For HTTPS behind a reverse proxy, pass the exact allowed origin through `VIDYA_ORIGIN` and set `VIDYA_SECURE_COOKIE=true`. Keep the SQLite directory private and durable.

## How to evaluate Vidya AI

1. **Five assessment answers.** Download and upload [Light & Leaves](static/sample-materials/light-and-leaves.pdf), then generate five distinct questions. Include correct paraphrases, partially correct reasoning and errors. Compare each mark with the source evidence, then inspect the assessment history.
2. **Unfamiliar PDF.** Upload a text-based 10–20-page PDF. Confirm extracted coverage and topics, then generate questions across sections. Open the citations and check the quotations against the corresponding PDF pages.
3. **Supported and unsupported chat.** With Light & Leaves selected, ask why a brighter lamp might help a plant. Then ask how many moons Jupiter has. Check that the answerable prompt has original quotations and the unrelated prompt gets the localized refusal.
4. **Language switching.** Change the header selector to Hindi and Gujarati. Translate an open question or generate one, answer it and ask a follow-up. Compare source quotations and make sure the same topic keeps its history.
5. **Weak topics.** Submit two distinct incorrect answers on a single topic. Open **My understanding**, confirm **Weak**, then choose **Practise my weak topics**. Check that a fresh question targets that concept.

The [acceptance matrix](docs/acceptance-tests.md) records five passing live judge scenarios alongside fixture and browser checks. The [live judging audit](evaluation/live-judge-results.json) includes the original scores and a separate Hindi grading recheck. [Evaluation results](evaluation/results.json) contain measured local checks. The [evaluation guide](evaluation/README.md) explains how to execute the 32-case live benchmark.

In the final 32-case live benchmark, 24 of 24 answerability decisions matched their labels, all 8 scores matched the fixed rubric, and all 42 returned quotes matched their source passages. The measured mean latency was 7.0 seconds per case, with an estimated USD 0.27 for that run. These measurements use the included original passages. [Case-level results](evaluation/live-results.json)

## Privacy and current limits

Accounts live in this installation’s SQLite database. Email serves as a local sign-in identifier. Email verification and password recovery are unavailable. Signed-in sessions expire after seven days. Guest access depends on the browser cookie. Clearing a signed-in workspace removes its learning data and preferences while retaining the account.

AI operations send selected material, relevant previous turns and requested answer text to the configured provider. Vision transcription sends the selected image. Browser-managed speech recognition may use its own speech service. Choosing Record with Groq sends new audio to Groq for transcription. Vidya processes the audio in memory and keeps an unsent text draft in the tab. Provider retention varies by account and provider settings.

Document deletion cascades through extracted text, scans, questions, chat and assessments. Workspace deletion removes all document content and preferences, and de-identifies usage records so global budget counters remain accurate. Local backups and external provider logs have their own retention.

Run one Waitress instance per SQLite database. The upload limit is 12 MB, 120 PDF pages and 500,000 extracted characters. Handwriting accuracy depends on image quality and script. Microphone access requires browser permission and localhost or HTTPS.

## Materials, libraries and authorship

The landing page and workspace overview use original AI-generated campus and study imagery stored locally in `static/study-images/`.

Light & Leaves and the evaluation passages are original materials created for this project. They may be reused under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) with attribution to Vidya AI. No external datasets were used for training. Runtime libraries include Flask, Pydantic, PDFium via pypdfium2, Pillow, Requests, python-dotenv and Waitress. KaTeX renders math as native MathML. Noto Sans Devanagari and Noto Sans Gujarati are self-hosted under their included Open Font Licenses. Dev checks use pytest, Playwright and ReportLab.

OpenAI Codex assisted with implementation, design, debugging, tests and documentation.
