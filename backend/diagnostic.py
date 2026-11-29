"""Topic map, quiz generation + grading, gap report and the adaptive revision plan."""
import numpy as np

import fallbacks
import rag_engine as rag
from database import (PastQuestion, QuizAttempt, QuizQuestion, RevisionPlan, Topic, dumps, iso, loads, utcnow)
from llm import llm

UNIT = 5          # plan time is allocated in 5-minute units
MIN_SLOT, MAX_SLOT = 20, 240


def _mode() -> str:
    return "gemini" if llm.available else "offline"


# =========================================================================== topic map + weightage
def build_topic_map(db, user_id: int):
    rag.ensure_index(db, user_id)
    syl = rag.retrieve_all(user_id, "syllabus")
    if not syl:
        raise ValueError("Upload a syllabus first.")
    text = ""
    for b in syl:
        text += b["content"] + ("" if b["content"].endswith("\n") else "\n")
    parsed, topic_mode = rag.extract_topics(text)
    if not parsed:
        raise ValueError("Could not find any topics in the syllabus.")

    existing = {(t.parent_id, t.name.lower()): t for t in db.query(Topic).filter(Topic.user_id == user_id).all()}
    keep = set()
    nodes = []  # (Topic, embedding text)
    for i, t in enumerate(parsed):
        top = existing.get((None, t["name"].lower())) or Topic(user_id=user_id, parent_id=None, name=t["name"])
        top.position = i
        db.add(top)
        db.flush()
        keep.add(top.id)
        nodes.append((top, f"{top.name}: {', '.join(t['subtopics'])}"))
        for j, sname in enumerate(t["subtopics"]):
            sub = existing.get((top.id, sname.lower())) or Topic(user_id=user_id, parent_id=top.id, name=sname)
            sub.position = j
            db.add(sub)
            db.flush()
            keep.add(sub.id)
            nodes.append((sub, f"{sname} ({top.name})"))
    for t in existing.values():
        if t.id not in keep:
            db.delete(t)

    # ---- map past-paper questions onto the topic tree by vector similarity
    db.query(PastQuestion).filter(PastQuestion.user_id == user_id).delete()
    questions = []
    papers = {}
    for b in rag.retrieve_all(user_id, "past_paper"):
        papers.setdefault(b["doc_id"], "")
        papers[b["doc_id"]] += b["content"] + ("" if b["content"].endswith("\n") else "\n")
    for doc_id, ptext in papers.items():
        qs = fallbacks.extract_past_questions(ptext) or rag.extract_questions_llm(ptext)
        questions += [(doc_id, q) for q in qs]

    mapped = 0
    for n, _ in nodes:
        n.past_paper_frequency = 0
    if questions:
        floor = rag.min_similarity()
        tvecs = np.array(llm.embed([e for _, e in nodes]))
        qvecs = np.array(llm.embed([q for _, q in questions]))
        tvecs = tvecs / (np.linalg.norm(tvecs, axis=1, keepdims=True) + 1e-9)
        qvecs = qvecs / (np.linalg.norm(qvecs, axis=1, keepdims=True) + 1e-9)
        sims = qvecs @ tvecs.T
        for qi, (doc_id, qtext) in enumerate(questions):
            best = int(np.argmax(sims[qi]))
            sim = float(sims[qi][best])
            node = nodes[best][0] if sim >= floor else None
            top_id = sub_id = None
            if node is not None:
                mapped += 1
                top_id = node.parent_id or node.id
                sub_id = node.id if node.parent_id else None
                node.past_paper_frequency += 1
                if node.parent_id:  # roll up to the parent
                    next(n for n, _ in nodes if n.id == node.parent_id).past_paper_frequency += 1
            db.add(PastQuestion(user_id=user_id, document_id=doc_id, text=qtext, topic_id=top_id,
                                subtopic_id=sub_id, similarity=round(sim, 4)))
    db.commit()
    return {"topics": sum(1 for n, _ in nodes if n.parent_id is None),
            "subtopics": sum(1 for n, _ in nodes if n.parent_id is not None),
            "past_questions": len(questions), "mapped_questions": mapped, "mode": topic_mode}


def topic_tree(db, user_id: int):
    rows = db.query(Topic).filter(Topic.user_id == user_id).order_by(Topic.position, Topic.id).all()
    subs = {}
    for t in rows:
        if t.parent_id:
            subs.setdefault(t.parent_id, []).append(t)
    return [{"id": t.id, "name": t.name, "past_paper_frequency": t.past_paper_frequency,
             "subtopics": [{"id": s.id, "name": s.name, "past_paper_frequency": s.past_paper_frequency}
                           for s in subs.get(t.id, [])]}
            for t in rows if t.parent_id is None]


def past_questions(db, user_id: int):
    names = {t.id: t.name for t in db.query(Topic).filter(Topic.user_id == user_id).all()}
    return [{"text": q.text, "topic": names.get(q.topic_id), "subtopic": names.get(q.subtopic_id),
             "similarity": q.similarity}
            for q in db.query(PastQuestion).filter(PastQuestion.user_id == user_id).order_by(PastQuestion.id)]


def _top_topics(db, user_id: int, ids=None):
    q = db.query(Topic).filter(Topic.user_id == user_id, Topic.parent_id.is_(None))
    if ids:
        q = q.filter(Topic.id.in_(ids))
    return q.order_by(Topic.position, Topic.id).all()


def _sub_names(db, parent_id: int):
    return [s.name for s in db.query(Topic).filter(Topic.parent_id == parent_id).order_by(Topic.position).all()]


# =========================================================================== quiz
def _public_question(q: QuizQuestion, names):
    return {"id": q.id, "topic_id": q.topic_id, "topic": names.get(q.topic_id, ""), "type": q.qtype,
            "question": q.question, "options": loads(q.options, []), "citation": q.citation, "section": q.section}


def generate_quiz(db, user_id: int, topic_ids=None, per_topic: int = 3):
    rag.ensure_index(db, user_id)
    topics = _top_topics(db, user_id, topic_ids)
    if not topics:
        raise ValueError("Build the topic map first (upload a syllabus).")
    attempt = QuizAttempt(user_id=user_id, status="created", config=dumps({"per_topic": per_topic}))
    db.add(attempt)
    db.flush()
    n_short = 1 if per_topic >= 3 else 0
    n_mcq = per_topic - n_short
    not_covered, modes, made = [], set(), []
    for t in topics:
        subs = _sub_names(db, t.id)
        query = f"{t.name}: {', '.join(subs)}" if subs else t.name
        blocks = rag.retrieve_relevant(user_id, query, "study_material", top_k=4)      # STAGE A
        if not blocks:
            not_covered.append(t.name)
            continue
        qs, mode = rag.generate_questions(t.name, subs, blocks, n_mcq, n_short)         # STAGE B
        modes.add(mode)
        for q in qs:
            b = blocks[q["source_index"]]
            row = QuizQuestion(attempt_id=attempt.id, topic_id=t.id, qtype=q["type"], question=q["question"],
                               options=dumps(q["options"]), correct_answer=q["correct_answer"],
                               explanation=q["explanation"], citation=b["citation"], section=b["section"],
                               source_text=b["content"])
            db.add(row)
            made.append(row)
    if not made:
        db.rollback()
        raise ValueError("Your study material does not cover any of the selected syllabus topics. "
                         "Upload notes/chapters first.")
    attempt.config = dumps({"per_topic": per_topic, "mode": "gemini" if modes == {"gemini"} else "offline"})
    db.commit()
    names = {t.id: t.name for t in topics}
    return {"attempt_id": attempt.id, "mode": loads(attempt.config)["mode"], "not_covered": not_covered,
            "questions": [_public_question(q, names) for q in made]}


def get_attempt_questions(db, user_id: int, attempt_id: int):
    a = db.query(QuizAttempt).filter_by(id=attempt_id, user_id=user_id).first()
    if not a:
        raise LookupError("Quiz not found.")
    names = {t.id: t.name for t in db.query(Topic).filter(Topic.user_id == user_id).all()}
    qs = db.query(QuizQuestion).filter_by(attempt_id=a.id).order_by(QuizQuestion.id).all()
    return a, qs, names


def submit_quiz(db, user_id: int, attempt_id: int, answers: dict):
    a, qs, names = get_attempt_questions(db, user_id, attempt_id)
    if a.status == "submitted":
        raise ValueError("This quiz was already submitted.")
    items = [{"id": q.id, "type": q.qtype, "question": q.question, "options": loads(q.options, []),
              "correct_answer": q.correct_answer, "student_answer": (answers.get(str(q.id)) or "").strip(),
              "source_text": q.source_text, "citation": q.citation, "explanation": q.explanation} for q in qs]
    graded = rag.evaluate_answers(items)

    per = {}
    for q, it in zip(qs, items):
        g = graded[q.id]
        q.user_answer, q.score, q.verdict, q.feedback = it["student_answer"], g["score"], g["verdict"], g["feedback"]
        d = per.setdefault(q.topic_id, {"correct": 0.0, "total": 0, "missed": []})
        d["correct"] += g["score"]
        d["total"] += 1
        if g["score"] < 1:
            d["missed"].append({"question": q.question, "correct_answer": q.correct_answer,
                                "student_answer": it["student_answer"], "citation": q.citation, "section": q.section})
    groups = [{"topic_id": tid, "topic": names.get(tid, "?"), "correct": d["correct"], "total": d["total"],
               "missed": d["missed"]} for tid, d in per.items() if d["missed"]]
    reasons = rag.explain_gaps(groups)
    topic_results = {}
    for tid, d in per.items():
        topic_results[str(tid)] = {
            "correct": d["correct"], "total": d["total"], "accuracy": d["correct"] / d["total"],
            "reason": reasons.get(tid) or f"All {d['total']} question(s) on {names.get(tid, 'this topic')} answered correctly."}
    total_c, total_n = sum(d["correct"] for d in per.values()), sum(d["total"] for d in per.values())
    a.status, a.submitted_at = "submitted", utcnow()
    a.correct, a.total, a.score_pct = total_c, total_n, round(100 * total_c / total_n, 1) if total_n else 0.0
    a.topic_results = dumps(topic_results)
    db.commit()

    plan = None
    prev = latest_plan_row(db, user_id)
    if prev:  # the plan updates itself after every attempt
        plan = build_plan(db, user_id, prev.days, prev.hours_per_day)
    return {"attempt_id": a.id, "score_pct": a.score_pct, "correct": total_c, "total": total_n,
            "mode": _mode(),
            "questions": [{**_public_question(q, names), "user_answer": q.user_answer, "correct_answer": q.correct_answer,
                           "verdict": q.verdict, "score": q.score, "feedback": q.feedback,
                           "explanation": q.explanation} for q in qs],
            "topic_results": [{"topic_id": int(tid), "topic": names.get(int(tid), ""), **r,
                               "accuracy_pct": round(100 * r["accuracy"], 1)} for tid, r in topic_results.items()],
            "plan_updated": plan is not None}


# =========================================================================== gap report
def classify_topic_gap(correct: float, total: int, exam_frequency: int) -> dict:
    accuracy = (correct / total) if total > 0 else 0.0
    if accuracy < 0.50:
        status, color = "Weak", "red"
    elif accuracy < 0.80:
        status, color = "Medium", "yellow"
    else:
        status, color = "Strong", "green"
    # higher score = higher urgency: knowledge deficit x exam importance
    priority = round((1.0 - accuracy) * (1 + exam_frequency * 0.2), 2)
    return {"accuracy": accuracy, "accuracy_pct": round(accuracy * 100, 1), "status": status,
            "badge_color": color, "priority_score": priority}


def _history(db, user_id: int):
    attempts = (db.query(QuizAttempt).filter_by(user_id=user_id, status="submitted").order_by(QuizAttempt.id).all())
    hist = {}
    for n, a in enumerate(attempts, 1):
        for tid, res in loads(a.topic_results, {}).items():
            hist.setdefault(int(tid), []).append((a.id, n, res))
    return attempts, hist


_ORDER = {"Weak": 0, "Medium": 1, "Untested": 2, "Strong": 3}


def compute_gap_report(db, user_id: int):
    topics = _top_topics(db, user_id)
    attempts, hist = _history(db, user_id)
    rows = []
    for t in topics:
        freq = t.past_paper_frequency or 0
        h = hist.get(t.id, [])
        base = {"id": t.id, "name": t.name, "past_paper_frequency": freq, "subtopics": _sub_names(db, t.id),
                "attempts": len(h), "previous_accuracy_pct": None, "trend": None, "review": []}
        if h:
            aid, _, res = h[-1]
            cls = classify_topic_gap(res["correct"], res["total"], freq)
            base.update(cls, correct=res["correct"], total=res["total"], reason=res["reason"])
            if len(h) >= 2:
                prev = round(100 * h[-2][2]["accuracy"], 1)
                base["previous_accuracy_pct"] = prev
                base["trend"] = round(cls["accuracy_pct"] - prev, 1)
            missed = (db.query(QuizQuestion).filter(QuizQuestion.attempt_id == aid, QuizQuestion.topic_id == t.id,
                                                    QuizQuestion.score < 1).all())
            base["review"] = [{"citation": c, "section": s} for c, s in
                              dict.fromkeys((m.citation, m.section) for m in missed)]
        else:
            weak = freq > 0  # unattempted but exam-relevant => treated as Weak
            base.update(accuracy=0.0, accuracy_pct=None, correct=0, total=0,
                        status="Weak" if weak else "Untested", badge_color="red" if weak else "gray",
                        priority_score=round(1.0 * (1 + freq * 0.2), 2),
                        reason=(f"Not tested yet. It appears in {freq} past-paper question(s)." if weak
                                else "Not tested yet."))
        rows.append(base)
    rows.sort(key=lambda r: (_ORDER[r["status"]], -r["priority_score"]))
    summary = {k.lower(): sum(1 for r in rows if r["status"] == k) for k in _ORDER}
    return {"summary": summary, "topics": rows, "attempts": len(attempts)}


# =========================================================================== adaptive revision plan
def latest_plan_row(db, user_id: int):
    return db.query(RevisionPlan).filter_by(user_id=user_id).order_by(RevisionPlan.id.desc()).first()


def build_plan(db, user_id: int, days: int, hours_per_day: float):
    report = compute_gap_report(db, user_id)
    prev = latest_plan_row(db, user_id)
    prev_names = {t["name"] for t in loads(prev.plan_json, {}).get("topics", [])} if prev else set()
    attempts, _ = _history(db, user_id)

    cap = max(UNIT, int(hours_per_day * 60 // UNIT * UNIT))
    total = cap * days
    cand = sorted([t for t in report["topics"] if t["status"] in ("Weak", "Medium")],
                  key=lambda t: -t["priority_score"])
    not_diagnosed = [t["name"] for t in report["topics"] if t["status"] == "Untested"]
    mastered = [t["name"] for t in report["topics"] if t["status"] == "Strong"]
    dropped = []
    while cand and len(cand) * MIN_SLOT > total:
        dropped.append(cand.pop()["name"])

    alloc = {}
    if cand:
        remaining = total - MIN_SLOT * len(cand)
        wsum = sum(t["priority_score"] for t in cand) or 1.0
        for t in cand:
            extra = int(remaining * t["priority_score"] / wsum // UNIT * UNIT)
            alloc[t["id"]] = min(MIN_SLOT + extra, MAX_SLOT)

    # retrieval (Stage A) for the "read these sections" pointers; generation (Stage B) for the focus text
    reads = {}
    for t in cand:
        blocks = rag.retrieve_relevant(user_id, f"{t['name']}: {', '.join(t['subtopics'])}", "study_material", 3)
        reads[t["id"]] = list(dict.fromkeys(
            f"{b['citation']}" + (f" ({b['section']})" if b["section"] else "") for b in blocks))
    focus = rag.plan_focus([{"id": t["id"], "topic": t["name"], "status": t["status"],
                             "accuracy_pct": t["accuracy_pct"], "reason": t["reason"], "read": reads[t["id"]]}
                            for t in cand])

    day_rows = [{"day": d + 1, "slots": [], "minutes": 0} for d in range(days)]
    di = 0
    for t in cand:
        left, part = alloc[t["id"]], 0
        while left > 0 and di < days:
            room = cap - day_rows[di]["minutes"]
            if room < 10:
                di += 1
                continue
            m = min(room, left)
            part += 1
            day_rows[di]["slots"].append({
                "type": "topic", "topic_id": t["id"], "topic": t["name"], "status": t["status"],
                "minutes": m, "priority_score": t["priority_score"], "part": part,
                "focus": focus[t["id"]], "read": reads[t["id"]], "reason": t["reason"]})
            day_rows[di]["minutes"] += m
            left -= m
            if day_rows[di]["minutes"] >= cap:
                di += 1
    if cand:
        for d in day_rows:
            rest = cap - d["minutes"]
            if rest >= 15:
                d["slots"].append({"type": "review", "topic": "Re-test and review",
                                   "minutes": rest // UNIT * UNIT or rest,
                                   "focus": "Retake the diagnostic quiz on your weakest topics and re-read what you missed.",
                                   "read": [], "status": None})
                d["minutes"] += rest // UNIT * UNIT or rest
    else:
        day_rows = []

    removed = sorted(n for n in prev_names if n in mastered)
    plan = {"days": day_rows, "dropped_for_time": dropped, "not_diagnosed": not_diagnosed, "mastered": mastered,
            "topics": [{"id": t["id"], "name": t["name"], "status": t["status"], "minutes": alloc[t["id"]]} for t in cand],
            "changes": {"removed_as_mastered": removed,
                        "newly_added": sorted(t["name"] for t in cand if prev and t["name"] not in prev_names)},
            "total_minutes": total, "mode": _mode(),
            "message": ("" if cand else "Nothing to revise yet. Take a diagnostic quiz first, or every tested topic is already Strong.")}
    row = RevisionPlan(user_id=user_id, version=(prev.version + 1) if prev else 1, days=days,
                       hours_per_day=hours_per_day, based_on_attempt=attempts[-1].id if attempts else None,
                       plan_json=dumps(plan))
    db.add(row)
    db.commit()
    return _plan_out(row, len(attempts))


def _plan_out(row: RevisionPlan, n_attempts: int):
    return {"id": row.id, "version": row.version, "days_requested": row.days, "hours_per_day": row.hours_per_day,
            "based_on_attempt": n_attempts, "created_at": iso(row.created_at), **loads(row.plan_json, {})}


def get_plan(db, user_id: int):
    row = latest_plan_row(db, user_id)
    if not row:
        return None
    attempts, _ = _history(db, user_id)
    return _plan_out(row, len(attempts))


# =========================================================================== progress
def progress(db, user_id: int):
    attempts, hist = _history(db, user_id)
    names = {t.id: t.name for t in _top_topics(db, user_id)}
    series = [{"topic_id": tid, "topic": names[tid],
               "points": [{"attempt": n, "accuracy_pct": round(100 * r["accuracy"], 1)} for _, n, r in h]}
              for tid, h in hist.items() if tid in names]
    return {"attempts": [{"n": n, "id": a.id, "score_pct": a.score_pct, "correct": a.correct, "total": a.total,
                          "date": iso(a.submitted_at)} for n, a in enumerate(attempts, 1)],
            "topics": series,
            "improvement": round(attempts[-1].score_pct - attempts[0].score_pct, 1) if len(attempts) >= 2 else None}
