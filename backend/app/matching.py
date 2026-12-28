"""Explainable mentor-matching algorithm (no external ML service needed).

score = weighted sum of 7 interpretable signals, each in [0, 1]:
  skill        how well the mentor's TAUGHT skills cover what I want to LEARN. Uses a skill-relatedness
               graph LEARNED FROM THE DATA (skills taught together by the same mentors are related,
               cosine of mentor sets) + shared word tokens, so "Deep Learning" helps a "Machine Learning" seeker.
  text         TF-IDF cosine between my goals (learn tags + free-text interests) and the mentor's skills + bio
  reciprocal   can I teach what THEY want to learn? (true skill *exchange*)
  rating       Bayesian-smoothed average review rating (new mentors are not punished or over-rewarded)
  experience   log-scaled number of completed sessions taught
  availability overlap of free time windows (weekday / weekend / morning / afternoon / evening)
  university   same campus bonus
The breakdown is returned with every match so the UI can show *why* someone was recommended.
"""
import math
import re
from collections import Counter, defaultdict
from dataclasses import dataclass, field

WEIGHTS = {"skill": .34, "text": .18, "reciprocal": .14, "rating": .14, "experience": .06, "availability": .08, "university": .06}
ALIASES = {"ml": "machine learning", "dl": "deep learning", "js": "javascript", "ts": "typescript", "dsa": "data structures",
           "ds": "data science", "py": "python", "ai": "artificial intelligence", "reactjs": "react", "react.js": "react",
           "node": "node.js", "nodejs": "node.js", "cpp": "c++", "ui": "ui design", "ux": "ui design"}
STOP = set("the and for want learn to i a an of in with my is am how about like some get better at on it be can who that this "
           "into out up me really very more much want wants looking interested start started getting also have has".split())
PRIOR_RATING, PRIOR_WEIGHT = 4.0, 3


@dataclass
class Profile:
    id: int
    name: str = ""
    teach: list = field(default_factory=list)
    learn: list = field(default_factory=list)
    interests: str = ""
    bio: str = ""
    availability: str = ""
    university: str = ""
    avg_rating: float | None = None
    n_reviews: int = 0
    taught: int = 0


def profile_of(user):
    st = user.stats()
    return Profile(user.id, user.name, [s.name for s in user.skills], [s.name for s in user.learn_skills], user.interests or "",
                   user.bio or "", user.availability or "", user.university or "", st["avg_rating"], st["review_count"], st["sessions_taught"])


# ---------- text helpers ----------
def norm_skill(s):
    s = re.sub(r"\s+", " ", (s or "").strip().lower())
    return ALIASES.get(s, s)


def _stem(w):
    for suf in ("ing", "ers", "er", "ed", "es", "s"):
        if len(w) > len(suf) + 3 and w.endswith(suf):
            return w[: -len(suf)]
    return w


def tokens(text):
    return [_stem(w) for w in re.findall(r"[a-z0-9+#.]{2,}", (text or "").lower()) if w not in STOP]


# ---------- relatedness graph learned from data ----------
class SkillGraph:
    def __init__(self, profiles):
        self.teachers = defaultdict(set)
        for p in profiles:
            for s in p.teach:
                self.teachers[norm_skill(s)].add(p.id)

    def sim(self, a, b):
        a, b = norm_skill(a), norm_skill(b)
        if a == b:
            return 1.0
        ta, tb = self.teachers.get(a, set()), self.teachers.get(b, set())
        co = len(ta & tb) / math.sqrt(len(ta) * len(tb)) if ta and tb else 0.0
        wa, wb = set(tokens(a)), set(tokens(b))
        shared = len(wa & wb) / max(1, min(len(wa), len(wb))) if wa and wb else 0.0
        return max(0.8 * co, 0.35 * shared)


def _coverage(graph, wants, offers):
    """For each wanted skill, best similarity among offered skills; averaged over up to 3 wants."""
    if not wants or not offers:
        return 0.0, []
    bests = []
    for w in wants:
        score, via = max(((graph.sim(w, o), o) for o in offers), key=lambda x: x[0])
        bests.append((score, w, via))
    bests.sort(reverse=True)
    top = bests[:3]
    return min(1.0, sum(b[0] for b in top) / min(len(wants), 3)), [(w, v, round(s, 2)) for s, w, v in top if s > 0.15]


# ---------- TF-IDF ----------
def _tfidf_cosine(query_tokens, docs):
    """docs: {id: tokens}. Returns {id: cosine} with IDF computed over the doc corpus."""
    n = len(docs)
    df = Counter(t for toks in docs.values() for t in set(toks))
    idf = lambda t: math.log((1 + n) / (1 + df.get(t, 0))) + 1
    q = Counter(query_tokens)
    qv = {t: c * idf(t) for t, c in q.items()}
    qn = math.sqrt(sum(v * v for v in qv.values())) or 1.0
    out = {}
    for pid, toks in docs.items():
        dv = {t: c * idf(t) for t, c in Counter(toks).items()}
        dn = math.sqrt(sum(v * v for v in dv.values())) or 1.0
        out[pid] = sum(v * dv.get(t, 0) for t, v in qv.items()) / (qn * dn)
    return out


_WINDOWS = {"weekday": r"weekday|mon|tue|wed|thu|fri", "weekend": r"weekend|sat|sun",
            "morning": r"morning", "afternoon": r"afternoon", "evening": r"evening|night"}


def windows(text):
    t = (text or "").lower()
    return {k for k, rx in _WINDOWS.items() if re.search(rx, t)}


def bayes_rating(avg, n):
    return (PRIOR_WEIGHT * PRIOR_RATING + (avg or 0) * n) / (PRIOR_WEIGHT + n)


# ---------- main entry ----------
def rank(me, candidates, top=5, graph=None):
    """Returns list of dicts: {id, score (0-100), breakdown, matched, mutual, reasons} sorted best first."""
    wants = [norm_skill(s) for s in me.learn] or []
    if not wants and not (me.interests or "").strip():
        return []
    graph = graph or SkillGraph(candidates)
    # free-text goals can also name known skills ("I want to do ML") -> promote to wants
    text_l = (me.interests or "").lower()
    for sk in graph.teachers:
        if len(sk) > 2 and re.search(r"\b" + re.escape(sk) + r"\b", text_l) and sk not in wants:
            wants.append(sk)
    q_tokens = [t for s in me.learn for t in tokens(s) * 2] + tokens(me.interests)
    docs = {c.id: [t for s in c.teach for t in tokens(s) * 3] + tokens(c.bio) for c in candidates}
    text_sim = _tfidf_cosine(q_tokens, docs) if q_tokens else {}
    my_win, my_teach = windows(me.availability), [norm_skill(s) for s in me.teach]
    my_disp = {norm_skill(x): x for x in me.teach}
    want_disp = {norm_skill(x): x for x in me.learn}
    results = []
    for c in candidates:
        if c.id == me.id:
            continue
        skill, matched = _coverage(graph, wants, [norm_skill(s) for s in c.teach])
        recip, mutual = _coverage(graph, [norm_skill(s) for s in c.learn], my_teach)
        disp = {norm_skill(x): x for x in c.teach}
        their_want = {norm_skill(x): x for x in c.learn}
        their_win = windows(c.availability)
        avail = len(my_win & their_win) / len(my_win | their_win) if (my_win | their_win) else 0.0
        comps = {
            "skill": skill, "text": min(1.0, text_sim.get(c.id, 0.0) * 1.6), "reciprocal": recip,
            "rating": (bayes_rating(c.avg_rating, c.n_reviews) - 1) / 4,
            "experience": min(1.0, math.log1p(c.taught) / math.log1p(15)),
            "availability": avail, "university": 1.0 if me.university and me.university == c.university else 0.0,
        }
        if comps["skill"] < 0.15 and comps["text"] < 0.12:  # not relevant to my goals at all
            continue
        score = sum(WEIGHTS[k] * v for k, v in comps.items())
        results.append({"id": c.id, "score": round(100 * score, 1),
                        "breakdown": {k: round(v, 2) for k, v in comps.items()},
                        "matched": [{"want": want_disp.get(w, w), "via": disp.get(v, v), "sim": s} for w, v, s in matched],
                        "mutual": [{"they_want": their_want.get(w, w), "you_teach": my_disp.get(v, v)} for w, v, s in mutual if s >= 0.5],
                        "shared_windows": sorted(my_win & their_win), "avg_rating": c.avg_rating, "n_reviews": c.n_reviews})
    results.sort(key=lambda r: -r["score"])
    return results[:top]


def reason_text(m):
    """Deterministic, grounded explanation built only from the real breakdown."""
    parts = []
    if m["matched"]:
        best = m["matched"][0]
        parts.append(f"Teaches {best['via']}" + ("" if best["sim"] >= .95 else f" (closely related to {best['want']})"))
    if m["mutual"]:
        parts.append(f"wants to learn {m['mutual'][0]['you_teach']}, which you teach")
    if m["avg_rating"] and m["n_reviews"] >= 2:
        parts.append(f"rated {m['avg_rating']:.1f}★")
    if m["shared_windows"]:
        parts.append(f"free {m['shared_windows'][0]}s like you")
    text = "; ".join(parts) or "Their profile matches your goals"
    return text[0].upper() + text[1:] + "."


def keyword_baseline(me, candidates, top=5):
    """Naive baseline for evaluation: count exact word overlap, no relatedness/TF-IDF/rating."""
    want = set(tokens(me.interests)) | {t for s in me.learn for t in tokens(s)}
    scored = [(len(want & {t for s in c.teach for t in tokens(s)}), c.id) for c in candidates if c.id != me.id]
    return [i for s, i in sorted(scored, key=lambda x: -x[0]) if s > 0][:top]
