"""Sign-preservation examples are synthetic; this is not semantic scoring."""
from test_check_revision import compare, rules
import unittest

CHANGE = [
    ("估計變動負兩個百分點。", "估計變動兩個百分點。"),
    ("收益負三個百分點。", "收益三個百分點。"),
    ("回報負兩個基點。", "回報兩個基點。"),
    ("估计值负两百分点。", "估计值两百分点。"),
    ("净利润同比负12.5%。", "净利润同比正12.5%。"),
    ("样本期平均收益率为负的观测记录为：负3.4%。", "样本期平均收益率为负的观测记录为：3.4%。"),
    ("相对偏差负0.25。", "相对偏差0.25。"),
    ("全年回报负百分之五。", "全年回报百分之五。"),
    ("年化回报负五个百分点。", "年化回报五个百分点。"),
    ("估计结果为負三分之一。", "估计结果为三分之一。"),
    ("全年回报负5%，全年回报负5%。", "全年回报负5%，全年回报5%。"),
]
CONTROL = [
    ("估計變動負兩個百分點。", "估计变动负两个百分点。"),
    ("回報負兩個基點。", "回报负两个基点。"),
    ("估計值負三個百分點。", "估計值負三個百分點。"),
    ("企業擔負兩項任務。", "企業承擔兩項任務。"),
    ("该年回报为负5%。", "该年回报为负5%。"),
    ("全年回报负5%。", "全年回报負5％。"),
    ("回报负 5%。", "回报负5%。"),
    ("本期负债5万元。", "本期债务5万元。"),
    ("企业担负5项任务。", "企业承担5项任务。"),
    ("企业承负五项任务。", "企业承担五项任务。"),
    ("我们修正5个指标。", "我们调整5个指标。"),
    ("已修正百分之五的误差。", "已调整百分之五的误差。"),
]

class NegativeSignTests(unittest.TestCase):
    def test_negative_changes_raise_review(self):
        for before, after in CHANGE:
            for a,b in [(before,after),(after,before)]:
                with self.subTest(a=a,b=b):
                    self.assertIn("han_negative",rules(compare(a,b)))
    def test_controls_no_new_warning(self):
        for a,b in CONTROL:
            with self.subTest(a=a,b=b):
                self.assertNotIn("han_negative",rules(compare(a,b)))

    def test_cli_review(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory
        import subprocess, sys, json
        from test_check_revision import SCRIPT
        with TemporaryDirectory() as tmp:
            a,b=Path(tmp)/"source.txt",Path(tmp)/"revision.txt"
            a.write_text("全年回报负百分之五。",encoding="utf-8")
            b.write_text("全年回报百分之五。",encoding="utf-8")
            p=subprocess.run([sys.executable,"-B",str(SCRIPT),str(a),str(b),"--json"],capture_output=True,timeout=10)
            result=json.loads(p.stdout)
            self.assertEqual((p.returncode,result["status"]),(1,"review"))
            self.assertIn("han_negative", rules(result))
