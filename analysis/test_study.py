"""Generated toy data only. Run python -B -m unittest test_study from analysis/."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from study import features, train, matched, evaluate, profile, canonical
from compare import compare


class StudyTests(unittest.TestCase):
    def test_length_inclusive_symmetric(self):
        rows=[("a","x",100,110),("b","y",110,100),("c","z",111,100)]
        self.assertEqual(matched(rows), rows[:2])

    def test_equally_weight_titles_not_model_outputs(self):
        a,b=features("本文旨在说明测度。"),features("以季度频率测量。")
        rows=[("A","x",10,10,b,a),("A","y",10,10,b,a),("B","x",10,10,a,b)]
        summary=profile(rows)
        self.assertEqual(summary["features"]["purpose"],[0.5,0.5,0.0])
        m=train(rows[:2])
        self.assertEqual(evaluate(rows,m)["title_weighted_pair_rank"],0.5)
        self.assertEqual(evaluate([("C","x",10,10,b,b)],m)["title_weighted_pair_rank"],0.5)

    def test_identity_and_missing_id(self):
        a,b=features("研究发现结果显著。"),features("记录涵盖三个季度。")
        m=train([("A","x",10,10,b,a)])
        with TemporaryDirectory() as tmp:
            p=Path(tmp)/"x.jsonl"
            q=Path(tmp)/"y.jsonl"
            row={"id":"a","section":"摘要","text":"这是一项独立的观察。"}
            p.write_text(json.dumps(row),encoding="utf-8")
            self.assertEqual(compare([m,m],p,p)["summary"]["all"]["tie"],1)
            q.write_text(json.dumps(dict(row,id="b")),encoding="utf-8")
            with self.assertRaises(ValueError):
                compare([m,m],p,q)
            q.write_text(p.read_text()+"\n"+p.read_text(),encoding="utf-8")
            with self.assertRaises(ValueError):
                compare([m,m],p,q)

    def test_canonical_title(self):
        self.assertEqual(canonical("Ｆ　Ｄ Ｉ"),canonical("FDI"))
