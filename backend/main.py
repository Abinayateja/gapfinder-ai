"""FastAPI entry point: auth, uploads, topic map, quiz, gap report, plan, grounded chat, progress."""
import logging
from pathlib import Path

from fastapi import Depends, FastAPI, File, Form, Header, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

import diagnostic
import rag_engine as rag
from database import (BASE_DIR, DEMO_EMAIL, AuthSession, Document, Topic, PastQuestion, User, create_user,
                      get_db, init_db, iso, new_session, verify_user)
from ingestion import DOC_TYPES, ingest_document, remove_document
from llm import EMBED_MODEL, GEMINI_MODEL, llm
from models import ChatIn, LoginIn, PlanIn, QuizGenIn, RegisterIn, SubmitIn

logging.basicConfig(level=logging.INFO)
app = FastAPI(title="Diagnostic Study AI")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])
SAMPLE_DIR = BASE_DIR / "sample_data"
MAX_UPLOAD = 20 * 1024 * 1024


@app.on_event("startup")
def _startup():
    init_db()


@app.exception_handler(ValueError)
async def _value_error(_, exc: ValueError):
    return JSONResponse(status_code=400, content={"detail": str(exc)})


@app.exception_handler(LookupError)
async def _lookup_error(_, exc: LookupError):
    return JSONResponse(status_code=404, content={"detail": str(exc)})


def current_user(authorization: str = Header(None), db=Depends(get_db)) -> User:
    token = (authorization or "").replace("Bearer", "").strip()
    sess = db.get(AuthSession, token) if token else None
    user = db.get(User, sess.user_id) if sess else None
    if not user:
        raise HTTPException(status_code=401, detail="Please log in.")
    return user


# --------------------------------------------------------------------------- auth + status
@app.get("/api/status")
def status():
    return {"llm": "gemini" if llm.available else "offline", "model": GEMINI_MODEL if llm.available else None,
            "embedder": EMBED_MODEL if llm.available else "local hashed embeddings",
            "demo_email": DEMO_EMAIL}


@app.post("/api/auth/login")
def login(body: LoginIn, db=Depends(get_db)):
    user = verify_user(db, body.email, body.password)
    if not user:
        raise HTTPException(status_code=401, detail="Wrong email or password.")
    return {"token": new_session(db, user.id), "user": {"id": user.id, "email": user.email, "name": user.name}}


@app.post("/api/auth/register")
def register(body: RegisterIn, db=Depends(get_db)):
    if db.query(User).filter(User.email == body.email.lower().strip()).first():
        raise HTTPException(status_code=400, detail="This email is already registered.")
    user = create_user(db, body.email, body.password, body.name)
    return {"token": new_session(db, user.id), "user": {"id": user.id, "email": user.email, "name": user.name}}


@app.get("/api/me")
def me(user: User = Depends(current_user)):
    return {"id": user.id, "email": user.email, "name": user.name}


# --------------------------------------------------------------------------- documents
def _doc_out(d: Document):
    return {"id": d.id, "filename": d.filename, "doc_type": d.doc_type, "pages": d.pages, "chunks": d.n_chunks,
            "created_at": iso(d.created_at)}


def _after_upload(db, user_id: int, doc_type: str):
    """Rebuild the topic map when a syllabus or past paper arrives (and a syllabus exists)."""
    if doc_type in ("syllabus", "past_paper") and db.query(Document).filter_by(user_id=user_id, doc_type="syllabus").count():
        return diagnostic.build_topic_map(db, user_id)
    return None


@app.get("/api/documents")
def list_documents(user: User = Depends(current_user), db=Depends(get_db)):
    docs = db.query(Document).filter_by(user_id=user.id).order_by(Document.id).all()
    return [_doc_out(d) for d in docs]


@app.post("/api/documents")
def upload_document(file: UploadFile = File(...), doc_type: str = Form(...), user: User = Depends(current_user),
                    db=Depends(get_db)):
    if doc_type not in DOC_TYPES:
        raise ValueError(f"doc_type must be one of {sorted(DOC_TYPES)}")
    data = file.file.read(MAX_UPLOAD + 1)
    if len(data) > MAX_UPLOAD:
        raise ValueError("File is larger than 20 MB.")
    doc = ingest_document(db, user.id, file.filename or "upload.txt", doc_type, data)
    return {"document": _doc_out(doc), "topic_map": _after_upload(db, user.id, doc_type)}


@app.delete("/api/documents/{doc_id}")
def delete_document(doc_id: int, user: User = Depends(current_user), db=Depends(get_db)):
    doc = db.query(Document).filter_by(id=doc_id, user_id=user.id).first()
    if not doc:
        raise LookupError("Document not found.")
    dtype = doc.doc_type
    remove_document(db, user.id, doc)
    if dtype == "syllabus" and not db.query(Document).filter_by(user_id=user.id, doc_type="syllabus").count():
        db.query(Topic).filter_by(user_id=user.id).delete()
        db.query(PastQuestion).filter_by(user_id=user.id).delete()
        db.commit()
    else:
        _after_upload(db, user.id, dtype)
    return {"ok": True}


@app.post("/api/demo/load-sample")
def load_sample(user: User = Depends(current_user), db=Depends(get_db)):
    """Loads the bundled Physics syllabus, notes and past papers for quick testing."""
    have = {d.filename for d in db.query(Document).filter_by(user_id=user.id)}
    plan = [("Physics_Syllabus.txt", "syllabus"), ("Physics_Notes.txt", "study_material"),
            ("Physics_Past_Papers.txt", "past_paper")]
    for name, dtype in plan:
        path = SAMPLE_DIR / name
        if name not in have and path.exists():
            ingest_document(db, user.id, name, dtype, path.read_bytes())
    return {"topic_map": diagnostic.build_topic_map(db, user.id)}


# --------------------------------------------------------------------------- topic map
@app.post("/api/topics/build")
def build_topics(user: User = Depends(current_user), db=Depends(get_db)):
    return diagnostic.build_topic_map(db, user.id)


@app.get("/api/topics")
def get_topics(user: User = Depends(current_user), db=Depends(get_db)):
    return {"topics": diagnostic.topic_tree(db, user.id), "past_questions": diagnostic.past_questions(db, user.id)}


# --------------------------------------------------------------------------- quiz
@app.post("/api/quiz/generate")
def quiz_generate(body: QuizGenIn, user: User = Depends(current_user), db=Depends(get_db)):
    return diagnostic.generate_quiz(db, user.id, body.topic_ids, body.per_topic)


@app.post("/api/quiz/{attempt_id}/submit")
def quiz_submit(attempt_id: int, body: SubmitIn, user: User = Depends(current_user), db=Depends(get_db)):
    return diagnostic.submit_quiz(db, user.id, attempt_id, body.answers)


# --------------------------------------------------------------------------- report, plan, progress, chat
@app.get("/api/gap-report")
def gap_report(user: User = Depends(current_user), db=Depends(get_db)):
    return diagnostic.compute_gap_report(db, user.id)


@app.post("/api/plan")
def make_plan(body: PlanIn, user: User = Depends(current_user), db=Depends(get_db)):
    return diagnostic.build_plan(db, user.id, body.days, body.hours_per_day)


@app.get("/api/plan")
def read_plan(user: User = Depends(current_user), db=Depends(get_db)):
    return {"plan": diagnostic.get_plan(db, user.id)}


@app.get("/api/progress")
def get_progress(user: User = Depends(current_user), db=Depends(get_db)):
    return diagnostic.progress(db, user.id)


@app.post("/api/chat")
def chat(body: ChatIn, user: User = Depends(current_user), db=Depends(get_db)):
    """Explain-this-topic: the same Stage A -> Stage B pipeline, restricted to the student's study material."""
    rag.ensure_index(db, user.id)
    topic = db.query(Topic).filter_by(id=body.topic_id, user_id=user.id).first() if body.topic_id else None
    query = f"{topic.name}. {body.message}" if topic else body.message
    blocks = rag.retrieve_relevant(user.id, query, "study_material", top_k=5)            # STAGE A
    result = rag.answer_question(body.message, blocks, body.history)                      # STAGE B
    result["retrieved"] = [{"citation": b["citation"], "section": b["section"], "score": b["score"]} for b in blocks]
    return result


# --------------------------------------------------------------------------- serve built frontend (optional)
DIST = BASE_DIR / "frontend" / "dist"
if DIST.exists():
    if (DIST / "assets").exists():
        app.mount("/assets", StaticFiles(directory=DIST / "assets"), name="assets")

    @app.get("/{full_path:path}")
    def spa(full_path: str):
        if full_path.startswith("api/"):
            raise HTTPException(status_code=404)
        f = (DIST / full_path).resolve()
        if full_path and f.is_file() and DIST.resolve() in f.parents:
            return FileResponse(f)
        return FileResponse(DIST / "index.html")
