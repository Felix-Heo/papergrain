"""Optional negative domain-transfer check on three HC3-Chinese splits. No network."""
import argparse
import json
from collections import defaultdict
from pathlib import Path
import statistics as st
from compare import assess
from study import analyze, canonical, compact, digest

# Hello-SimpleAI/HC3-Chinese, revision 09a687b8dc164b89e7df95abf15df3b216bc31c2
HASHES = {
    "finance": "91251b749d645543f834012384554c753c2950db475e052508a469688fe82699",
    "open_qa": "ccac1bec153b57646ace3dbd4fdb677e7d66a789127119ffeab9ac56aa01df83",
    "psychology": "c8cd18b06c419f04ea1a7116896f2066c2fc9d9bf4ef6f9fe73f490498200963",
}


def evaluate_file(folder, group, models):
    data = (folder / (group + ".jsonl")).read_bytes()
    if digest(data) != HASHES[group]:
        raise ValueError("Source SHA-256 mismatch: "+group)
    items = defaultdict(lambda: ({}, {}))
    parsed = data.decode("utf-8").split("\n")
    total, counts = 0, [0, 0]
    for line in parsed:
        if not line.strip():
            continue
        row = json.loads(line)
        title = canonical(row["question"])
        if not title:
            raise ValueError("Blank question")
        total += 1
        for n, key in enumerate(("human_answers", "chatgpt_answers")):
            for text in row[key]:
                if not isinstance(text, str) or not compact(text):
                    continue
                counts[n] += 1
                if len(compact(text)) >= 80:
                    items[title][n].setdefault(canonical(text), text)
        _ = items[title]
    full, matched = [], []
    for hs, ms in items.values():
        if not hs or not ms:
            continue
        h = [(len(compact(t)), assess(t, "qa", models)) for t in hs.values()]
        m = [(len(compact(t)), assess(t, "qa", models)) for t in ms.values()]
        tests = [(u, v, 1 if y>x else 0 if y<x else .5) for u,x in h for v,y in m]
        full.append([r for _,_,r in tests])
        comparable = [r for u,v,r in tests if 10*max(u,v) <= 11*min(u,v)]
        if comparable:
            matched.append(comparable)
    def summary(groups):
        return {"questions":len(groups), "pairs":sum(map(len,groups)),
                "question_weighted_rank":round(st.fmean(st.fmean(g) for g in groups),6)}
    return {"raw_rows":total,"nonempty_human":counts[0],"nonempty_machine":counts[1],
            "distinct_questions":len(items),"at_least_80":summary(full),
            "at_least_80_and_similar_length":summary(matched)}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("cred_dir",type=Path)
    parser.add_argument("hc3_dir",type=Path)
    args = parser.parse_args()
    _, fitted = analyze(args.cred_dir)
    print(json.dumps({k:evaluate_file(args.hc3_dir, k, fitted) for k in HASHES},
                     indent=2,ensure_ascii=False))
