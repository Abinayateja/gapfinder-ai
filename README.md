# GapFinder AI: Diagnostic Study Assistant

A "study doctor": upload a syllabus, notes and past papers. The app tests you with questions generated from **your own material** (with citations), finds weak topics, and builds a revision plan that updates after every quiz.

**Demo login:** `student@demo.com` / `demo123`

## Run it (2 minutes)

```bash
python -m venv venv && source venv/bin/activate      # Windows: venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env                                  # then put your GEMINI_API_KEY in .env
cd backend
python seed_demo.py                                   # demo user + sample Physics data (optional)
uvicorn main:app --port 8000
```
Open http://localhost:8000 (the built React app is included in `frontend/dist`).
No key? It still runs in **offline mode** (local embeddings, rule-based questions). Add `GEMINI_API_KEY` for real LLM quality.

Frontend dev mode: `cd frontend && npm install && npm run dev` (http://localhost:5173, proxies /api to :8000).
Tests: `python tests/test_flow.py` and `python tests/test_llm_path.py`.

## Features (all 8 expected)
Upload (PDF/TXT) · topic map + exam weightage · cited diagnostic quiz · gap report (Weak <50%, Medium 50-79%, Strong ≥80%) with reasons · time-based revision plan that auto-updates · grounded "Explain this topic" chat · progress dashboard · login with saved data.

## Where retrieval and generation are used (and kept separate)
| Feature | Stage A: Retrieval (ChromaDB, no LLM) | Stage B: Generation (LLM) |
|---|---|---|
| Topic map | syllabus chunks fetched; past questions matched to topics by vector similarity | syllabus text to topic JSON tree |
| Quiz | top chunks of study material per topic (filter `user_id` + `doc_type`) | questions from those chunks only; **citation attached by code** from chunk metadata |
| Evaluation | stored source chunk reused | explains right/wrong; MCQs graded by code |
| Gap report | n/a (plain arithmetic) | short reason from missed questions |
| Plan | priority = (1 - accuracy) x (1 + 0.2 x past-paper count); minutes split by code; "read these pages" via retrieval | one-line focus note |
| Chat | best chunks for the question; if none are relevant the LLM is **not called** and the app says the material does not cover it | answer with [1] [2] citations |

## Structure
`backend/` FastAPI (main, database, models, ingestion, rag_engine, diagnostic, llm, fallbacks, seed_demo) · `frontend/` React + Tailwind · `storage/` SQLite + Chroma + uploads · `sample_data/` Physics demo files.

## Notes
- Model names are configurable in `.env` (`GEMINI_MODEL`, `GEMINI_EMBED_MODEL`).
- If you change embedder (add a key later), the vector index is rebuilt automatically from SQLite.
- Scanned PDFs without text need OCR first.
