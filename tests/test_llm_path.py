"""Exercises the Gemini code path with a FAKE model (no network) to prove JSON parsing, citation attachment,
grading and fallbacks-on-bad-output all work.   python tests/test_llm_path.py"""
import json, os, re, sys, tempfile
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
os.environ["STORAGE_DIR"] = tempfile.mkdtemp()
sys.path.insert(0, str(ROOT / "backend"))

import llm as llm_mod
from llm import llm, hash_embed

llm.client = object()                       # makes llm.available True
llm.embed = lambda texts: [hash_embed(t) for t in texts]
CALLS = []

def fake_json(prompt, system=None, temperature=0.2):
    CALLS.append(prompt[:40])
    if "extract a hierarchical topic list" in prompt:
        return {"topics": [{"name": "Thermodynamics", "subtopics": ["First law"]}, {"name": "Kinematics", "subtopics": []}]}
    if "Extract every individual exam question" in prompt:
        return {"questions": []}
    if "diagnostic exam generator" in prompt:
        return {"questions": [
            {"type": "mcq", "question": "What happens to internal energy in an adiabatic process?", "options": ["It rises", "It falls when gas expands", "Unchanged", "Doubles"], "correct_answer": "B", "explanation": "Work done comes from internal energy.", "source": 1},
            {"type": "mcq", "question": "BROKEN: only one option", "options": ["x"], "correct_answer": "A", "source": 1},
            {"type": "short", "question": "State the first law.", "options": [], "correct_answer": "Heat supplied equals rise in internal energy plus work done.", "explanation": "From notes.", "source": 99}]}
    if "grading a student" in prompt:
        ids = [int(x) for x in re.findall(r"'id': (\d+)", prompt)]
        return {"results": [{"id": i, "verdict": "partial", "feedback": f"LLM feedback for {i}"} for i in ids]}
    if "study doctor" in prompt:
        return {"reasons": [{"topic_id": int(i), "reason": "LLM diagnosis"} for i in re.findall(r"'topic_id': (\d+)", prompt)]}
    if "short study instruction" in prompt:
        return {"focus": [{"id": int(i), "text": "LLM focus"} for i in re.findall(r"'id': (\d+)", prompt)]}
    return None
llm.json = fake_json
llm.text = lambda prompt, system=None, temperature=0.2: "An adiabatic process has no heat exchange [1]."

from database import SessionLocal, init_db, User, DEMO_EMAIL, QuizQuestion
import diagnostic, rag_engine as rag
from ingestion import ingest_document
init_db(); db = SessionLocal(); uid = db.query(User).filter_by(email=DEMO_EMAIL).first().id
for n, t in [("Physics_Syllabus.txt","syllabus"),("Physics_Notes.txt","study_material"),("Physics_Past_Papers.txt","past_paper")]:
    ingest_document(db, uid, n, t, (ROOT/"sample_data"/n).read_bytes())
os.environ["MIN_SIMILARITY"] = "0.06"
tm = diagnostic.build_topic_map(db, uid); print("topic map (LLM path):", tm)
assert tm["mode"] == "gemini" and tm["topics"] == 2

q = diagnostic.generate_quiz(db, uid, None, 3)
th = [x for x in q["questions"] if x["topic"] == "Thermodynamics"]
print("thermo questions:", [(x["type"], x["citation"]) for x in th])
assert len(th) == 2, "invalid MCQ must be dropped, the other two kept"
assert all(re.match(r"Physics_Notes\.txt, Page \d+", x["citation"]) for x in th), "citation built by code from metadata"
short = next(x for x in th if x["type"] == "short")      # fake model said source=99 -> clamped to block 1
assert short["citation"]

res = diagnostic.submit_quiz(db, uid, q["attempt_id"], {str(x["id"]): ("B" if x["type"] == "mcq" else "heat equals work plus internal energy") for x in th})
sh = next(x for x in res["questions"] if x["type"] == "short" and x["topic"] == "Thermodynamics")
assert sh["verdict"] == "partial" and sh["feedback"].startswith("LLM feedback"), sh
mc = next(x for x in res["questions"] if x["type"] == "mcq" and x["topic"] == "Thermodynamics")
assert mc["verdict"] == "correct", "MCQ graded by code, not by the model"
print("topic results:", [(t["topic"], t["accuracy_pct"], t["reason"]) for t in res["topic_results"]])
chat = rag.answer_question("adiabatic?", rag.retrieve_relevant(uid, "adiabatic process", top_k=3))
assert chat["grounded"] and chat["sources"][0]["citation"].startswith("Physics_Notes.txt")
print("chat:", chat["answer"], chat["sources"][0]["citation"])
print("LLM PATH OK")
