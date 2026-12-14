"""Descriptive, paired analysis of C-ReD academic writing. Python 3.10+, no network."""
import argparse
import csv
import hashlib
import io
import json
import math
import re
import statistics as st
import unicodedata
from collections import Counter, defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
CATEGORIES = ("abstract", "introduction")
# Each indicator denotes at least one lexical match. This is not a blacklist.
PATTERNS = {
    "opening": r"^(随着|近年来|在当前|在当今|在全球|在我国|当前[,，]|近些年来)",
    "gap": r"研究空白|研究不足|鲜有研究|尚未充分|尚未得到充分|有待进一步|仍有待|仍存在不足",
    "significance": r"重要意义|重要价值|理论意义|实践意义|现实意义|提供.{0,8}(参考|借鉴|启示|依据|支撑)",
    "enumeration": r"首先|其次|再次|最后|一方面|另一方面",
    "link": r"此外|因此|然而|与此同时|总而言之|综上所述|总之|由此可见",
    "paired_frame": r"不[仅但].{0,38}(而且|还|也)|既.{1,35}又",
    "purpose": r"本文旨在|本研究旨在|旨在探讨|旨在研究|旨在分析",
    "evidence": r"研究(发现|表明|结果显示)|结果(表明|显示)|实证(结果|分析表明)",
}
NAMES = tuple(PATTERNS) + ("mean_sentence", "comma_density", "repeat_start")


def compact(text):
    return "".join(text.split())


def canonical(text):
    return compact(unicodedata.normalize("NFKC", text))


def digest(data):
    return hashlib.sha256(data).hexdigest()


def features(text):
    """Proximity features only: no topic, year, digits, citations or length as predictors."""
    t = compact(text)
    if not t:
        raise ValueError("Blank text")
    sentences = [s for s in re.split(r"[。！？!?]+", t) if s]
    if not sentences:
        raise ValueError("Empty after sentence splitting")
    starts = [s[:2] for s in sentences if len(s) >= 2]
    return tuple(int(bool(re.search(p, t))) for p in PATTERNS.values()) + (
        st.fmean(map(len, sentences)),
        (t.count("，") + t.count(",")) * 100 / len(t),
        (len(starts) - len(set(starts))) / max(1, len(starts)),
    )


def read_source(folder):
    sources = json.loads((HERE / "sources.json").read_text("utf-8"))
    by_author = {}
    for name, expected in sources["sha256"].items():
        data = (folder / name).read_bytes()
        if digest(data) != expected:
            raise ValueError(f"SHA-256 mismatch: {name}. Use original bytes, not CRLF checkout.")
        author = name[len("CReD_paper_"):-4]
        label = "1" if author == "human" else "0"
        rows = list(csv.DictReader(io.StringIO(data.decode("utf-8-sig"), newline="")))
        for row in rows:
            if (row["label"] != label or row["attribution"] != author
                    or len(row["text"]) != int(row["length"]) or not compact(row["text"])):
                raise ValueError(f"Unexpected metadata: {name}")
        by_author[author] = rows
    h = by_author.pop("human")
    humans = {r["id"]: r for r in h}
    keys = {(canonical(r["paper_title"]), r["category"]) for r in h}
    titles = sorted({k[0] for k in keys}, key=lambda t: digest(t.encode("utf-8")))
    if len(h) != len(humans) or len(titles) != 500 or len(keys) != len(h) or len(keys) != 1000:
        raise ValueError("Unexpected title or category duplicates")
    held = frozenset(titles[:100])
    groups = defaultdict(list)
    seen = {}
    exact = Counter()
    for model, rows in {"human": h, **by_author}.items():
        ids = set()
        for row in rows:
            oid = row["id"] if model == "human" else row["original_id"]
            ref = humans[oid]
            if oid in ids or any(row[k] != ref[k] for k in ("paper_title", "keyword", "category")):
                raise ValueError(f"Mismatched pair: {model}:{oid}")
            ids.add(oid)
            title, section = canonical(ref["paper_title"]), ref["category"]
            text, htext = row["text"], ref["text"]
            key = digest(canonical(text).encode("utf-8"))
            if seen.setdefault(key, title) != title:
                raise ValueError("Cross-title exact text leakage")
            if model == "human":
                continue
            if text == htext:
                exact[model + ":" + section] += 1
            if section not in CATEGORIES:
                raise ValueError("Unknown section")
            groups[title in held, section].append(
                (title, model, len(compact(htext)), len(compact(text)), features(htext), features(text))
            )
    return groups, {
        "titles": len(titles), "human": len(h), "generated": sum(map(len, by_author.values())),
        "distinct_texts": len(seen), "identical_to_human": dict(exact),
        "year_counts_human_sections": dict(Counter(row["year"] for row in h)),
        "model_counts": {model: len(rs) for model, rs in by_author.items()},
    }


def by_title(rows):
    out = defaultdict(list)
    for r in rows:
        out[r[0]].append(r)
    return out


def vector_mean(vectors):
    return [st.fmean(col) for col in zip(*vectors)]


def profile(rows):
    if not rows:
        raise ValueError("Empty comparison")
    # First average models within each article. Then average articles (unit weight).
    groups = by_title(rows)
    def mean(arm):
        return vector_mean([vector_mean([(r[arm-2], *r[arm]) for r in group])
                            for group in groups.values()])
    reference, generated = mean(4), mean(5)
    return {
        "titles": len(groups),
        "pairs": len(rows),
        "features": {name: [round(a, 6), round(b, 6), round(b - a, 6)]
                     for name, a, b in zip(("length", *NAMES), reference, generated)}
    }


def matched(rows):
    return [r for r in rows if 10 * max(r[2], r[3]) <= 11 * min(r[2], r[3])]


def train(rows):
    """Projection on the mean standardized matched difference; each title gets unit weight."""
    groups = by_title(rows)
    paired = [(group[0][4], vector_mean([r[5] for r in group])) for group in groups.values()]
    delta = vector_mean([[b - a for a, b in zip(x, y)] for x, y in paired])
    pooled = [v for pair in paired for v in pair]
    center = vector_mean(pooled)
    sd = [max(st.pstdev(col), 0.05) for col in zip(*pooled)]
    # Diagonal discriminant direction. No tuning, no text-source probability.
    weights = [d / (s*s) for d, s in zip(delta, sd)]
    norm = sum(d*w for d, w in zip(delta, weights))
    if norm <= 0:
        raise ValueError("No measurable training contrast")
    return center, [w/norm for w in weights]


def score(model, vector):
    center, weights = model
    return sum((x-m)*w for x, m, w in zip(vector, center, weights))


def evaluate(rows, model):
    groups = by_title(rows)
    rank, margins, counts = [], [], Counter()
    for group in groups.values():
        diffs = [score(model, r[5]) - score(model, r[4]) for r in group]
        for d in diffs:
            counts["higher" if d > 0 else "lower" if d < 0 else "tie"] += 1
        rank.append(st.fmean(1 if d > 0 else 0 if d < 0 else .5 for d in diffs))
        margins.append(st.fmean(diffs))
    return {"titles": len(groups), "pairs":len(rows), "raw_pairs":dict(counts),
            "title_weighted_pair_rank": round(st.fmean(rank), 6),
            "title_weighted_margin": round(st.fmean(margins), 6)}


def analyze(folder):
    groups, audit = read_source(folder)
    results = {"audit": audit, "development": {}, "held_out": {}}
    models = []
    for section in CATEGORIES:
        dev, test = groups[False, section], groups[True, section]
        estimator = train(matched(dev))
        models.append(estimator)
        for name, choose in (("all", list), ("similar_length", matched)):
            key = section + ":" + name
            selected = choose(dev)
            details = {g: profile([r for r in selected if r[1] == g]) for g in audit["model_counts"]}
            results["development"][key] = {"summary": profile(selected), "by_model": details}
            cases = choose(test)
            results["held_out"][key] = {
                "summary": evaluate(cases, estimator),
                "by_model": {g: evaluate([r for r in cases if r[1] == g], estimator)
                             for g in audit["model_counts"] if any(r[1] == g for r in cases)},
            }
    return results, models


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("folder", type=Path, help="Directory with upstream academic CSV files")
    args = p.parse_args()
    print(json.dumps(analyze(args.folder)[0], ensure_ascii=False, indent=2))
