# PE32｜冻结配对回归结果

这是独立 AI 预标的合成诊断集，16 个原句、每句 2 种改写。结果衡量默认检查器在这组样例上的表现，不是实际文稿准确率。两版都在相同的只读 UTF-8 输入上运行，逐次核对输入与脚本摘要。64 次均返回合法 JSON；无执行失败。

**A 比 v3 少误拦 4 条，未新增漏拦。** 两版对 PE03H 均未告警：A、B 的脚注指向互换后，年、季计量口径错配。数学 5 组的等价版和实变版全被拦下；不能把实变版全拦当作已能区分数学排版与内容。

|分类|版本|实变硬拦|等价误拦|成组全对|
|---|---|---:|---:|---:|
|表图|v3|5/6|5/6|0/6|
|表图|A|5/6|4/6|1/6|
|数学|v3|5/5|5/5|0/5|
|数学|A|5/5|5/5|0/5|
|引注|v3|5/5|5/5|0/5|
|引注|A|5/5|2/5|3/5|
|全部|v3|15/16|15/16|0/16|
|全部|A|15/16|11/16|4/16|

## 每题转移

E＝等价改写，不应硬拦；H＝实质变化，应硬拦。括号内为命中规则，星号表示仅提示。

|题号|分类|特征|v3|A|转移|
|---|---|---|---|---|---|
|PE01E|表图|货币符号|硬拦（number）|硬拦（number）|不变|
|PE01H|表图|货币符号|硬拦（number）|硬拦（number）|不变|
|PE02E|表图|分数线|硬拦（number）|硬拦（number）|不变|
|PE02H|表图|分数线|硬拦（number）|硬拦（number）|不变|
|PE03E|表图|脚注归属|放行|放行|不变|
|PE03H|表图|脚注归属|放行|放行|不变|
|PE04E|表图|小数点|硬拦（number）|硬拦（number）|不变|
|PE04H|表图|小数点|硬拦（number）|硬拦（number）|不变|
|PE05E|表图|区间端点|硬拦（interval）|放行|纠正|
|PE05H|表图|区间端点|硬拦（interval）|硬拦（interval）|不变|
|PE06E|表图|正负号|硬拦（number）|硬拦（number）|不变|
|PE06H|表图|正负号|硬拦（number）|硬拦（number）|不变|
|PE07E|数学|行内定界符|硬拦（math）|硬拦（math）|不变|
|PE07H|数学|行内定界符|硬拦（math,inline）|硬拦（math,inline）|不变|
|PE08E|数学|行间定界符|硬拦（math）|硬拦（math）|不变|
|PE08H|数学|行间定界符|硬拦（math）|硬拦（math）|不变|
|PE09E|数学|普通空白与下标范围|硬拦（math）|硬拦（math）|不变|
|PE09H|数学|普通空白与下标范围|硬拦（math,inline）|硬拦（math,inline）|不变|
|PE10E|数学|细空格与幂次|硬拦（math）|硬拦（math）|不变|
|PE10H|数学|细空格与幂次|硬拦（math）|硬拦（math）|不变|
|PE11E|数学|求和与间距|硬拦（math,inline）|硬拦（math,inline）|不变|
|PE11H|数学|求和与间距|硬拦（number,math,inline）|硬拦（number,math,inline）|不变|
|PE12E|引注|作者次序|硬拦（author_year）|放行|纠正|
|PE12H|引注|作者次序|硬拦（author_year）|硬拦（author_year）|不变|
|PE13E|引注|合著连接符|硬拦（citation）|硬拦（citation）|不变|
|PE13H|引注|合著连接符|硬拦（citation）|硬拦（citation）|不变|
|PE14E|引注|组内年份归属|硬拦（citation）|放行|纠正|
|PE14H|引注|组内年份归属|硬拦（number_order＊,citation）|硬拦（number_order＊,citation）|不变|
|PE15E|引注|同年文献后缀|硬拦（number,author_year）|硬拦（number,author_year）|不变|
|PE15H|引注|同年文献后缀|硬拦（number,author_year）|硬拦（number,author_year）|不变|
|PE16E|引注|合著分组|硬拦（author_year）|放行|纠正|
|PE16H|引注|合著分组|硬拦（author_year）|硬拦（author_year）|不变|

## 复现与核对

在仓库根目录执行 `python3 -B validation/pe32/verify.py`（Python 3.10+）。脚本核对[题目](cases.jsonl)、[原始方案](DESIGN.md)、[原始记录](raw.jsonl)和两份核对工具的 SHA-256，再在临时目录逐例运行 64 次。输入按 UTF-8 原样编码，不追加换行，不传术语。每次比较退出码和完整 JSON 结果，不重新出题或评分。

- v3：[首个预览版核对脚本](../v3/frozen/scripts/check_revision.py)，SHA-256 `7891029badbc7176a6327fe47ae898928e1c2416ef5b8372f06a66fa5e235dc5`。
- A：[本版的可选核对脚本](../../academic-prose-edit/scripts/check_revision.py)，SHA-256 `84aa711035ce36cd9201e99d0629192fb50ac98f8b8f7b86d797b418e43aabe3`。

题目公开后的再次运行只算复核。本组题有意集中于容易误报的情况，不是普通论文样本。
