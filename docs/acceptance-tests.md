# Acceptance and traceability

Official requirements are traced to local implementation and verification. Test fixtures exercise the API with controlled model outputs. Live acceptance measures the behavior of configured models separately. [Edvinci PS-01](https://www.edvinci.com/hackathons/edvinci-ai-hackathon-2026/problems/1)

| Official requirement | Implementation | Local verification |
|---|---|---|
| Import PDF and plain text, show topics | `materials.extract`, `Tutor.index`, Library and learning path | Original PDF, 16-page unfamiliar PDF fixture, paste, duplicate, size and parse errors, indexing recovery |
| Conceptual questions | `Tutor.question`, validated private `Question.rubric`, Test yourself | Dynamic request and citation contracts, question variation, frozen rubric and translation |
| Free-text grading with score, gaps and evidence | `Tutor.grade`, criterion bounds, Evidence Lock and feedback | Five varied assessment responses, incorrect and partial thresholds, quote and page matching, abstention, rollback and replay |
| Weak topics and fresh practice | `mastery.profile`, My understanding and practice controls | Two distinct incorrect answers, unchanged history after switching language, fresh practice through browser fixture |
| Honest out-of-context result | `Tutor.reply`, localized refusal, selected source scope | Supported question, unrelated prompt, multilingual refusal through browser fixture |
| Language of questions and feedback | Header selector, server-side language preference, localized output and checked translations | Three languages through model fixtures, persisted settings, same question ID and citations across translation |
| Adaptive difficulty | `mastery.difficulty` and manual setting | Controlled independent score histories |
| Spoken answers | Web Speech API, optional Groq recording and editable draft | Chrome with synthetic microphone input and live Groq returned the full sentence. Edited text survived reload and reached fixture grading. Hardware microphone and native service availability vary by device. |
| Scanned and handwritten notes | PDFium scan previews, Anthropic/Gemini vision adapters, editable confirmation | Mixed and image-only PDF, PNG, page 14 citations and preview recovery tested. A live vision draft of the [Nicolay manuscript](https://loc.gov/exhibits/gettysburg-address/exhibition-items.html) matched four checked phrases and flagged three unclear passages. This is a single example. |
| 1-, 3-, 7-day revision | Deterministic review scheduling and Revisit queue | Controlled dates, interval advancement and reset |
| Grade only from the learner’s material | Scoped retrieved passages, criterion-level Evidence Lock and semantic review | Unsupported candidate rejected, bounds enforced, no commit of fabricated quotation |
| Show where answers came from | Original source text, exact quote and server-derived page | Citation document routing, highlight, previous/next controls, keyboard focus return |
| Give the learner deletion control | Document deletion, workspace deletion, foreign-key cascades | Cross-workspace isolation and deletion through API and browser |
| Working app and presentation | Waitress production mode, responsive pages, screenshots and original downloadable sample | Chromium at desktop, tablet and mobile widths, local production smoke |
| Meaningful AI and software engineering | Real provider adapters, structured tasks, separate semantic review, fallback, transactional attempts and measured evaluation | Controlled provider failures, request ceilings, persisted drafts, automated contract checks and reproducible live benchmark |

| Judge scenario | Fixture result | Live status |
|---|---|---|
| J01 Five sample assessments | Exercised in API fixture with marks 0, 0, 6, 10, 10 | Passed. Five independent answers scored 0, 0, 4, 8 and 10. A separate Hindi regrade after a prompt correction is recorded in the live audit. |
| J02 Unfamiliar 10–20 page PDF | Exercised with a generated 16-page PDF and page 16 evidence lookup | Passed. All 16 pages of a new test PDF were readable. Vidya extracted six topics and generated an address-bus reasoning question with matching evidence. |
| J03 Supported and unsupported chat | Exercised with supporting quotations and localized refusals | Passed. A paraphrased plant question returned cited evidence. A question about Jupiter returned the prescribed refusal. |
| J04 Questions and feedback in selected language | Exercised in English, Hindi and Gujarati with stable topic IDs | Passed. English, Hindi and Gujarati assessments used the same topic. Translating the Hindi question into Gujarati preserved its ID and original citations. |
| J05 Two incorrect answers trigger weak status | Exercised through API and browser fixtures, including new practice | Passed. Two distinct incorrect answers triggered Weak. The live Chromium workflow generated a fresh Gujarati question on that topic. |

The [live judging audit](../evaluation/live-judge-results.json) includes the submitted answers, grades, source references and language checks. For manual live instructions see [How to evaluate Vidya AI](../README.md#how-to-evaluate-vidya-ai). For measured outcomes see [results.json](../evaluation/results.json).
