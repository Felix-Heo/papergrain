"""Verify the two pinned PE32 checkers against the original 64 CLI records."""
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
OLD = HERE.parent / "v3"
TOOLS = {
    "v3": (OLD / "frozen/scripts/check_revision.py",
           "7891029badbc7176a6327fe47ae898928e1c2416ef5b8372f06a66fa5e235dc5"),
    "A": (ROOT / "academic-prose-edit/scripts/check_revision.py",
          "84aa711035ce36cd9201e99d0629192fb50ac98f8b8f7b86d797b418e43aabe3"),
}
FIXTURES = {
    "cases.jsonl": "27359b0d32bb2826613135204bfa6c510c5ea3104f5e07c6f46a68389c2202ec",
    "DESIGN.md": "006301310c200d701043c4440d11493dc29f43a21eecf75ed6090a8d8c7d9881",
    "raw.jsonl": "e744d0f6f63a3b7c0cae04a0f62f9d5e1043819e2e836aa0eb7eb212311ae691",
}


def require(ok, message):
    if not ok:
        raise ValueError(message)


def check_files():
    for path, digest in list(TOOLS.values()) + [(HERE / k, v) for k, v in FIXTURES.items()]:
        require(sha256(path.read_bytes()).hexdigest() == digest, f"Changed: {path.name}")
    bundle = (OLD / "SKILL.sha256").read_bytes()
    require(sha256(bundle).hexdigest() == json.loads((OLD / "plan.json").read_bytes())["bundle"],
            "Historical manifest differs from the third-round plan")
    for line in bundle.decode().splitlines():
        expected, name = line.split()
        require(sha256((OLD / "frozen" / name).read_bytes()).hexdigest() == expected, name)


def read_rows(name):
    return [json.loads(line) for line in (HERE / name).read_bytes().splitlines()]


def replay(case, tag, record, work):
    script, digest = TOOLS[tag]
    uid = case["id"] + "/" + tag
    require(record["script_sha256"] == digest, "Wrong checker: " + uid)
    inputs = []
    for field in ("source", "revision"):
        text = case[field].encode("utf-8")
        require(sha256(text).hexdigest() == record[field + "_sha256"], "Input mismatch: " + uid)
        path = work / (field + ".txt")
        path.write_bytes(text)
        inputs.append(path)
    # No model, third-party service, optional terms, or automatic editing.
    p = subprocess.run([sys.executable, "-B", "-X", "utf8", str(script), *inputs, "--json"],
                       cwd=work, capture_output=True, timeout=15)
    require(not record["stderr"] and not p.stderr, "Unexpected stderr: " + uid)
    result = json.loads(p.stdout)
    require(result == json.loads(record["stdout"]), "Changed JSON result: " + uid)
    require(p.returncode == record["exit"] == result["exit_code"] in (0, 1, 2)
            and result["status"] == ("clean", "review", "blocked")[p.returncode],
            "Unexpected status: " + uid)
    require(all(path.read_bytes() == case[k].encode("utf-8")
                for path, k in zip(inputs, ("source", "revision"))), "Input modified: " + uid)
    return result["status"] == "blocked"


def main():
    check_files()
    rows = read_rows("cases.jsonl")
    records = read_rows("raw.jsonl")
    ledger = {(r["id"], r["version"]): r for r in records}
    keys = {(r["id"], tag) for r in rows for tag in TOOLS}
    require(len(rows) == 32 and len(keys) == len(records) == 64 and keys == set(ledger),
            "Incomplete cases or outputs")
    pairs = {}
    with TemporaryDirectory() as tmp:
        for row in rows:
            ident = row["id"]
            pair, arm = ident[:-1], ident[-1]
            require(arm in ("E", "H") and row["expected_hard"] == (arm == "H"), ident)
            pairs.setdefault(pair, {})[arm] = {
                tag: replay(row, tag, ledger[ident, tag], Path(tmp)) for tag in TOOLS
            }
    check_files()
    require(len(pairs) == 16 and all(set(v) == {"E", "H"} for v in pairs.values()),
            "Unpaired case")
    for tag in TOOLS:
        tp = sum(g["H"][tag] for g in pairs.values())
        fp = sum(g["E"][tag] for g in pairs.values())
        both = sum(g["H"][tag] and not g["E"][tag] for g in pairs.values())
        print(f"{tag}: H blocked {tp}/16, E blocked {fp}/16, both correct {both}/16")
    changed = [pair + arm for pair, g in pairs.items() for arm in ("E", "H")
               if g[arm]["v3"] != g[arm]["A"]]
    print("Changed hard alerts:", ", ".join(changed))
    print("Verified all 64 CLI results and the frozen v3 bundle.")


if __name__ == "__main__":
    main()
