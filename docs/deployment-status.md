# FinBase production verification

The FastAPI app is deployed on Vercel Hobby. Its public URL is https://arth-finbase-ai.vercel.app/ and the OpenAPI explorer is https://arth-finbase-ai.vercel.app/docs.

The browser reads server-validated claim events from the Gemini stream. The deployed index contains the original six documents. Additional formats are tested using a temporary index, with no synthetic information included in the production corpus.

For reproduction, install requirements-dev.txt, run the tests and run scripts/verify_formats.py. Open the Evaluation tab to repeat the live model checks. Each run consumes model quota. The original results are recorded in the README. The configuration indicator reports key presence. The per-answer model, citations, and answer mode establish actual generation.
