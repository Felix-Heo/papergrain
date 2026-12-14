"""Compare the original, a separate routine edit and the skill on the same synthetic IDs."""
import argparse
import json
from pathlib import Path
from collections import defaultdict

from compare import indexed, report, assess
from study import analyze, compact

ROOT = Path(__file__).resolve().parent.parent


def table(fitted, corpus, ordinary, proposed, decisions=None):
    originals, a = indexed([corpus / "blind-inputs.jsonl"])
    baseline, b = indexed([ordinary])
    first, c = indexed([proposed])
    metadata, d = indexed([corpus / "dev.jsonl", corpus / "holdout.jsonl"])
    hashes = {"original":a, "ordinary":b, "skill":c, "metadata":d}
    if not (originals.keys() == baseline.keys() == first.keys() == metadata.keys()):
        raise ValueError("All arms must cover the same IDs")
    outcomes = {}
    if decisions is not None:
        outcomes, hashes["outcomes"] = indexed([decisions])
        if outcomes.keys() != originals.keys() or any(type(r["eligible"]) is not bool for r in outcomes.values()):
            raise ValueError("Incomplete or ambiguous eligibility")
    data = defaultdict(lambda: defaultdict(list))
    for k, row in originals.items():
        meta = metadata[k]
        if row["text"] != meta["text"] or row["section"] != meta["section"]:
            raise ValueError("Source differs from metadata")
        versions = {"original":row["text"], "ordinary":baseline[k]["text"], "skill":first[k]["text"]}
        scores = {v: assess(t, row["section"], fitted) for v, t in versions.items()}
        if outcomes:
            kept = "skill" if outcomes[k]["eligible"] else "original"
            versions["after_review"] = versions[kept]
            scores["after_review"] = scores[kept]
        for left, right in (("original","ordinary"), ("original","skill"), ("ordinary","skill"),
                            ("original","after_review"), ("ordinary","after_review")):
            if right not in versions:
                continue
            x,y = versions[left],versions[right]
            vector = (scores[left], scores[right], x==y,
                      9*len(compact(x)) <= 10*len(compact(y)) <= 11*len(compact(x)))
            for name in ("all", meta["split"], meta["split"]+":"+meta["condition"]):
                data[left+"->"+right][name].append(vector)
            if (outcomes and left == "original" and right == "after_review"
                    and meta["split"] == "holdout" and meta["condition"] == "draft"
                    and outcomes[k]["eligible"] and outcomes[k]["style"] == "win"):
                data[left+"->"+right]["holdout:draft:eligible_preferred"].append(vector)
    return {"sha256":hashes, "comparisons":{k:{g:report(rows) for g,rows in groups.items()}
                                             for k,groups in data.items()}}


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("source_dir", type=Path)
    p.add_argument("--corpus", type=Path, default=ROOT/"corpus")
    p.add_argument("--ordinary", type=Path, default=ROOT/"comparator"/"revised.jsonl")
    p.add_argument("--skill", type=Path, default=ROOT/"validation"/"run"/"proposed.jsonl")
    p.add_argument("--outcomes", type=Path, help="Optional separate analysis: revert rejected edits.")
    args = p.parse_args()
    _, fitted = analyze(args.source_dir)
    print(json.dumps(table(fitted, args.corpus, args.ordinary, args.skill, args.outcomes), indent=2))
