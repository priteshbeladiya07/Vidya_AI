# Vidya AI implementation plan

Build the PDF and notes workflow first, then connect the study canvas, source drawer, grading, and persistent mastery. Add multilingual chat, failover, image transcription review, and revision through the same evidence and storage boundaries. Validate locally with independent fixtures and exercise the browser against the real server.

| Risk | Control | Acceptance evidence |
|---|---|---|
| Model invents a claim or quote | Scoped retrieval, exact quotes, separate semantic review, abstention | Invalid-ID and wrong-quote tests, live assessor review |
| Upload extraction is incomplete | Preserve original numbering, report coverage, accept corrections | Mixed and image-only PDF tests |
| Failure changes learner progress | Stable request key, pending checkpoint, transaction on commit | Retry and duplicate tests |
| Language changes evidence | Stable topic IDs, original quotes, translated output | English, Hindi, Gujarati live acceptance |
| Provider availability or spend blocks demos | Per-provider routing, caps, sample download | Failure injection, operator provider smoke tests |
| UI reference unavailable | Implement the written Quiet Study Room specification | Desktop and mobile browser review |
| Learner data crosses workspace boundary | Opaque cookie, scoped SQL, cascade deletion | Isolation and deletion tests |
