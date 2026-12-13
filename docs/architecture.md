# Architecture

```mermaid
flowchart TD
    Browser --> API[Flask HTTP boundary]
    API --> Intake[PDFium and image intake]
    API --> Learning[Tutor and Evidence Lock]
    Learning --> Sentinel[Provider routing]
    Sentinel --> Providers[Claude, Gemini or Groq]
    API --> Store[(SQLite learner workspaces)]
    Sentinel --> Store
    Learning --> Store
```

`vidya/app.py` owns API validation, workspace access and the operation lifecycle. `materials.py` handles bounded ingestion and passage creation. `learning.py` owns structured model contracts and evidence checks. `mastery.py` computes learning state without model calls. The browser modules render the workspace and keep tab-local drafts.

Flask with Waitress and SQLite runs locally without an external database. The API treats an opaque cookie as the guest credential, stores only its hash, and scopes SQL lookups and uniqueness constraints to that workspace. Mutations check request origin when supplied. The cookie is HTTP-only, SameSite=Lax, and configurable as secure for HTTPS. SQLite foreign keys cascade on deletion. Keep one Waitress process per database because provider health and workspace operation locks live in the process.

Registration links the current workspace to an account and retires its guest credential. Passwords use salted scrypt hashes. Each login issues a new random session cookie. SQLite holds its digest and a seven-day expiry. Signing out revokes that session. Signing in from a browser with an existing guest library preserves the guest cookie for use after sign-out. The browser sends a workspace scope with requests to detect account switches between tabs.

An operation first persists the request under its workspace, document and idempotency key. A valid output is committed with the new question or attempt in one transaction. Semantic failure and failed writes cannot add a grade. Preferences and language are stored independently of topic identity. Mastery is computed from ordered attempts. The same question can have localized display variants with a single frozen server-side rubric.

PDF ingestion limits size, page count and extracted character count. SQLite stores extracted page text and bounded scan previews. The original uploaded PDF is used transiently during extraction. Scan drafts remain outside retrieval until the learner saves a reviewed transcription. Chunk IDs are deterministic within one indexed version. Corrections remove old topics and saved operations before assessment begins. Once any question exists, corrections require a new document so frozen evidence cannot drift.

Only the public sample has a shared precomputed extraction. For other materials, the upload response includes a short preview from the first, middle and last readable pages. Previews are source text. AI-generated topics still require quote matching and independent review. Each document has a single active indexing job, and only checkpoint writes and publication need a database write transaction.

Verified explanations are reusable for the same workspace, document, topic and language. **Explain again** requests a fresh result. A new assessment or source correction clears the explanation cache for that document. Deleting a document also removes cached replies. Chat, repair, new questions and grading do not use this cache.

Foreign keys protect document ownership and deletion. Source drawers display scoped passage text. SQLite, cookie handling, content security policies, text encoding and server-side keys form the local boundary. A single-instance deployment still needs HTTPS and durable storage.
