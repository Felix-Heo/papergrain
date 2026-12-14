"""Score a locked, complete set of rewrites on an independent prose projection."""
import argparse
from collections import defaultdict
from pathlib import Path
import json
import statistics as st

from study import CATEGORIES, analyze, compact, digest, features, score


def indexed(paths):
    out, hashes = {}, []
    for path in paths:
        payload = path.read_bytes()
        hashes.append(digest(payload))
        for line in payload.decode("utf-8-sig").splitlines():
            row = json.loads(line)
            k = row["id"]
            if not isinstance(k, str) or not k or k in out:
                raise ValueError("Missing or duplicated id")
            out[k] = row
    if not out:
        raise ValueError("Empty file")
    return out, hashes


def assess(text, section, models):
    # No source, intervention, sample split or other truth fields enter this function.
    x = features(text)
    if section in ("摘要", "abstract"):
        return score(models[0], x)
    if section in ("引言", "introduction"):
        return score(models[1], x)
    # No direct model for the other eight sections. Retain for exploratory transfer only.
    return st.fmean(score(model, x) for model in models)


def report(data):
    scores = [v-u for u, v, same, ok in data]
    counts = {"pairs": len(data), "unchanged": sum(same for u,v,same,ok in data),
              "within_length": sum(ok for u,v,same,ok in data),
              "lower": sum(d < -1e-10 for d in scores),
              "higher": sum(d > 1e-10 for d in scores),
              "tie": sum(abs(d) <= 1e-10 for d in scores)}
    stats = {"mean_before":st.fmean(r[0] for r in data), "mean_after":st.fmean(r[1] for r in data),
             "mean_change":st.fmean(scores), "median_change":st.median(scores)}
    return {**counts, **{k:round(x, 6) for k,x in stats.items()}}


def compare(models, before, after, meta_paths=(), private_truth=None):
    old, oldsha = indexed([before])
    new, newsha = indexed([after])
    if old.keys() != new.keys():
        raise ValueError("Mismatched id sets")
    pairs = {}
    for k, row in old.items():
        s, t, z = row["text"], new[k]["text"], row["section"]
        pairs[k] = (assess(s, z, models), assess(t, z, models), t == s,
                    9*len(compact(s)) <= 10*len(compact(t)) <= 11*len(compact(s)))
    stats = defaultdict(list)
    meta, metasha, truth = {}, [], {}
    if meta_paths:
        meta, metasha = indexed(meta_paths)
        if meta.keys() != pairs.keys() or any(meta[k]["text"] != old[k]["text"] for k in meta):
            raise ValueError("Source/split metadata mismatch")
    if private_truth:
        truth = json.loads(private_truth.read_text("utf-8"))
        if truth.keys() != pairs.keys() or any(
                digest(old[k]["text"].encode("utf-8")) != truth[k]["sha256"] for k in truth):
            raise ValueError("Private source lock failed")
    for k, pair in pairs.items():
        z = old[k]["section"]
        stats["all"].append(pair)
        stats["section:"+z].append(pair)
        zone = "in_genre" if z in ("摘要","引言",*CATEGORIES) else "transfer"
        stats[zone].append(pair)
        if meta:
            split, condition = meta[k]["split"], meta[k]["condition"]
            for name in (split, condition, split+":"+condition,split+":"+condition+":"+zone):
                stats[name].append(pair)
        if truth:
            name = "source:human" if truth[k]["source"] == "human" else "source:generated"
            stats[name].append(pair)
    return {"before_sha256":oldsha[0], "after_sha256":newsha[0], "meta_sha256":metasha,
            "summary": {key:report(v) for key,v in sorted(stats.items())}}


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("source_dir", type=Path)
    cli.add_argument("before", type=Path)
    cli.add_argument("after", type=Path)
    group = cli.add_mutually_exclusive_group()
    group.add_argument("--metadata", nargs="+", type=Path)
    group.add_argument("--truth", type=Path)
    a = cli.parse_args()
    _, fitted = analyze(a.source_dir)
    result = compare(fitted,a.before,a.after,a.metadata,a.truth)
    print(json.dumps(result, ensure_ascii=False, indent=2))
