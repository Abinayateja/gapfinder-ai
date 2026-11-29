"""End-to-end smoke test of the whole loop (runs offline, no API key needed).

    cd diagnostic-study-ai && python tests/test_flow.py
"""
import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
os.environ["STORAGE_DIR"] = tempfile.mkdtemp()
os.environ.pop("GEMINI_API_KEY", None)
os.environ.pop("GOOGLE_API_KEY", None)
sys.path.insert(0, str(ROOT / "backend"))

from fastapi.testclient import TestClient  # noqa: E402

from database import QuizQuestion, SessionLocal  # noqa: E402
from main import app  # noqa: E402


def ok(cond, msg):
    print(("PASS " if cond else "FAIL ") + msg)
    if not cond:
        raise SystemExit(1)


with TestClient(app) as c:
    ok(c.get("/api/status").json()["llm"] == "offline", "offline mode detected")
    ok(c.post("/api/auth/login", json={"email": "student@demo.com", "password": "bad"}).status_code == 401, "bad login rejected")
    r = c.post("/api/auth/login", json={"email": "student@demo.com", "password": "demo123"})
    ok(r.status_code == 200, "demo login works")
    H = {"Authorization": "Bearer " + r.json()["token"]}
    ok(c.get("/api/documents").status_code == 401, "auth required")

    r = c.post("/api/demo/load-sample", headers=H)
    ok(r.status_code == 200, f"sample loaded {r.json()}")
    tm = r.json()["topic_map"]
    ok(tm["topics"] == 5 and tm["subtopics"] == 15, "5 topics / 15 subtopics parsed from syllabus")
    ok(tm["past_questions"] == 19, f"19 past questions extracted (got {tm['past_questions']})")
    topics = c.get("/api/topics", headers=H).json()["topics"]
    freq = {t["name"]: t["past_paper_frequency"] for t in topics}
    print("   weightage:", freq)
    ok(freq["Thermodynamics"] == max(freq.values()), "Thermodynamics has highest exam weightage")

    docs = c.get("/api/documents", headers=H).json()
    ok(len(docs) == 3 and all(d["chunks"] > 0 for d in docs), "3 documents indexed")

    # ---- attempt 1: answer everything wrong except Kinematics
    q = c.post("/api/quiz/generate", headers=H, json={"per_topic": 3})
    ok(q.status_code == 200, "quiz generated")
    q = q.json()
    ok(len(q["questions"]) >= 10 and all(x["citation"] for x in q["questions"]), f"{len(q['questions'])} questions, all with citations")
    ok("correct_answer" not in q["questions"][0], "answers hidden before submit")
    db = SessionLocal()
    truth = {x.id: x for x in db.query(QuizQuestion).filter_by(attempt_id=q["attempt_id"])}
    answers = {}
    for x in q["questions"]:
        t = truth[x["id"]]
        if x["type"] == "mcq":
            right = t.correct_answer
            wrong = next(l for l in "ABCD"[:len(x["options"])] if l != right)
            answers[str(x["id"])] = right if x["topic"] == "Kinematics" else wrong
        else:
            answers[str(x["id"])] = t.correct_answer if x["topic"] == "Kinematics" else "I do not know"
    s = c.post(f"/api/quiz/{q['attempt_id']}/submit", headers=H, json={"answers": answers}).json()
    ok(s["score_pct"] < 40, f"attempt 1 score {s['score_pct']}%")
    ok(all(x["feedback"] for x in s["questions"]), "every answer has an explanation")

    g = c.get("/api/gap-report", headers=H).json()
    st = {t["name"]: t["status"] for t in g["topics"]}
    print("   gap:", st)
    ok(st["Kinematics"] == "Strong" and st["Thermodynamics"] == "Weak", "gap report: Kinematics Strong, Thermodynamics Weak")
    ok(g["topics"][0]["status"] == "Weak" and g["topics"][0]["reason"], "weak topics first, with reasons")

    p1 = c.post("/api/plan", headers=H, json={"days": 5, "hours_per_day": 2}).json()
    names1 = [t["name"] for t in p1["topics"]]
    ok("Kinematics" not in names1 and len(p1["days"]) == 5, "plan excludes strong topic, covers 5 days")
    ok(all(d["minutes"] <= 120 for d in p1["days"]), "no day exceeds 2 hours")
    ok(p1["topics"][0]["name"] in ("Thermodynamics",) or p1["topics"][0]["minutes"] >= p1["topics"][-1]["minutes"], "highest priority gets most time")
    print("   plan v1:", [(t["name"], t["minutes"]) for t in p1["topics"]])

    # ---- attempt 2: answer everything right  -> plan must shrink itself
    q2 = c.post("/api/quiz/generate", headers=H, json={"per_topic": 3}).json()
    truth = {x.id: x for x in db.query(QuizQuestion).filter_by(attempt_id=q2["attempt_id"])}
    answers = {str(x["id"]): truth[x["id"]].correct_answer for x in q2["questions"]}
    s2 = c.post(f"/api/quiz/{q2['attempt_id']}/submit", headers=H, json={"answers": answers}).json()
    ok(s2["score_pct"] == 100 and s2["plan_updated"], f"attempt 2 score {s2['score_pct']}% and plan auto-updated")
    p2 = c.get("/api/plan", headers=H).json()["plan"]
    ok(p2["version"] == p1["version"] + 1 and p2["topics"] == [], "plan v2 has no weak topics left")
    ok(len(p2["mastered"]) == 5, "all topics now mastered")
    pr = c.get("/api/progress", headers=H).json()
    ok(len(pr["attempts"]) == 2 and pr["improvement"] > 50, f"progress improvement +{pr['improvement']} points")

    # ---- grounded chat
    ch = c.post("/api/chat", headers=H, json={"message": "What is an adiabatic process?"}).json()
    ok(ch["grounded"] and ch["sources"], "chat answers from material with sources")
    print("   chat:", ch["answer"][:160], "|", ch["sources"][0]["citation"])
    ch2 = c.post("/api/chat", headers=H, json={"message": "Who won the football world cup in 2018?"}).json()
    ok(not ch2["grounded"] and "does not cover" in ch2["answer"], "off-topic question refused ('material does not cover')")

    # ---- upload + delete via API
    r = c.post("/api/documents", headers=H, files={"file": ("extra.txt", b"Gravitation is the force of attraction between masses.", "text/plain")},
               data={"doc_type": "study_material"})
    ok(r.status_code == 200, "upload endpoint works")
    ok(c.post("/api/documents", headers=H, files={"file": ("x.exe", b"zz", "application/octet-stream")}, data={"doc_type": "study_material"}).status_code == 400, "bad file type rejected")
    ok(c.delete(f"/api/documents/{r.json()['document']['id']}", headers=H).status_code == 200, "delete works")

    # ---- new user isolation
    r = c.post("/api/auth/register", json={"email": "new@x.com", "password": "abcd", "name": "N"})
    H2 = {"Authorization": "Bearer " + r.json()["token"]}
    ok(c.get("/api/documents", headers=H2).json() == [], "new user sees none of the demo user's files")
    ok(c.post("/api/chat", headers=H2, json={"message": "adiabatic process"}).json()["grounded"] is False, "retrieval is filtered per user")
print("\nALL TESTS PASSED")
