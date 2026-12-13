# Evaluation

[results.json](results.json) summarizes local and live verification. [Live judge results](live-judge-results.json) preserve the submitted answers and their original scores. [Live benchmark results](live-results.json) include case-level outcomes, latency and estimated usage. The [first benchmark run](baseline-live-results.json) includes the initial failed circuit question. Unit and request-level tests isolate the model transport. The Chromium smoke drives the real Waitress server with AI disabled to verify that the application handles missing configuration honestly. The Chromium learning test additionally drives the full UI through a fixture-only local server, including draft recovery and the Weak transition.

[Cases](cases.py) define 24 manually labeled answerability checks across six domains and eight manually scored assessment answers in English, Hindi and Gujarati. The fixed rubric is written in the project and independent of the evaluating model. The benchmark records latency, provider-estimated cost, quote validity, incorrect refusals and grading agreement. It uses a separate, disposable local database.

After configuring a provider and its rates in `.env`, run:

```sh
python -m evaluation.benchmark --live --budget 5 --output evaluation/live-results.json
```

A result with absent credentials has no findings. The runner exits before dispatching requests. Live grading errors and abstentions remain visible alongside measured scores. Mean absolute error uses scored responses, with the number of scored responses reported. No result from an injected model fixture counts toward live performance.

For an interactive audit of generated questions, use `python -m evaluation.judge_session --state /private/path/vidya-judge setup`. Substitute the same folder on subsequent calls. Actions include `question`, `answer "learner response"`, `ask "question"`, `language hi`, `translate`, `unfamiliar`, `index`, `status` and `resume-sample`. The directory includes a temporary guest credential and should stay private. Set the desired local usage ceiling with `AI_MONTHLY_BUDGET_USD` in the shell before running. The judge session defaults to a USD 15 ceiling. Use the README scenarios and inspect each output as you proceed.
