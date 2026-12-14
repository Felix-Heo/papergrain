"""Layout-only equivalence. No author extraction changes and no global rewrite."""
from pathlib import Path
import runpy
import unittest

compare = runpy.run_path(str(Path(__file__).resolve().parents[1] /
                              'academic-prose-edit/scripts/check_revision.py'))['compare']


class LayoutChecks(unittest.TestCase):
    def test_same_display(self):
        for a, b in [
            ('份额为12％。', '份额为12%。'),
            ('置信区间是［−.10，.12］％。','置信区间是[−.10, .12]%。'),
            ('参见［12，14］。','参见[12, 14]。'),
            ('参见（乔林，2018；高夏，2021a）。','参见 (乔林, 2018; 高夏, 2021a)。'),
            ('参见（Smith et al.，2018）。','参见 (Smith et al., 2018)。'),
            ('秦雨（2020）指出。','秦雨 ( 2020 ) 指出。'),
            ('刘安（2020a，2021）指出。','刘安 (2020a, 2021) 指出。'),
        ]:
            for old, new in [(a,b),(b,a)]:
                with self.subTest(old=old,new=new):
                    r = compare(old,new)
                    self.assertEqual(r['status'],'clean',r)

    def test_substantive_content(self):
        for rule, a, b in [
            ('number','1.30％','1.3%'),
            ('number','12％','12‰'),
            ('number','12％','12个百分点'),
            ('number','1／3','1/3'),
            ('interval','［0，1］','[0,1)'),
            ('math',r'$\beta_{a b}$',r'$\beta_{ab}$'),
            ('math','令 $f(x)=a + b$。','令 $f(x)=a+b$。'),
            ('math','令 $f(x)=a + b$。','令 $f(x)=a - b$。'),
            ('inline','p<0.05','p>0.05'),
            ('quote','“增长13％”','“增长13%”'),
            ('citation','［12，14］','[12–14]'),
            ('citation','［12，14］','[12, 15]'),
            ('citation','（王简，2010）','(王简, 2011)'),
            ('citation','（王简，2010）','(王京, 2010)'),
            ('citation','（王简，2010）','(王简, 2010）'),
            ('citation',r'\cite{Li，2014}',r'\cite{Li,2014}'),
            ('author_year','罗翌（2017）','罗义 (2017)'),
            ('author_year','罗翌（2017）','罗翌 ( 2018 )'),
            ('author_year','罗翌（2017a）','罗翌 (2017b)'),
            ('author_year','罗翌（2017）','罗翌 (2017）'),
        ]:
            for old, new in [(a,b),(b,a)]:
                with self.subTest(rule=rule,old=old,new=new):
                    r = compare(old,new)
                    self.assertIn(rule,[f['rule'] for f in r['findings'] if f['severity']=='block'],r)

    def test_exact_lock_beats_equivalent_punctuation(self):
        for a,b in [('罗翌（2017）','罗翌(2017)'),('12％','12%')]:
            self.assertEqual(compare(a,b,terms=[a])['status'],'blocked')


if __name__=='__main__':
    unittest.main()
