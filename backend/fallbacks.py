"""Deterministic fallbacks used when no Gemini key is configured (or an LLM call fails).

They keep the whole app demo-able offline. They only ever use text that was retrieved from the
student's own material, so the grounding rule still holds.
"""
import random
import re

from llm import STOP, text_tokens


# --------------------------------------------------------------------------- syllabus parsing
_TITLE = re.compile(r"^(syllabus|course|subject|contents?|table of contents)\b", re.I)
_UNIT = re.compile(r"^(?:unit|module|chapter|topic|section|part|lesson)\s*[\w.]*\s*[:.\-–—]\s*(.+)$", re.I)
_SUBNUM = re.compile(r"^\d+\.\d+(?:\.\d+)*[.)]?\s+(.+)$")
_TOPNUM = re.compile(r"^(?:\d+|[IVX]+)[.)]\s+(.+)$")
_BULLET = re.compile(r"^[-*•–·]\s*(.+)$")


def parse_syllabus(text: str):
    topics, cur = [], None

    def add_top(name):
        nonlocal cur
        name = name.strip(" -:.")
        if name:
            cur = {"name": name, "subtopics": []}
            topics.append(cur)

    for raw in text.splitlines():
        if not raw.strip():
            continue
        indent = len(raw) - len(raw.lstrip())
        s = raw.strip()
        if not _UNIT.match(s) and len(s.split()) <= 8 and (
                _TITLE.match(s) or (cur is None and re.search(r"syllabus|curriculum|course outline|contents", s, re.I))):
            continue  # document title, not a topic
        if m := _UNIT.match(s):
            add_top(m.group(1))
        elif m := _SUBNUM.match(s):
            (cur["subtopics"].append(m.group(1).strip()) if cur else add_top(m.group(1)))
        elif m := _TOPNUM.match(s):
            add_top(m.group(1))
        elif m := _BULLET.match(s):
            (cur["subtopics"].append(m.group(1).strip()) if cur else add_top(m.group(1)))
        elif indent >= 2 and cur:
            cur["subtopics"].append(s)
        else:
            add_top(s)

    # "Thermodynamics: first law, second law" -> name + subtopics
    for t in topics:
        m = re.match(r"^([^:–—-]{3,60}?)\s*(?::|–|—| - )\s*(.+)$", t["name"])
        if m and re.search(r"[,;]", m.group(2)):
            t["name"] = m.group(1).strip()
            t["subtopics"] = [p.strip() for p in re.split(r"[,;]", m.group(2)) if p.strip()] + t["subtopics"]
    seen, out = set(), []
    for t in topics:
        key = t["name"].lower()
        if key in seen:
            continue
        seen.add(key)
        t["subtopics"] = list(dict.fromkeys(t["subtopics"]))[:12]
        out.append(t)
    return out[:40]


# --------------------------------------------------------------------------- past paper questions
_QSTART = re.compile(r"^\s*(?:Q(?:uestion)?\.?\s*)?(\d{1,2})\s*[.):\-]\s+(.*)", re.I)
_MARKS = re.compile(r"[\[(]\s*\d+\s*(?:marks?|m)\s*[\])]", re.I)


def extract_past_questions(text: str):
    qs, cur = [], []
    for line in text.splitlines():
        m = _QSTART.match(line)
        if m:
            if cur:
                qs.append(" ".join(cur))
            cur = [m.group(2).strip()]
        elif cur and line.strip() and not re.match(r"^\s*(section|part|paper|time|max|total|instructions?)\b", line, re.I):
            cur.append(line.strip())
    if cur:
        qs.append(" ".join(cur))
    out = []
    for q in qs:
        q = _MARKS.sub("", q).strip()
        if len(q) >= 12:
            out.append(q)
    return out


# --------------------------------------------------------------------------- sentences
def sentences(text: str, min_words: int = 6, max_words: int = 45):
    parts = re.split(r"(?<=[.!?])\s+", re.sub(r"\s+", " ", text).strip())
    return [p.strip() for p in parts if min_words <= len(p.split()) <= max_words]


def _terms(sentence: str):
    words = re.findall(r"[A-Za-z][A-Za-z\-']{4,}", sentence)
    return [w for w in words if w.lower() not in STOP]


# --------------------------------------------------------------------------- question generation
def cloze_questions(topic: str, blocks, n_mcq: int = 2, n_short: int = 1):
    """Fill-in-the-blank MCQs + one 'explain' question built ONLY from the retrieved blocks."""
    topic_stems = set(text_tokens(topic))
    topic_words = {w.lower() for w in re.findall(r"[A-Za-z]+", topic)}
    cands, seen = [], set()
    for bi, b in enumerate(blocks):
        for s in sentences(b["content"]):
            if s.lower() in seen:
                continue
            seen.add(s.lower())
            cands.append((-len(topic_stems & set(text_tokens(s))), bi, len(cands), s))
    cands.sort()
    pool = {}
    for b in blocks:
        for w in _terms(b["content"]):
            pool.setdefault(w.lower(), w)

    questions = []
    for _, bi, _, s in cands:
        if len(questions) >= n_mcq:
            break
        terms = _terms(s)
        if not terms:
            continue
        terms.sort(key=lambda w: (w.lower() in topic_words, -len(w)))
        ans = terms[0]
        in_sentence = {t.lower() for t in terms}
        stem = ans.lower()[:5]
        dist = [pool[k] for k in sorted(pool, key=lambda k: (abs(len(k) - len(ans)), k))
                if k not in in_sentence and k != ans.lower() and not k.startswith(stem)][:3]
        if len(dist) < 3:
            continue
        opts = [ans] + dist
        random.Random(len(s) * 31 + bi).shuffle(opts)
        blanked = re.sub(rf"\b{re.escape(ans)}\b", "_____", s, count=1, flags=re.I)
        questions.append({"type": "mcq", "question": f"Fill in the blank: {blanked}", "options": opts,
                          "correct_answer": "ABCD"[opts.index(ans)],
                          "explanation": f'The material states: "{s}"', "source_index": bi})
    if n_short and blocks:
        sents = sentences(blocks[0]["content"], 5) or sentences(blocks[0]["content"], 3)
        if sents:
            label = blocks[0].get("section") or topic
            questions.append({"type": "short",
                              "question": f'In your own words, explain what your material says about "{label}".',
                              "options": [], "correct_answer": " ".join(sents[:2]),
                              "explanation": "Model answer taken from your material.", "source_index": 0})
    return questions


# --------------------------------------------------------------------------- grading helpers
def overlap_grade(student: str, model_answer: str) -> str:
    s, m = set(text_tokens(student or "")), set(text_tokens(model_answer or ""))
    if not s or not m:
        return "incorrect"
    recall = len(s & m) / len(m)
    return "correct" if recall >= 0.5 else "partial" if recall >= 0.22 else "incorrect"


def default_feedback(item: dict, verdict: str) -> str:
    src = f" (Source: {item.get('citation')})" if item.get("citation") else ""
    if item["type"] == "mcq":
        letter = item["correct_answer"].strip().upper()[:1]
        try:
            text = item["options"]["ABCD".index(letter)]
        except Exception:
            text = ""
        head = "Correct." if verdict == "correct" else f"Not quite. The correct answer is {letter}) {text}."
        return f"{head} {item.get('explanation', '')}{src}".strip()
    if verdict == "correct":
        return f"Good answer, it matches your material.{src}"
    lead = "Partly right, but some key points are missing." if verdict == "partial" else "This does not match your material."
    return f"{lead} Model answer: {item['correct_answer']}{src}"


def extractive_answer(query: str, blocks):
    """No-LLM 'explain' mode: return the most relevant sentences from the retrieved blocks."""
    q = set(text_tokens(query))
    scored = []
    for bi, b in enumerate(blocks):
        for s in sentences(b["content"], 4, 60):
            ov = len(q & set(text_tokens(s)))
            if ov:
                scored.append((ov, -bi, s, bi))
    scored.sort(reverse=True)
    top = scored[:3]
    if not top:
        return None, []
    top.sort(key=lambda x: (x[3]))
    return "From your material: " + " ".join(f"{s} [{bi + 1}]" for _, _, s, bi in top), sorted({bi + 1 for *_, bi in top})
