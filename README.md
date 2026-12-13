<p align="center"><sub>EDVINCI AI HACKATHON 2026 &nbsp; / &nbsp; PS-01 &nbsp; / &nbsp; AI FOR LEARNING</sub></p>

<h1 align="center">Vidya AI</h1>

<p align="center"><strong>Don’t just learn. Understand.</strong><br>
A personal tutor that grades your reasoning and takes you back to the page that explains it.</p>

<p align="center">
  <strong><a href="https://vidya-ai-p1v6.onrender.com/">Launch Vidya AI ↗</a></strong>
  &nbsp; · &nbsp;
  <strong><a href="https://vidya-ai-p1v6.onrender.com/static/sample-materials/light-and-leaves.pdf">Get the sample PDF ↗</a></strong>
  &nbsp; · &nbsp;
  <strong><a href="https://vidya-ai-p1v6.onrender.com/#library">Open the library ↗</a></strong>
</p>

<p align="center">
  <a href="#block-diagram">Learning flow</a> ·
  <a href="#system-architecture">Architecture</a> ·
  <a href="#how-it-uses-ai">AI and grading</a> ·
  <a href="#how-to-run-it">Local setup</a> ·
  <a href="#evaluation-results">Results</a>
</p>

---

## How to evaluate Vidya AI

**Judge’s task · Upload the sample document and answer five questions, some well and some badly.**

Use the [live app](https://vidya-ai-p1v6.onrender.com/) as a guest. No installation, registration or personal API key is needed for the hosted demo. The first visit after inactivity may take about a minute.

1. **Download** [Light & Leaves · 3 pages](https://vidya-ai-p1v6.onrender.com/static/sample-materials/light-and-leaves.pdf). If the PDF opens in your browser, use its download button. A [repository copy](static/sample-materials/light-and-leaves.pdf) is also included.
2. **Upload** the saved PDF in the [Library](https://vidya-ai-p1v6.onrender.com/#library). Click **Choose File**, select `light-and-leaves.pdf`, then click **Add to library**.
3. **Answer five questions.** Pick a topic and click **Check my understanding**. After each **Submit answer**, review the feedback and click **New question**. Stay on one topic to test how Vidya detects a pattern.
4. **Inspect the evidence.** Open a page citation to compare the highlighted text with the PDF. Then visit **My understanding** to see how the five attempts affected your topic.

| Attempt | Try answering this way | Check whether Vidya… |
| :---: | --- | --- |
| **1** | Give a complete explanation. | Recognizes every correct step. |
| **2** | Answer accurately in your own words. | Accepts a paraphrase without requiring the textbook wording. |
| **3** | Leave out one important step. | Gives partial credit and identifies the missing link. |
| **4** | Give a deliberately incorrect explanation. | Explains the error using a passage from the PDF. |
| **5** | Make a different mistake on the same topic. | Marks the topic **Weak** if two distinct answers scored below 4/10. |

If the topic is weak, select **Practise my weak topics** to see a fresh question. The prompts and scores depend on the material and your answers.

## What it does

Upload a chapter, answer a question in your own words and see which part of your explanation needs work. Vidya gives partial credit, highlights the passage behind the feedback and brings weak topics back for practice.

> **Try this question with the sample chapter**
>
> Why might a dry plant make less sugar even in bright light?
>
> A learner who says “the plant closes its pores to save water” has explained the first step. The missing link is that **less carbon dioxide enters the leaf**. You can check both steps on [page 2 of Light & Leaves](static/sample-materials/light-and-leaves.pdf#page=2).

### Block diagram

```mermaid
flowchart LR
    A["Add notes"] --> B["Pick a topic"]
    B --> C["Give an answer"]
    C --> D["Check the evidence"]
    D --> E["Review gaps"]
    E -->|New question| C
    classDef source fill:#E9F2EC,stroke:#39715A,color:#163C2D
    classDef practice fill:#204C3B,stroke:#204C3B,color:#FFFFFF
    classDef review fill:#FCF1D9,stroke:#AD8038,color:#593D12
    class A,B source
    class C practice
    class D,E review
```

| Learner need | Where to try it |
| --- | --- |
| Study a PDF, text file, photo or handwritten page | **Library** shows readable excerpts while topics load. Review and save scan transcriptions before practice. |
| Explain an idea aloud | **Test yourself → Dictate** turns speech into an editable answer. |
| Study in another language | Switch between **English, हिन्दी and ગુજરાતી**. The source quotation stays in its original language. |
| Get a question at the right level | **Settings → Adaptive** uses up to three recent independent scores to adjust difficulty. |
| Remember a difficult topic | **Revisit** starts at one day. Successful independent reviews when due extend the interval to three days, then seven. |

### More checks for judges

| Check | Action | What to look for |
| --- | --- | --- |
| Source navigation | Select **Water, stomata and gas exchange**, open **Page 2**, then browse to pages 1 and 3. | The highlighted passage matches the source and all three pages are accessible. |
| Unfamiliar material | Upload a new 10–20 page PDF. | Readable excerpts appear first. Verified topics link back to your document. |
| Source limits | In **Ask Vidya**, ask the plant question above, then ask how many moons Jupiter has. | The plant answer cites the chapter. Vidya explains that the chapter does not cover Jupiter. |
| Language | Translate an open question into Hindi or Gujarati. | The wording changes while the original evidence and topic history stay together. |
| Assessment history | Open **My understanding** after switching languages. | Previous answers still count toward the same topic. |

## System architecture

One Flask application serves the browser and handles study requests. SQLite stores each learner’s workspace. Only the server holds the model API keys.

```mermaid
flowchart TB
    UI["Browser · Study room"] <--> API["Waitress + Flask API"]
    API --> M["PDF and image intake"]
    API --> T["Tutor and grader"]
    API --> R["Mastery and revision"]
    M -->|Page text| T
    T <-->|Generate and verify| S["Vidya Sentinel · Routing"]
    S <--> AI["Claude, Gemini or Groq"]
    API <-->|Documents and attempts| DB[("SQLite")]
    S -->|Usage| DB
    classDef client fill:#E9F2EC,stroke:#39715A,color:#163C2D
    classDef core fill:#204C3B,stroke:#204C3B,color:#FFFFFF
    classDef external fill:#FCF1D9,stroke:#AD8038,color:#593D12
    class UI,M,T,R client
    class API,S core
    class AI,DB external
```

### How it uses AI

1. **Retrieve the evidence.** Vidya [splits text into passages](vidya/materials.py) that retain their page numbers. For scans, a vision model can draft a transcription. Vidya uses that text only after the learner reviews and saves it.
2. **Set the grading criteria.** The [tutor](vidya/learning.py) generates a question, a private expected answer and a ten-point rubric. The server saves them before the learner answers.
3. **Check each claim.** The model awards credit by meaning. Python checks the marks and matches each quote to its passage. A separate model call reviews the reasoning. If a score cannot be supported, Vidya withholds it instead of recording a zero.
4. **Plan the next attempt.** [Mastery rules](vidya/mastery.py) calculate difficulty and review dates from scores and hint use. [Vidya Sentinel](vidya/sentinel.py) handles provider selection, retries and usage limits.

[Architecture notes](docs/architecture.md) · [Evidence checks](docs/grounding.md) · [Provider fallback](docs/fallback-agent.md) · [Scoring rules](docs/mastery-model.md)

## How to run it

Use **Python 3.12** and a modern browser. Extract the ZIP or clone the repository. Open a terminal in the directory containing `run.py`. The frontend is included.

**Windows PowerShell**

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe run.py
```

**macOS or Linux**

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python run.py
```

Open **[http://127.0.0.1:8765](http://127.0.0.1:8765)** and choose **Try sample material**. Press Ctrl+C to stop. If the port is busy, append `--port 8766` to the launch command and open [port 8766](http://127.0.0.1:8766).

### Enable AI features

The bundled sample opens without credentials. New topic extraction, generated questions, grading, chat and vision transcription need an internet connection and a configured provider.

1. Stop the server. Create a plain text file named `.env` beside `run.py` if one does not already exist. If your copy includes `.env.example`, you can use it as a template.
2. Fill in the settings below. Keep your key private and leave `.env` out of Git.
3. Restart the server. Open the sample and choose **Check my understanding**.

<details>
<summary><strong>Local configuration template · replace the placeholders before starting</strong></summary>

```dotenv
ANTHROPIC_API_KEY=your_private_key
ANTHROPIC_PRIMARY_MODEL=your_model_id
ANTHROPIC_PRIMARY_RATES=input_price,output_price
ANTHROPIC_VISION=false
ENABLE_AI_FALLBACK=false
```

</details>

| Variable | Value |
| --- | --- |
| `ANTHROPIC_API_KEY` | Your private API key |
| `ANTHROPIC_PRIMARY_MODEL` | A Sonnet model ID available to your account |
| `ANTHROPIC_PRIMARY_RATES` | Input and output prices in USD per million tokens, separated by a comma |
| `ANTHROPIC_VISION` | Set to `true` only if your model supports images |

<details>
<summary><strong>Optional providers, dictation and cost controls</strong></summary>

Set `ENABLE_AI_FALLBACK=true` and supply the key, model ID and rates for each fallback you enable. Gemini can handle images when `GEMINI_VISION=true` and the model supports them. Groq can handle text and provides an opt-in recording option if browser dictation fails.

API calls can incur charges. Set `AI_MONTHLY_BUDGET_USD`, `AI_MONTHLY_REQUESTS` and `AI_SESSION_REQUESTS_PER_HOUR` to limit usage. Vidya estimates cost using your configured rates. Check the provider dashboard for actual billing.

</details>

## Evaluation results

In the [recorded 32-case live benchmark](evaluation/live-results.json), Vidya ran against a fixed set of passages and expected answers.

| Answer or decline correctly | Match the reference score | Match a quote to its source |
| :---: | :---: | :---: |
| **24 / 24** decisions | **8 / 8** answers | **42 / 42** quotations |

These figures describe one test set. A matching quotation confirms its location. It cannot establish that every interpretation is correct. The [judge audit](evaluation/live-judge-results.json) includes the original answers and a Hindi grading recheck.

[Acceptance tests](docs/acceptance-tests.md) · [Benchmark instructions](evaluation/README.md) · [Original problem statement](https://www.edvinci.com/hackathons/edvinci-ai-hackathon-2026/problems/1)

<details>
<summary><strong>Run the automated tests</strong></summary>

Activate the virtual environment with `.\.venv\Scripts\Activate.ps1` in PowerShell or `source .venv/bin/activate` on macOS or Linux. The workflow tests use a simulated model and require no paid calls.

```sh
python -m pip install -r requirements-dev.txt
python -m pytest -q
ruff check
python -m mypy --check-untyped-defs --ignore-missing-imports --follow-imports=silent vidya evaluation run.py
python -m playwright install chromium
python scripts/browser_check.py
```

Set `VIDYA_TEST_BROWSER` to a Chromium executable before running pytest to include the browser learning test. The standalone browser check also accepts `--browser "path/to/chrome"`.

</details>

<details>
<summary><strong>Privacy, storage and limits</strong></summary>

- Each upload supports up to 12 MB, 120 PDF pages and 500,000 extracted characters. Review scans before generating questions. Once a question exists, its source is locked to preserve citations.
- Guest work depends on a browser cookie. Registration keeps that guest’s library. Signed-in sessions expire after seven days. Email verification and password recovery are unavailable.
- AI requests can include selected passages, answers and relevant chat history. Vision transcription sends the selected page image. Browser dictation may use the browser’s speech service. **Record with Groq** sends a new recording of up to two minutes to Groq. Vidya processes audio in memory. Provider retention policies vary.
- Deleting a document removes its stored text, scans, questions, chat, cached explanations and assessments. External provider records and backups have separate retention policies.
- Use one Waitress instance per SQLite database. Keep `data/vidya.sqlite3` on private, persistent storage. For HTTPS hosting, set `VIDYA_ORIGIN` to the public origin and `VIDYA_SECURE_COOKIE=true`.

</details>

<details>
<summary><strong>Materials and credits</strong></summary>

*Light & Leaves* and the evaluation passages are original project materials available under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) with attribution to Vidya AI. No external training dataset was used. The app includes [KaTeX](static/vendor/katex-LICENSE.txt) and self-hosted Noto Sans fonts for [Devanagari](static/fonts/NotoSansDevanagari-OFL.txt) and [Gujarati](static/fonts/NotoSansGujarati-OFL.txt).

OpenAI Codex assisted with implementation, design, testing and documentation. The campus and study illustrations in the app are AI-generated.

</details>
