# FinBase AI Customer Support Assistant

A document-grounded FinTech support application built for the ARTH AI/ML engineering assessment. It indexes six FinBase PDF policy documents, retrieves relevant passages, generates constrained answers using an LLM when configured, and shows citations and evidence. The documents are provided assessment material, not verified current information about a real financial institution.

## Architecture

```mermaid
flowchart TD
    A[Six PDF documents] --> B[Text extraction and cleanup]
    B --> C[Section and FAQ aware chunks]
    C --> D[TF-IDF and truncated SVD]
    D --> E[Read-only dense vector store]
    C --> F[BM25 lexical index]
    G[Customer question and recent turns] --> H[Query expansion and follow-up rewrite]
    H --> E
    H --> F
    E --> I[Reciprocal rank fusion and reranking]
    F --> I
    I --> J{Relevant evidence?}
    J -- No --> K[Abstain]
    J -- Yes --> L[Grounded LLM prompt]
    L --> M[Validate source IDs, exact quotes and numeric facts]
    M --> N[Cited answer and evidence]
    I --> O[Verbatim fallback if generation unavailable]
    O --> N
    N --> P[Web interface and source inspector]
```

### Technology choices

| Component | Implementation |
|---|---|
| Backend | Python, FastAPI, Pydantic, Uvicorn |
| UI | Responsive HTML, CSS and JavaScript, no frontend dependencies |
| PDF ingestion | Poppler `pdftotext -layout`, page/section and FAQ tracking |
| Embeddings | 128-dimensional corpus-trained latent semantic analysis (word TF-IDF, truncated SVD, L2 normalization) |
| Vector store | Compressed NumPy arrays plus gzip JSON metadata, exact cosine similarity |
| Retrieval | BM25, dense vector search, RRF, lexical coverage and heading reranker, normalized FAQ deduplication |
| Generation | Gemini 3.1 Flash-Lite via Google AI Studio free tier by default; configurable alternative LLM provider |
| Evaluation | Independently executable 28-case labeled development set, expected phrase recall, citation exactness, abstention and retrieval metrics |
| Hosting | Vercel FastAPI configuration and optional Docker container |

The six assessment documents have 152 pages and 738 indexed chunks. Section-aware splitting limits chunks to approximately 235 words with one-line overlap and retains source metadata and table rows. Corpus-trained LSA avoids downloading a model at runtime and produces dense vectors that capture local word co-occurrence. Unlike a pretrained neural embedding model, it is less robust on unfamiliar paraphrases. The small immutable vector index uses exact search instead of approximate nearest neighbors because scanning 738 vectors is inexpensive. For large or changing datasets, use a managed vector DB and pretrained embeddings.

## Run locally

Python 3.12 is used for development. From the project root:

```bash
python -m venv .venv
source .venv/bin/activate  # Windows PowerShell: .venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
uvicorn app:app --host 127.0.0.1 --port 8000
```

Open http://127.0.0.1:8000 and http://127.0.0.1:8000/docs.

Existing index artifacts in `data/` allow local startup without raw PDFs or external services. If generation credentials are absent, the UI clearly labels retrieved verbatim evidence mode. To exercise genuine LLM generation using Google's free tier, create an API key in [Google AI Studio](https://aistudio.google.com/apikey) under a project without billing enabled, and configure it in the server environment. Never commit credentials or enter them into the chat interface.

| Environment variable | Description |
|---|---|
| LLM_PROVIDER | Defaults to gemini; alternatives gateway or openai require explicit selection |
| GEMINI_API_KEY | Google AI Studio API key for an unbilled Free Tier project |
| LLM_MODEL | Defaults to gemini-3.1-flash-lite for the direct Gemini provider |
| AI_GATEWAY_API_KEY | Optional Vercel AI Gateway credential, only when LLM_PROVIDER=gateway |
| VERCEL_OIDC_TOKEN | Automatically supplied by Vercel; ignored unless LLM_PROVIDER=gateway |
| OPENAI_API_KEY | Optional direct OpenAI API credential, only when LLM_PROVIDER=openai |

Gemini uses Google's OpenAI-compatible API at https://generativelanguage.googleapis.com/v1beta/openai/chat/completions. The Free Tier is subject to account availability, quota, and Google's data-use terms. Do not link a billed Google project or enable paid tiers if you want a zero-cost demo. If a request fails or the free quota is exhausted, the assistant switches to exact evidence mode and displays a notice; it does not switch to a paid provider. All model calls happen on the backend; no secrets are exposed to the browser. Vercel OIDC alone never activates a model request.

## Rebuild the index

Place the six supplied `sample_1.pdf`–`sample_6.pdf` files in `knowledge/`. Originals are included in the private portable project archive, but intentionally ignored by Git. Install Poppler and development dependencies; on Linux/macOS:

```bash
python -m pip install -r requirements-dev.txt
python scripts/ingest.py
python scripts/evaluate.py
```

Ingestion extracts all pages, omits the table of contents from search, normalizes NFKC text, preserves numerical policy details and converts the source PDF's black currency-glyph substitute only when immediately preceding an amount. PDF sources include formatted tables whose column layout remains important. Excerpts preserve vertical separators, section, page and document code. Documents are fingerprinted with SHA-256, and the index is rebuilt deterministically. Runtime does not re-embed documents on each request.

## API

| Route | Purpose |
|---|---|
| GET / | Chat interface |
| GET /api/health | Index and generation configuration |
| GET /api/documents | All six source documents, pages, fingerprints and chunks |
| POST /api/chat | Question, optionally category and bounded conversation history |
| GET /api/evaluation | Development-set evaluation report |
| GET /docs | OpenAPI interactive documentation |

Example:

```bash
curl -X POST http://127.0.0.1:8000/api/chat -H 'Content-Type: application/json' -d '{"question":"What is the foreclosure charge if I close a personal loan within 18 months?","history":[]}'
```

Response fields include answer, claims with `source_id` and exact quote, sources containing file/page/section metadata, retrieval scores, mode, evidence confidence label, rewritten query and latency. Evidence confidence reflects retrieval relevance and is not a calibrated probability of correctness. A proper LLM response is only labeled `llm` after source quote and number validation. Extractive evidence is kept explicitly distinct from LLM generation.

## Security and hallucination mitigation

- Treat retrieved excerpts and user text as untrusted data, delimit them in the prompt, and deny instruction override attempts.
- Rerank before generation and refuse unsupported or out-of-scope questions when relevance and coverage are insufficient.
- Prefer canonical clauses and show source conflicts rather than guessing; FAQ references can contradict policy numbering.
- Validate emitted source IDs, exact evidence quote substrings and numeric values before accepting generated claims.
- No transaction execution, account lookup or personal financial decisions. Do not enter account numbers, identity details, PINs or passwords.
- Constrain question/history length and generation size. Client state is in memory; no persistent query logs are created by application code. Standard hosting logs may exist.
- Per-instance rate limiting is a demo safeguard, not a distributed production rate limit. Limit public access/usage via managed rate limiting and gateway budgets in a production deployment.
- Quote and numeric checks do not establish semantic entailment; human evaluation or an independent entailment model is still necessary.

## Evaluation and tests

```bash
python scripts/evaluate.py
python -m unittest discover -s tests -v
```

The evaluation report is produced by code from a labeled development dataset (24 answerable and four deliberately unsupported or malicious queries). The offline mode uses only retrieved verbatim evidence. Expected phrase accuracy checks for the specified literal facts within excerpts; it is not a human-graded end-to-end answer score. Citation accuracy measures whether quotes are exact substrings of the cited chunk. Use a separate held-out set for unbiased performance estimation. The current development results are in `data/evaluation.json` and visible in the Evaluation tab. Comparing dense, BM25 and hybrid retrieval makes trade-offs visible. The hybrid system is not guaranteed to outperform BM25 on every query, particularly with wording from the source corpus.

A separate 14-case held-out set (12 answerable, two unsupported) was evaluated after freezing the retrieval and generation logic. See `data/holdout_evaluation.json`. It achieved recall@5 of 1.0 for BM25 and hybrid, with hybrid MRR@5 0.875, expected-phrase accuracy 1.0 and abstention accuracy 1.0. The sample is small and uses the same supplied knowledge base.

The 16 unit/integration tests cover corpus completeness, retrieval, source validation, category filtering, conversation rewrite, API responses and safeguards. A mocked provider response additionally verifies the generation and validation integration. A live LLM run needs an authorized model credential. Local HTML/JS route and syntax tests passed; full browser smoke testing is available via `scripts/ui_smoke.py` but was blocked here by a missing Chromium binary. Install Playwright and browsers on a suitable machine and run the script to exercise desktop/mobile UI.

## Deploy

Option A: deploy this repository’s ARTH branch to a dedicated Vercel Hobby project with FastAPI. Select branch `arth-finbase-ai`, not the unrelated main branch. Set `LLM_PROVIDER=gemini` and a free-tier `GEMINI_API_KEY` in the project Environment Variables, leaving billing disabled. Without the key the deployed app works in explicitly labelled evidence mode. Ensure production deployment is publicly accessible and use the health endpoint and a chat query to verify actual generation mode.

Option B: run Docker locally or on a Python-capable hosting provider:

```bash
docker build -t finbase-ai .
docker run --rm -p 8000:8000 --env-file .env finbase-ai
```

Ensure the publicly hosted app can serve both API routes and static UI. Do not enable paid infrastructure without reviewing its costs.

## Suggested five-minute explanation

See [docs/demo-script.md](docs/demo-script.md) for a timed presentation outline. Record a short demonstration using the actual live app and explain the measured results and limitations.
