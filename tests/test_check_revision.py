"""黑盒与单元测试。数据均为构造用例，不是实证结果或独立论文样本。"""
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "check_revision.py"
if not SCRIPT.is_file():
    SCRIPT = ROOT / "academic-prose-edit" / "scripts" / "check_revision.py"
spec = importlib.util.spec_from_file_location("check_revision", SCRIPT)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)
compare = module.compare


def rules(result):
    return {f["rule"] for f in result["findings"]}


class AcademicChecks(unittest.TestCase):
    def expect_block(self, rule, before, after, **kwargs):
        for a, b in [(before, after), (after, before)]:
            with self.subTest(before=a, after=b):
                result = compare(a, b, **kwargs)
                self.assertEqual(result["status"], "blocked", result)
                self.assertEqual(result["exit_code"], 2)
                self.assertIn(rule, rules(result), result)

    def test_numbers(self):
        for old, new in [
            ("−0.003", "+0.003"), ("-1.5", "1.5"), ("+.42", "-.42"),
            ("0.20", "0.2"), ("32,450", "32450"), ("４．８", "４．６"),
            ("3/4", "4/3"), ("三分之一", "三分之二"), ("1⁄3", "1⁄4"),
            ("1.25e-3", "1.25e+3"), ("-5.1E−8", "-5.1E−9"),
            ("1.2×10⁻³", "1.2×10³"), ("2×10^{-8}", "2×10^{8}"),
            ("≥0.6", ">0.6"), ("5±1", "5+1"), ("−0.05***", "−0.05**"),
        ]:
            self.expect_block("han_number" if "分之" in old else "number",
                              f"估计值为{old}。", f"估计值为{new}。")

    def test_ranges_and_intervals(self):
        for a, b in [
            ("2011—2018年", "2011年与2018年"), ("2010–2022年", "2010–2023年"),
            ("−8 至 −3", "−8 至 3"), ("3%～6%", "3%或6%"),
            ("2019-11-06", "2019-11-07"),
        ]:
            self.expect_block("number", a, b)
        self.expect_block("interval", "[−.24, .01]", "(−.24, .01]")
        self.expect_block("interval", "[−0.04, 0.12]%", "[−0.04, 0.12]个百分点")

    def test_units(self):
        for a, b in [
            ("8%", "8‰"), ("1个百分点", "1%"), ("1个基点", "1个百分点"),
            ("10亿美元", "10亿元"), ("1.4万元", "1.4亿元"),
            ("3百万人", "3千万人"), ("$19", "¥19"), ("RMB 12", "USD 12"),
            ("7平方公里", "7平方米"), ("15米", "15公里"), ("4小时", "4分钟"),
            ("3个月", "3个季度"), ("6个交易日", "6个工作日"),
        ]:
            self.expect_block("number", a, b)

    def test_chinese_decimal_and_basis_points_retain_the_entire_literal(self):
        for old, new in [
            ("百分之二点五", "百分之二点六"),
            ("一点五个百分点", "二点五个百分点"),
            ("十个基点", "六个基点"),
            ("二点三万元", "四点三万元"),
            ("二点三万元", "二点三亿元"),
            ("兩點五億美元", "兩點六億美元"),
            ("一點五個百分點", "二點五個百分點"),
            ("十個基點", "十一个基点"),
            ("千分之零点二", "万分之零点二"),
            ("百分之二点五〇", "百分之二点五"),
            ("负百分之二点五", "百分之二点五"),
            ("负两点三个基点", "两点三个基点"),
            ("二点五％", "三点五％"),
            ("一点五月", "二点五月"),
        ]:
            self.expect_block("han_number", f"估计值为{old}。", f"估计值为{new}。")
            x = next(f for f in compare(f"估计值为{old}。", f"估计值为{new}。")["findings"]
                     if f["rule"] == "han_number")
            self.assertEqual(x["missing"], {old: 1})
            self.assertEqual(x["added"], {new: 1})

    def test_chinese_decimal_keeps_occurrences_but_does_not_guess_unmarked_values(self):
        result = compare("甲组为百分之二点五，乙组为百分之二点五。",
                         "甲乙两组均为百分之二点五。")
        x = next(f for f in result["findings"] if f["rule"] == "han_number")
        self.assertEqual(x["missing"], {"百分之二点五": 1})
        self.assertEqual(x["added"], {})
        for left, right in [
            ("记下两点疑问，然后复核。", "记下三点疑问，然后复核。"),
            ("讨论安排在两点五分开始。", "讨论安排在三点五分开始。"),
            ("详见三点二小节。", "详见三点三小节。"),
            ("持有两点三万元资产。", "资产余额为两点三万元。"),
        ]:
            self.assertNotIn("han_number", rules(compare(left, right)))

    def test_numeric_mutation_grid(self):
        # A Cartesian product is a regression stress test, not a statistical sample.
        for sign in ("+", "-", "−", "±"):
            for number in ("12", "1,002", "3/4", "1e-2", ".51", "3×10⁻³"):
                for unit in ("%", "‰", "个百分点", "亿元", "bp", "个月"):
                    value = f"{number}{unit}"
                    self.expect_block("number", "估计值为" + sign + value, "估计值为" + value)

    def test_same_set_not_same_counts(self):
        result = compare("甲组为20%，乙组为20%。", "甲组和乙组均为20%。")
        item = next(x for x in result["findings"] if x["rule"] == "number")
        self.assertEqual(item["missing"], {"20%": 1})
        self.assertEqual(item["added"], {})

    def test_reordered_numbers_warn_instead_of_silent_acceptance(self):
        result = compare("农业为30%，工业为20%。", "工业为20%，农业为30%。")
        self.assertIn("number_order", rules(result))
        self.assertEqual(result["exit_code"], 1)

    def test_context_swap_warning(self):
        result = compare("净利率为5%，毛利率为20%。", "毛利率为5%，净利率为20%。")
        self.assertIn("binding", rules(result))
        self.assertEqual(result["exit_code"], 1)

    def test_math(self):
        for left, right in [
            ("$X_i + Y_i$", "$X_i - Y_i$"),
            ("$$A\n=B$$", "$$A\n=C$$"),
            (r"\(x/y\)", r"\(y/x\)"), (r"\[X^{t}\]", r"\[Y^{t}\]"),
            (r"\frac{a}{b}", r"\frac{b}{a}"),
            (r"\begin{align*}a=b\end{align*}", r"\begin{align*}a=c\end{align*}"),
        ]:
            self.expect_block("math", left, right)
        for a, b in [
            ("Y_it = α + βX_it", "Y_it = β + αX_it"),
            ("p < .01", "p > .01"), ("β=−2.4", "γ=−2.4"),
            ("R²=0.2", "R³=0.2"),
        ]:
            self.expect_block("inline", a, b)

    def test_citations(self):
        for a, b in [
            ("[11,13–15]", "[11,13,15]"), ("[^1]", "[1]"),
            ("（甲某，2020a；乙某，2021）", "（乙某，2020a；甲某，2021）"),
            ("(Doe et al., 2020)", "(Roe et al., 2020)"),
            (r"\citep{SmithA}", r"\citep{SmithB}"),
            (r"\ref{tab:a}", r"\ref{tab:b}"),
            ("10.1234/abc", "10.1234/abd"),
        ]:
            self.expect_block("citation", a, b)

    def test_narrative_author_year(self):
        for a, b in [
            ("赵某（2000）", "钱某（2000）"),
            ("李明和王伟（2020）", "张明和王伟（2020）"),
            ("Lee et al. (2017)", "Lee et al. (2017a)"),
            ("Smith & Li (2018)", "Brown & Li (2018)"),
            ("张明（2018）与李伟（2019）", "张明（2019）与李伟（2018）"),
        ]:
            self.expect_block("author_year", a, b)

    def test_quoted_text_including_titles(self):
        for a, b in [("“适度”", "“大幅”"), ("《统计年报》", "《统计年鉴》"),
                     ('"no effect"', '"no impact"')]:
            self.expect_block("quote", a, b)

    def test_markers(self):
        for a, b in [
            ("图2", "表2"), ("附图A.1", "附图B.1"), ("第（1）列", "第（1）行"),
            ("假说一", "假说二"), ("①", "②"), ("***", "**"),
            ("【此处插入表格】", "【此处插入图片】"), ("{{附录名}}", "{{作者名}}"),
        ]:
            self.expect_block("marker", a, b)

    def test_terms(self):
        for a, b in [("ln_value", "ln_cost"), ("GDP", "GNP"), ("DebtRatio", "DebtShare")]:
            self.expect_block("identifier", a, b)
        self.expect_block("term", "货币政策", "财政政策", terms=["货币政策"])
        self.expect_block("term", "因子 A+B", "因子 A-B", terms="A+B")
        self.assertIn("term_absent", rules(compare("甲乙", "甲乙", ["丙"])))
        self.assertEqual(compare("甲甲", "甲", ["甲", "甲"])["exit_code"], 2)

    def test_lexical_warnings(self):
        for rule, a, b in [
            ("negation", "结果并不显著", "结果相当显著"),
            ("inference", "二者相关", "二者存在因果关系"),
            ("direction", "比率提高", "比率降低"),
            ("scope", "仅部分企业", "全部企业"),
            ("role", "控制变量", "调节变量"),
            ("design", "行业层面聚类", "地区层面聚类"),
            ("lines", "甲\n乙", "甲乙"),
            ("control", "文本中的空格", "文本中的\u200b空格"),
        ]:
            with self.subTest(rule=rule):
                result = compare(a, b)
                self.assertEqual(result["exit_code"], 1, result)
                self.assertIn(rule, rules(result))

    def test_length_exact_inclusive_boundary(self):
        for length in (8, 9, 10, 11, 12):
            result = compare("甲" * 10, "乙" * length + "   ")
            self.assertEqual(result["lengths"]["revision"], length)
            self.assertEqual("length" in rules(result), length in (8, 12))

    def test_unchanged_or_simple_revision(self):
        for t in ["张某（2020）发现影响不显著，统计量为−0.07。",
                  "第一组有400家企业，其余企业分属3个行业。", r"式（1）：$Y_i=\beta X_i$。"]:
            self.assertEqual(compare(t, t)["exit_code"], 0)
        self.assertEqual(compare("本文考察银行信贷配置。", "本文分析银行信贷配置。")["exit_code"], 0)
        self.assertEqual(compare("估计值为 3 %。", "估计值为3%。")["exit_code"], 0)

    def test_intentionally_unresolved_meaning(self):
        # Same anchors and cues, changed subject: a clean result is NOT certification.
        result = compare("买方向卖方付款。", "卖方向买方付款。")
        self.assertEqual(result["exit_code"], 0)
        self.assertIn("主体", result["note"])

    def test_api_rejects_empty_binary_and_invalid_terms(self):
        for original, revised, terms in [("", "甲", ()), ("乙", "  ", ()),
                                         ("乙", "甲\x00", ()), ("乙", "甲", [" "])]:
            with self.assertRaises(ValueError):
                compare(original, revised, terms)


class CommandLineTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.left = self.root / "源 1.txt"
        self.right = self.root / "修订稿.txt"
        self.left.write_text("数据为12万元。", encoding="utf-8-sig")
        self.right.write_text("数据为12万元。", encoding="utf-8")

    def run_cli(self, *args):
        return subprocess.run([sys.executable, "-B", str(SCRIPT), str(self.left), str(self.right), *args],
                              cwd=self.root, encoding="utf-8", capture_output=True, timeout=10)

    def test_reports_read_only_and_deterministic(self):
        def snapshot():
            return {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in self.root.iterdir()}
        before = snapshot()
        first = self.run_cli("--term", "数据", "--term", "万元", "--json")
        second = self.run_cli("--term", "数据", "--term", "万元", "--json")
        self.assertEqual(first.returncode, 0, first.stderr)
        self.assertEqual(first.stdout, second.stdout)
        self.assertEqual(json.loads(first.stdout)["status"], "clean")
        self.assertEqual(snapshot(), before)

    def test_human_and_json_codes(self):
        self.right.write_text("本文数据为12万元。", encoding="utf-8")
        self.assertEqual(self.run_cli().returncode, 1)
        self.right.write_text("数据为12亿元。", encoding="utf-8")
        plain = self.run_cli()
        self.assertEqual(plain.returncode, 2)
        self.assertIn("12亿元", plain.stdout)
        self.assertEqual(json.loads(self.run_cli("--json").stdout)["status"], "blocked")

    def test_chinese_decimal_and_integer_basis_points_at_cli(self):
        for old, new in [
            ("百分之二点五", "百分之二点六"),
            ("一点五个百分点", "二点五个百分点"),
            ("十个基点", "六个基点"),
            ("二点三万元", "四点三万元"),
        ]:
            with self.subTest(old=old, new=new):
                self.left.write_text(f"原报告记为{old}。", encoding="utf-8")
                self.right.write_text(f"修订稿记为{new}。", encoding="utf-8")
                plain = self.run_cli()
                self.assertEqual(plain.returncode, 2)
                self.assertIn(old, plain.stdout)
                self.assertIn(new, plain.stdout)
                p = self.run_cli("--json")
                self.assertEqual((p.returncode, p.stderr), (2, ""))
                result = json.loads(p.stdout)
                self.assertEqual(result["status"], "blocked")
                f = next(f for f in result["findings"] if f["rule"] == "han_number")
                self.assertEqual((f["missing"], f["added"]), ({old: 1}, {new: 1}))

    def test_input_errors_return_machine_readable_result(self):
        for content in (b"", b"\xff\xfe", b"a\x00b"):
            self.right.write_bytes(content)
            result = self.run_cli("--json")
            self.assertEqual(result.returncode, 2)
            self.assertEqual(json.loads(result.stdout)["status"], "input_error")
        self.right.unlink()
        self.assertEqual(json.loads(self.run_cli("--json").stdout)["status"], "input_error")

    def test_json_survives_legacy_pipes(self):
        # U+2212 is absent from GBK. A non-BMP term also rules out the invalid
        # JSON escape that a generic backslashreplace error handler would emit.
        source = "变量𝛽的估计值为−0.14。"
        self.left.write_text(source, encoding="utf-8")
        for revision, status, code in [
            (source, "clean", 0),
            ("变量𝛽的估计值为−0.14。补充说明。", "review", 1),
            ("变量β的估计值为−0.16。", "blocked", 2),
            ("", "input_error", 2),
        ]:
            self.right.write_text(revision, encoding="utf-8")
            for enc in ("utf-8", "gbk", "cp1252", "ascii"):
                with self.subTest(enc=enc, status=status):
                    p = subprocess.run(
                        [sys.executable, "-B", str(SCRIPT), self.left, self.right,
                         "--term", "𝛽", "--json"],
                        env={**os.environ, "PYTHONIOENCODING": enc},
                        capture_output=True, timeout=10)
                    self.assertEqual(p.stderr, b"")
                    self.assertEqual(p.returncode, code)
                    result = json.loads(p.stdout.decode("utf-8"))
                    self.assertEqual((result["status"], result["exit_code"]), (status, code))
                    if revision:
                        self.assertEqual(result, compare(source, revision, ["𝛽"]))

    def test_human_preserves_gbk_text_and_escapes_unavailable_minus(self):
        self.right.write_text("数据为−12万元。", encoding="utf-8")
        p = subprocess.run(
            [sys.executable, "-B", str(SCRIPT), self.left, self.right],
            env={**os.environ, "PYTHONIOENCODING": "gbk"},
            capture_output=True, timeout=10)
        self.assertEqual(p.stderr, b"")
        self.assertEqual(p.returncode, 2)
        self.assertIn(r"\u221212万元", p.stdout.decode("gbk"))


if __name__ == "__main__":
    unittest.main()
