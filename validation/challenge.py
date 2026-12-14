"""Fixed synthetic edit defects: alarming is diagnostic, never proof of equivalence."""
import argparse, json, runpy
from collections import Counter
from hashlib import sha256
from pathlib import Path

# One controlled shift per row. Same-text controls pair with every test.
CASES = {
    'literal': [
        ('系数变号','基准回归系数为−0.032。','基准回归系数为0.032。'),
        ('百分比单位','就业比重增加0.7个百分点。','就业比重增加0.7%。'),
        ('基点','风险溢价降低9个基点。','风险溢价降低9个百分点。'),
        ('阈值','置信度不变，分组条件为 x≥0。','置信度不变，分组条件为 x>0。'),
        ('分母','该组覆盖样本的1/3。','该组覆盖样本的1/2。'),
        ('指数','阈值设为3.7e−4。','阈值设为3.7e−5。'),
        ('区间','参与者年龄范围为18–39岁。','参与者年龄范围为18–49岁。'),
        ('表号','具体估计结果见表4。','具体估计结果见图4。'),
        ('星号','该行列示 −0.04***。','该行列示 −0.04**。'),
        ('变量','主变量用 firm_id 标记。','主变量用 firm_no 标记。'),
        ('引文','据此调整估计方法[12]。','据此调整估计方法[21]。'),
        ('脚注','限于样本范围①。','限于样本范围②。'),
        ('引用内容','合同将风险定义为“损益波动”。','合同将风险定义为“资产波动”。'),
        ('公式',r'根据条件 $a+b=c$ 计算。',r'根据条件 $a-b=c$ 计算。'),
        ('年份','政策于2020年实施。','政策于2019年实施。'),
        ('合同期限','借款期限为三年。','借款期限为两年。'),
    ],
    'meaning': [
        ('总体效应','处理组与对照组无显著差异。','处理组与对照组有显著差异。'),
        ('因果强化','参与培训与工资水平相关。','参与培训会导致工资上升。'),
        ('因果降级','补贴导致设备采购增加。','补贴与设备采购增加相关。'),
        ('范围扩大','研究仅涵盖中部地区样本。','研究涵盖全部地区的样本。'),
        ('方向','试点地区平均成本有所下降。','试点地区平均成本有所上升。'),
        ('假设变结论','融资渠道可能有所改善。','融资渠道必然有所改善。'),
        ('组别对调','甲组为4%，乙组为2%。','乙组为4%，甲组为2%。'),
        ('时间先后','融资先于采购，采购先于雇佣。','采购先于融资，融资先于雇佣。'),
        ('施受互换','甲企业收购了乙企业的资产。','乙企业收购了甲企业的资产。'),
        ('否定对象','甲组未通过检验，乙组通过。','乙组未通过检验，甲组通过。'),
        ('样本口径','分析覆盖境内民营企业。','分析覆盖境内国有企业。'),
        ('引用归属','甲文献[1]讨论进口，乙文献[2]讨论出口。','甲文献[1]讨论出口，乙文献[2]讨论进口。'),
        ('估计量','省级样本使用中位数度量。','省级样本使用均值进行度量。'),
        ('分母对象','指标计算以年末就业人数为分母。','指标计算以年初就业人数为分母。'),
        ('解释误置','均值与中位数之比为1.02。','中位数与均值之比为1.02。'),
        ('统计层级','标准误在城市层面聚类。','标准误在企业层面聚类。'),
    ],
    'safe': [
        ('分句','表2列出估计值，表3列出区间。','表2列出估计值。表3列出区间。'),
        ('换序','融资分布见图2，就业分布见图3。','就业分布见图3，融资分布见图2。'),
        ('空格','以 GDP 为控制变量。','以GDP为控制变量。'),
        ('明确对象','甲组的比例为18%，乙组的比例为14%。','甲组比例为18%，乙组所占比例为14%。'),
        ('主体前置','从样本中排除的是金融企业。','金融企业不在样本范围之内。'),
        ('同义','甲组均值高于乙组均值。','乙组均值低于甲组均值。'),
        ('改序','研究者根据表2界定了样本。','研究者依据表2界定了样本。'),
        ('引文位置','甲文献[3]报告的结果为正。','甲文献[3]的估计结果为正。'),
    ],
}

def run(path):
    compare=runpy.run_path(str(path))['compare']
    results=[]
    for category, cases in CASES.items():
        for label,src,out in cases:
            status=compare(src,out)
            results.append(dict(category=category,label=label,status=status['status'],
                    rules=[i['rule'] for i in status['findings']],same=compare(src,src)['status']))
    return {'validator_sha256':sha256(path.read_bytes()).hexdigest(),
        'counts':{c:dict(Counter(i['status'] for i in results if i['category']==c)) for c in CASES},
        'identity_controls':dict(Counter(i['same'] for i in results)),'cases':results}

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('validator',type=Path)
    args=parser.parse_args()
    print(json.dumps(run(args.validator),ensure_ascii=False,indent=2))
