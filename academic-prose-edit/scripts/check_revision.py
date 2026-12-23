#!/usr/bin/env python3
"""只读比对两份 UTF-8 学术文本。检查字面锚点，不判定作者或语义等价性。"""
import argparse
import json
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

NOTE = "即使没有告警，也须逐句核对主体、条件、比较对象、引文归属、否定范围与因果强度。"
# Treat a number plus its unit as one anchor. Do not silently turn a loss into a gain.
SIGN = r"(?:[+\-−±＋－]\s*)?"
BASE = r"(?:\d{1,3}(?:,\d{3})+|\d+)(?:[.．]\d+)?|[.．]\d+"
EXP = r"(?:[eE][+\-−]?\d+|[×x·]\s*10(?:\s*\^\s*\{?[+\-−]?\d+\}?|[⁺⁻]?[⁰¹²³⁴⁵⁶⁷⁸⁹]+))"
NUMBER = rf"{SIGN}(?:{BASE})(?:{EXP}|\s*[/⁄]\s*{SIGN}\d+)?"
UNIT = (
    r"(?:个百分点|个基点|个月|个季度|个工作日|个交易日|百分点|基点|%|％|‰|‱|倍|成|"
    r"(?:[十百千万]亿|[十百千]万|[十百千万亿])?(?:美元|欧元|港元|日元|人民币|元|人次|人|家|户|笔|宗|件|个|吨)|"
    r"[十百千万]亿|[十百千]万|[千万亿]|平方公里|平方米|千米|公里|公顷|米|千克|亩|克|季度|周年|年|月|日|天|"
    r"小时|分钟|秒|项|期|次|组|列|页|省|市|县|bps?|BPS?|kg|km²?|USD|CNY|RMB)"
)
VALUE = rf"(?:[<>≤≥=≠≈﹤﹥]=?\s*)?(?:(?:[¥￥$€£]|人民币|美元|欧元|USD|CNY|RMB)\s*)?{NUMBER}(?:\s*{UNIT})?(?:\s*\*{{1,3}}(?!\*))?"
NUMBERS = re.compile(rf"{VALUE}(?:\s*(?:至|到|—+|–|−|-|~|～|－)\s*{VALUE})?")
INTERVAL = re.compile(rf"[\[［(（]\s*{NUMBER}\s*[,，;；]\s*{NUMBER}\s*[\]］)）](?:\s*{UNIT})?")
HAN = r"[〇零一二三四五六七八九十百千万亿两]{1,20}"
# Keep the whole quantity: the integer rule would otherwise stop at 点
# or see only the final digit plus unit. Require an explicit unit; do not
# interpret bare expressions such as “三点二” (e.g. a section or a time).
HAN_MAGNITUDE = r"[〇零一二三四五六七八九十百千万萬亿億两兩]{1,20}"
HAN_DECIMAL = rf"{HAN_MAGNITUDE}[点點][〇零一二三四五六七八九]{{1,20}}"
HAN_POINTS = r"[个個]?(?:百分[点點]|基[点點])"
HAN_DECIMAL_UNIT = (
    rf"(?:{HAN_POINTS}|[%％‰‱]|"
    r"(?:[十百千万萬亿億]{1,3})?(?:人民币|人民幣|美元|[欧歐]元|港元|日元|元|人次|[吨噸])|"
    r"年|月|季度|倍|成)"
)
CHINESE = re.compile(
    rf"[负負]?[百千万萬]分之{HAN_DECIMAL}|"
    rf"[负負]?{HAN_DECIMAL}{HAN_DECIMAL_UNIT}|"
    rf"[负負]?{HAN_MAGNITUDE}[个個]?基[点點]|"
    rf"{HAN}分之{HAN}|{HAN}(?:个?百分点|年|月|季度|倍|成|元|美元|欧元|人次|吨)|一半"
)
# A Chinese negative prefix may otherwise be discarded while the magnitude
# remains identical. Flag for review, not a hard semantic assertion: “负”
# can also be a verb. Do not treat the common compound “修正” as a sign.
# Extend only the review heuristic, not the frozen hard-number grammar.
HAN_SIGNED_POINTS = rf"{HAN_MAGNITUDE}{HAN_POINTS}"
HAN_NEGATIVE = re.compile(
    rf"(?<![担擔肩背承辜])[负負]\s*(?P<quantity>{VALUE}|{HAN_SIGNED_POINTS}|(?:{CHINESE.pattern}))"
)


def negative_quantities(text):
    quantities = Counter()
    for m in HAN_NEGATIVE.finditer(text):
        quantity = re.sub(r"\s+", "", m.group("quantity")).replace("％", "%")
        if re.fullmatch(HAN_SIGNED_POINTS, quantity):
            # Common simplified/traditional point-unit spellings are equivalent
            # for this review hint alone; hard anchors remain literal.
            quantity = quantity.translate(str.maketrans("個點兩萬億", "个点两万亿"))
        quantities[quantity] += 1
    return quantities

# Long, undelimited or uncommon expressions require extra --term anchors or manual review.
MATH = re.compile(
    r"\\begin\{(equation\*?|align\*?|gather\*?|multline\*?)\}.*?\\end\{\1\}|"
    r"\$\$.+?\$\$|(?<![\\$])\$(?!\$)(?!\s*[\d.,]+\s*[\u3400-\u9fff])[^$\n]+(?<!\\)\$|"
    r"\\\(.+?\\\)|\\\[.+?\\\]|"
    r"\\(?:frac|dfrac|tfrac)\{[^{}]*\}\{[^{}]*\}|\\(?:sqrt|text|mathrm)\{[^{}]*\}",
    re.S,
)
# Common inline regression notation outside of TeX. Keep arithmetic order and comparisons.
INLINE = re.compile(
    r"(?<![a-zA-Z0-9_])[a-zA-Zα-ωΑ-Ω][a-zA-Z0-9_α-ωΑ-Ω²³̂₀-₉{}^]*"
    r"[ \t]*(?:[<>=≈≠≤≥]=?|∈)[ \t]*"
    r"[a-zA-Z0-9α-ωΑ-Ω_{}\[\]()*⁰-⁹₀-₉%‰.＋+\-−–×/±·^ \t]+"
)
CITATIONS = re.compile(
    r"[\[［【]\s*\^?\d+[\d\s,，、\-–—;；]*[\]］】]|"
    r"\\(?:[a-zA-Z]*cite[a-zA-Z]*|bibitem|label|(?:eq|auto|page)?ref)\*?(?:\[[^\]]*\]){0,2}\{[^{}]+\}|"
    r"(?:https?://|10\.\d{4,9}/)[a-zA-Z0-9:/_.?=&%+#~\-]+|"
    r"[（(][^()（）\n]{0,120}?(?:[，,]|\s)\s*(?:1[5-9]|20)\d\d[a-z]?[^()（）\n]{0,180}?[)）]"
)
YEAR_REF = re.compile(r"[（(]\s*(?:1[5-9]|20)\d{2}[a-z]?(?:\s*[,，、;；]\s*\d{4}[a-z]?)*\s*[)）]")
LATIN_AUTHOR = re.compile(r"[A-ZÀ-ÖØ-Þ][a-zA-ZÀ-ÿ'’.-]*(?:\s+(?:and|&)\s+[A-ZÀ-ÖØ-Þ][a-zA-ZÀ-ÿ'’.-]*)?(?:\s+et al\.?)?$")
HAN_AUTHOR = re.compile(r"[\u3400-\u9fff]{2,3}(?:[和与、][\u3400-\u9fff]{2,3})?(?:等人?)?$")
MARKERS = re.compile(
    r"(?:附录|附表|附图|表|图|公式|方程|式|假说|假设|脚注|注|模型|命题|定理|列)"
    r"\s*(?:[（(][A-Za-z0-9一二三四五六七八九十.－\-]+[）)]|(?:[A-Za-z][.\-]?)?\d+(?:[.\-]\d+)*(?:[a-z]|[（(][a-z][)）])?|[A-Z]|[一二三四五六七八九十]+)|"
    r"第\s*(?:[一二三四五六七八九十\d]+|[（(]\d+[)）])\s*(?:章|节|列|行|页|条)|"
    r"\{\{[^{}\n]+\}\}|[\[【［][^\]】］\n]{0,60}(?:插入|占位|待补|表\d|图\d)[^\]】］\n]{0,60}[\]】］]|"
    r"[①-⑳]|[⁰¹²³⁴⁵⁶⁷⁸⁹]+|(?<!\*)\*{1,3}(?!\*)"
)
QUOTES = re.compile(r"“[^“”]*”|「[^「」]*」|『[^『』]*』|《[^《》]*》|\"[^\"\n]+\"")
VARIABLES = re.compile(r"(?<![a-zA-Z0-9_])(?:[a-zA-Z][a-zA-Z0-9]*_[a-zA-Z0-9_]+|[A-Z]{2,}[a-zA-Z0-9]*|[A-Za-z][a-z]+[A-Z][A-Za-z0-9]*)(?![a-zA-Z0-9_])")
# Warnings only: a changed expression need not imply a changed meaning, and the
# same expression can have different scope in two passages.
CUES = {
    "negation": ("否定的范围", r"并非|不能|不(?!仅|断|过)|无|尚未|未|没有|难以|缺乏|否认|排除"),
    "inference": ("因果与证据强度", r"因果|证明|证实|表明|提示|意味着|导致|引致|造成|相关|关联|可能|或许|似乎|必然|倾向于"),
    "direction": ("效应方向与统计显著性", r"显著|正向|负向|为正|为负|提高|降低|促进|抑制|上升|下降|减少|增加|扩大|收窄|减弱|增强"),
    "role": ("变量角色", r"被解释变量|解释变量|控制变量|调节变量|工具变量|中介变量|因变量|自变量|协变量"),
    "design": ("估计设定或统计口径", r"[一-鿿A-Za-z]{0,4}(?:聚类|固定效应|层面|加权|口径|抽样|分位数)"),
    "scope": ("样本与限定条件", r"仅|只在|全部|所有|部分|平均|总计|至少|至多|超过|低于|高于|以前|以后|之前|之后"),
}
CONTROLS = re.compile(r"[\x01-\x08\x0b\x0c\x0e-\x1f\u00ad\u200b-\u200f\u202a-\u202e\u2060-\u2069\ufeff\ufffd]")


def tokens(rx, text, compact=False):
    for match in rx.finditer(text):
        value = match.group().strip()
        yield re.sub(r"\s+", "", value) if compact else value


# Compare only the same recognized token types, never the whole manuscript.
WIDTH = str.maketrans("（），；［］％", "(),;[]%")
REF_ITEM = re.compile(r"[A-Za-zÀ-ÿ\u3400-\u9fff .’'&、-]{1,100},(?:1[5-9]|20)\d\d[a-z]?")


def display_key(rule, raw):
    if rule == "number":
        return raw.replace("％", "%")
    if rule == "interval":
        return raw.translate(WIDTH)
    year = YEAR_REF.search(raw) if rule == "author_year" else None
    i = year.start() if year else 0
    ref = raw[i:]
    if (ref[0], ref[-1]) not in (("（", "）"), ("(", ")"), ("[", "]"), ("［", "］")):
        return raw
    token = ref.translate(WIDTH)
    body = "".join(s.strip(" \t　\u00a0\u202f") for s in re.split("([,;])", token[1:-1]))
    if token[0] == "[" or year or all(REF_ITEM.fullmatch(part) for part in body.split(";")):
        return raw[:i] + token[0] + body + token[-1]
    return raw


def narratives(text):
    """Small author/year heuristics; for ambiguous names also specify --term."""
    for match in YEAR_REF.finditer(text):
        left = text[max(0, match.start() - 80):match.start()].rstrip()
        # Trim common introductory phrases to keep 据张三 and 张三 comparable.
        left = re.split(r"根据|参考|沿用|参见|指出|以及|例如|基于|如|见|由|据|沿袭|遵循|及", left)[-1]
        author = LATIN_AUTHOR.search(left) or HAN_AUTHOR.search(left)
        yield (author.group() if author else "") + match.group()


def local_links(text):
    """Map unambiguous local character pairs to numbers, not to named entities."""
    links = defaultdict(set)
    for match in NUMBERS.finditer(text):
        # Nearby Chinese pairs, including overlapping pairs, within the preceding clause.
        left = text[max(0, match.start() - 14):match.start()]
        clause = re.split(r"[。！？、，,；;：:\n]", left)[-1]
        for pair in re.findall(r"(?=([一-鿿A-Za-z]{2}))", clause):
            links[pair].add(re.sub(r"\s+", "", match.group()))
    return {p: next(iter(values)) for p, values in links.items() if len(values) == 1}


def swapped_links(before, after):
    # Require a reciprocal swap; ordinary rewrites often change local word order.
    a, b = local_links(before), local_links(after)
    changes = {(a[k], b[k]) for k in a.keys() & b.keys() if a[k] != b[k]}
    return any((y, x) in changes for x, y in changes)


# Only compare reciprocal sign transfers between two explicit, stable labels.
# Rewrites of the surrounding definitions and ambiguous repeated labels abstain.
_BIND_CLAUSE = re.compile(r"(?P<label>[A-Za-z\u3400-\u9fff]{2,32})[为為]\s*(?P<amount>.+)")
_BIND_POS = re.compile(rf"(?:{VALUE}|{HAN_SIGNED_POINTS}|{CHINESE.pattern})")

def _sign_context(text):
    # Do not split numerals at ASCII thousands separators.
    parts = re.split(r"([。！？；;，\n])", text)
    anchors = defaultdict(list)
    for i in range(0, len(parts), 2):
        m = _BIND_CLAUSE.fullmatch(parts[i].strip())
        if not m:
            continue
        raw = m["amount"].strip()
        neg = HAN_NEGATIVE.fullmatch(raw)
        if neg:
            raw = neg["quantity"]
        elif not _BIND_POS.fullmatch(raw):
            continue
        if not re.match(r"[0-9０-９〇零一二三四五六七八九十百千万萬亿億两兩]", raw):
            continue
        anchors[m["label"], re.sub(r"\s+", "", raw)].append((i, bool(neg)))
    return parts, {k:v[0] for k,v in anchors.items() if len(v) == 1}

def reciprocal_sign_swap(source, revision):
    if not all("负" in t or "負" in t for t in (source, revision)):
        return False
    a_parts, a = _sign_context(source)
    b_parts, b = _sign_context(revision)
    changed = [key for key in a.keys() & b.keys() if a[key][1] != b[key][1]]
    if len(changed) != 2:
        return False
    x, y = changed
    if x[1] != y[1] or a[x][1] == a[y][1]:
        return False
    # Keep the slot assigned to each label. Some tables give the first entry as
    # profit and the second as loss; a faithful reorder can invert the two signs.
    if any(a[k][0] != b[k][0] for k in changed):
        return False
    # Signed zero alone does not change the estimate. If magnitude notation is
    # unfamiliar, abstain. Decimal-unit multipliers 万/亿 are not significant digits. Examine the mantissa, not exponents or the unit.
    mag = re.sub(r"^(?:百分之|千分之|万分之|萬分之)", "", x[1])
    mantissa = re.match(r"^(?:[0-9０-９,，.．]+|[〇零一二三四五六七八九十百千万萬亿億两兩点點]+)", mag)
    if not mantissa or not re.search(r"[1-9１-９一二三四五六七八九两兩]", mantissa[0]):
        return False
    for k in changed:
        a_parts[a[k][0]] = b_parts[b[k][0]] = None
    return a_parts == b_parts


def check_text(text):
    if not isinstance(text, str) or not text.strip() or "\x00" in text:
        raise ValueError("请输入非空的 UTF-8 纯文本，不支持二进制文件。")


def compare(source, revision, terms=()):
    """Compare two strings without sending or writing them anywhere."""
    check_text(source)
    check_text(revision)
    if isinstance(terms, str):
        terms = [terms]
    terms = list(dict.fromkeys(terms))
    for term in terms:
        check_text(term)
    docs = source, revision
    n, m = (len(re.sub(r"\s+", "", text)) for text in docs)
    findings = []

    def warn(rule, msg):
        findings.append({"rule": rule, "severity": "review", "message": msg})

    def diff(rule, label, old, new):
        a, b = Counter(old), Counter(new)
        if a != b:
            if rule in ("number", "interval", "citation", "author_year"):
                # Whitespace can cause a year alone to match CITATIONS as well
                # as YEAR_REF. The latter always checks the full author/year.
                left, right = ([display_key(rule, v) for v in seq
                                if rule != "citation" or not YEAR_REF.fullmatch(v)]
                               for seq in (old, new))
                if left == right:
                    return
            findings.append({"rule": rule, "severity": "block", "message": f"{label}有变化",
                             "missing": dict(a - b), "added": dict(b - a)})
        elif old != new:
            warn(rule + "_order", label + "顺序有变化，核对归属。")

    for rule, label, rx, compact in (
        ("number", "数值、符号、区间或单位", NUMBERS, True),
        ("interval", "区间与区间单位", INTERVAL, True),
        ("han_number", "中文数值", CHINESE, False),
        ("math", "公式", MATH, False), ("inline", "行内表达式", INLINE, True),
        ("citation", "引用或交叉引用", CITATIONS, False),
        ("marker", "图表、脚注或占位标记", MARKERS, True),
        ("quote", "引语或书名", QUOTES, False),
        ("identifier", "缩写或变量", VARIABLES, False),
    ):
        diff(rule, label, *(list(tokens(rx, text, compact)) for text in docs))
    diff("author_year", "作者与年份组合（自动截取）", *(list(narratives(t)) for t in docs))
    if terms:
        def term_list(text):
            hits = [(m.start(), term) for term in terms for m in re.finditer(re.escape(term), text)]
            return [term for _, term in sorted(hits)]
        diff("term", "指定术语", *(term_list(t) for t in docs))
        for term in terms:
            if term not in source:
                warn("term_absent", f"原文未找到指定术语：{term}")
    if negative_quantities(source) != negative_quantities(revision):
        warn("han_negative", "中文负号与相邻数值的组合有变化，请核对是负值还是普通动词。")
    if swapped_links(source, revision) or reciprocal_sign_swap(source, revision):
        warn("binding", "数值前的局部词组疑似互换，请核对各个量对应的对象。")
    if 10 * abs(m - n) > n:
        warn("length", "非空白字符数超出原稿的 90%–110%。")
    if len(source.splitlines()) != len(revision.splitlines()):
        warn("lines", "行数有变化，核对分段。")
    if CONTROLS.search(revision):
        warn("control", "修订稿含不可见控制字符或替代字符，核对编码。")
    for rule, (label, pattern) in CUES.items():
        if re.findall(pattern, source) != re.findall(pattern, revision):
            warn(rule, label + "相关措辞有变化，逐句核对。")
    code = 2 if any(f["severity"] == "block" for f in findings) else int(bool(findings))
    return {"status": ("clean", "review", "blocked")[code], "exit_code": code,
            "lengths": {"source": n, "revision": m, "ratio": round(m/n, 6)},
            "findings": findings, "note": NOTE}


def human(result):
    if result["status"] == "input_error":
        return "输入错误：" + result["error"]
    sizes = result["lengths"]
    state = ("未触发规则", "需复核", "硬约束告警")[result["exit_code"]]
    lines = [f"{state}。非空白字符数：{sizes['source']} → {sizes['revision']}（{sizes['ratio']:.1%}）。"]
    for item in result["findings"]:
        lines.append(f"- {item['message']} [{item['rule']}]")
        for side, label in (("missing", "减少"), ("added", "增加")):
            if item.get(side):
                lines.append(f"  {label}：" + "、".join(f"{k!r} ×{v}" for k,v in item[side].items()))
    return "\n".join(lines + [NOTE])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path, help="原稿文本")
    parser.add_argument("revision", type=Path, help="修订文本")
    parser.add_argument("--term", action="append", default=[], help="原样保留的字面术语；可重复指定")
    parser.add_argument("--json", action="store_true", help="输出单个 JSON 对象")
    args = parser.parse_args()
    try:
        texts = []
        for path in (args.source, args.revision):
            if not path.is_file():
                raise ValueError("请指定两个可读取的普通文件。")
            texts.append(path.read_text(encoding="utf-8-sig"))
        result = compare(*texts, terms=args.term)
    except (OSError, ValueError) as error:
        result = {"status": "input_error", "exit_code": 2, "error": str(error)}
    # A pipe can inherit a legacy encoding even on a Unicode-capable terminal.
    # Escape in JSON itself so non-BMP symbols remain valid JSON surrogate pairs.
    encoding = getattr(sys.stdout, "encoding", None) or "utf-8"
    if args.json:
        print(json.dumps(result, ensure_ascii=encoding.lower() != "utf-8"))
    else:
        text = human(result)
        print(text.encode(encoding, "backslashreplace").decode(encoding))
    return result["exit_code"]


if __name__ == "__main__":
    sys.exit(main())
