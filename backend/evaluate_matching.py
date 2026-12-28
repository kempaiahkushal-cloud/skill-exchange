"""Offline evaluation: compares our matcher with random and keyword baselines.
Run:  python evaluate_matching.py            (prints a results table for the project report)
Ground truth: a mentor is 'relevant' if they teach any skill in the student's hidden goal domain.
Students often state their goal only as free text (never naming the skill), so exact keyword matching struggles."""
import math
import random
from app.datagen import generate
from app.matching import rank, keyword_baseline, SkillGraph

K = 5


def metrics(ranked, relevant):
    hits = [1 if i in relevant else 0 for i in ranked[:K]]
    p = sum(hits) / K
    r = sum(hits) / max(1, min(len(relevant), K))
    dcg = sum(h / math.log2(i + 2) for i, h in enumerate(hits))
    idcg = sum(1 / math.log2(i + 2) for i in range(min(len(relevant), K)))
    return p, r, (dcg / idcg if idcg else 0)


def evaluate(n=60, seed=7):
    profiles, truth = generate(n, seed)
    graph, rng = SkillGraph(profiles), random.Random(1)
    systems = {
        "Random": lambda me: rng.sample([p.id for p in profiles if p.id != me.id], K),
        "Keyword overlap": lambda me: keyword_baseline(me, profiles, K),
        "Our matcher": lambda me: [m["id"] for m in rank(me, profiles, K, graph)],
    }
    out = {}
    for name, fn in systems.items():
        rows = [metrics(fn(me), truth[me.id]) for me in profiles]
        out[name] = tuple(sum(r[i] for r in rows) / len(rows) for i in range(3))
    return out


if __name__ == "__main__":
    res = evaluate()
    print(f"{'System':<18}{'P@5':>8}{'Recall@5':>10}{'NDCG@5':>9}")
    for name, (p, r, n) in res.items():
        print(f"{name:<18}{p:>8.3f}{r:>10.3f}{n:>9.3f}")
