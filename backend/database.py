"""SQLite (SQLAlchemy) connection, table schemas and small helpers."""
import hashlib
import json
import os
import secrets
from datetime import datetime, timezone
from pathlib import Path

from sqlalchemy import Column, DateTime, Float, Integer, String, Text, create_engine
from sqlalchemy.orm import declarative_base, sessionmaker

BASE_DIR = Path(__file__).resolve().parent.parent
STORAGE_DIR = Path(os.getenv("STORAGE_DIR", BASE_DIR / "storage"))
UPLOAD_DIR = STORAGE_DIR / "uploads"
CHROMA_DIR = STORAGE_DIR / "chroma_db"
DB_PATH = STORAGE_DIR / "study_app.db"
for _d in (STORAGE_DIR, UPLOAD_DIR, CHROMA_DIR):
    _d.mkdir(parents=True, exist_ok=True)

DEMO_EMAIL = "student@demo.com"
DEMO_PASSWORD = "demo123"

engine = create_engine(f"sqlite:///{DB_PATH}", connect_args={"check_same_thread": False})
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
Base = declarative_base()


def utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def dumps(obj) -> str:
    return json.dumps(obj, ensure_ascii=False)


def loads(text, default=None):
    if not text:
        return default
    try:
        return json.loads(text)
    except Exception:
        return default


def iso(dt):
    return dt.isoformat() + "Z" if dt else None


# --------------------------------------------------------------------------- tables
class User(Base):
    __tablename__ = "users"
    id = Column(Integer, primary_key=True)
    email = Column(String, unique=True, index=True, nullable=False)
    name = Column(String, default="")
    password_hash = Column(String, nullable=False)
    salt = Column(String, nullable=False)
    created_at = Column(DateTime, default=utcnow)


class AuthSession(Base):
    __tablename__ = "sessions"
    token = Column(String, primary_key=True)
    user_id = Column(Integer, index=True, nullable=False)
    created_at = Column(DateTime, default=utcnow)


class Document(Base):
    __tablename__ = "documents"
    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, index=True, nullable=False)
    filename = Column(String, nullable=False)
    doc_type = Column(String, nullable=False)  # syllabus | study_material | past_paper
    path = Column(String, nullable=False)
    pages = Column(Integer, default=0)
    n_chunks = Column(Integer, default=0)
    created_at = Column(DateTime, default=utcnow)


class Chunk(Base):
    """Every chunk is stored here AND in ChromaDB (this copy lets us re-index if the embedder changes)."""
    __tablename__ = "chunks"
    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, index=True, nullable=False)
    document_id = Column(Integer, index=True, nullable=False)
    doc_type = Column(String, nullable=False)
    filename = Column(String, nullable=False)
    page = Column(Integer, default=1)
    section = Column(String, default="")
    idx = Column(Integer, default=0)
    text = Column(Text, nullable=False)


class Topic(Base):
    __tablename__ = "topics"
    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, index=True, nullable=False)
    parent_id = Column(Integer, nullable=True)
    name = Column(String, nullable=False)
    position = Column(Integer, default=0)
    past_paper_frequency = Column(Integer, default=0)


class PastQuestion(Base):
    __tablename__ = "past_questions"
    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, index=True, nullable=False)
    document_id = Column(Integer, nullable=True)
    text = Column(Text, nullable=False)
    topic_id = Column(Integer, nullable=True)  # top-level topic
    subtopic_id = Column(Integer, nullable=True)
    similarity = Column(Float, default=0.0)


class QuizAttempt(Base):
    __tablename__ = "quiz_attempts"
    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, index=True, nullable=False)
    status = Column(String, default="created")  # created | submitted
    created_at = Column(DateTime, default=utcnow)
    submitted_at = Column(DateTime, nullable=True)
    score_pct = Column(Float, nullable=True)
    correct = Column(Float, nullable=True)
    total = Column(Integer, nullable=True)
    topic_results = Column(Text, default="{}")  # {topic_id: {correct,total,accuracy,reason}}
    config = Column(Text, default="{}")


class QuizQuestion(Base):
    __tablename__ = "quiz_questions"
    id = Column(Integer, primary_key=True)
    attempt_id = Column(Integer, index=True, nullable=False)
    topic_id = Column(Integer, nullable=False)
    qtype = Column(String, default="mcq")
    question = Column(Text, nullable=False)
    options = Column(Text, default="[]")
    correct_answer = Column(Text, default="")
    explanation = Column(Text, default="")
    citation = Column(String, default="")
    section = Column(String, default="")
    source_text = Column(Text, default="")
    user_answer = Column(Text, nullable=True)
    score = Column(Float, nullable=True)
    verdict = Column(String, nullable=True)
    feedback = Column(Text, nullable=True)


class RevisionPlan(Base):
    __tablename__ = "revision_plans"
    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, index=True, nullable=False)
    version = Column(Integer, default=1)
    days = Column(Integer, nullable=False)
    hours_per_day = Column(Float, nullable=False)
    based_on_attempt = Column(Integer, nullable=True)
    plan_json = Column(Text, default="{}")
    created_at = Column(DateTime, default=utcnow)


# --------------------------------------------------------------------------- auth helpers
def hash_password(password: str, salt: str) -> str:
    return hashlib.pbkdf2_hmac("sha256", password.encode(), salt.encode(), 120_000).hex()


def create_user(db, email: str, password: str, name: str = "") -> User:
    salt = secrets.token_hex(8)
    user = User(email=email.lower().strip(), name=name, salt=salt, password_hash=hash_password(password, salt))
    db.add(user)
    db.commit()
    return user


def verify_user(db, email: str, password: str):
    user = db.query(User).filter(User.email == email.lower().strip()).first()
    if user and secrets.compare_digest(user.password_hash, hash_password(password, user.salt)):
        return user
    return None


def new_session(db, user_id: int) -> str:
    token = secrets.token_urlsafe(32)
    db.add(AuthSession(token=token, user_id=user_id))
    db.commit()
    return token


def init_db():
    Base.metadata.create_all(engine)
    db = SessionLocal()
    try:
        if not db.query(User).filter(User.email == DEMO_EMAIL).first():
            create_user(db, DEMO_EMAIL, DEMO_PASSWORD, "Demo Student")
    finally:
        db.close()


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
