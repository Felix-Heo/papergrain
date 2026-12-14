"""Small invariance tests on invented fixtures; no external data or network."""
from pathlib import Path
import tempfile
import unittest
import audit


class TestForwardAudit(unittest.TestCase):
    def test_inclusive_count(self):
        self.assertTrue(audit.fits('中'*10,'文'*9))
        self.assertTrue(audit.fits('中'*10,'文'*11+' \n\t'))
        self.assertFalse(audit.fits('中'*10,'文'*12))
        self.assertFalse(audit.fits('中'*10,'文'*8))

    def test_sealed_and_balanced(self):
        rows={str(i):dict(id=str(i),section='测',text=f'原文{i}') for i in range(21)}
        out={i:dict(id=i,text=f'改文{i}') for i in rows}
        out['3']=rows['3']
        packet,key=audit.blind_packet(rows,out,b'q')
        self.assertEqual(audit.blind_packet(rows,out,b'q'),(packet,key))
        self.assertNotEqual(audit.blind_packet(rows,out,b'z')[0],packet)
        self.assertEqual(len(packet),20)
        self.assertEqual(sum(assignment=='A' for _,assignment in key.values()),10)
        for p in packet:
            self.assertEqual(set(p),{'id','section','A','B'})
            i,pos=key[p['id']]
            self.assertEqual(p[pos],out[i]['text'])
            self.assertNotEqual(i,'3')

    def test_reversion(self):
        src=dict(text='甲组研究发现',condition='draft',section='结果',split='holdout',protected=['甲组'])
        def case(proposed,verdict):
            return audit.score_row(src,proposed,'win',dict(anchors=verdict,extra='P'),'i','k')
        scores=[case('甲组结果显示','PP'),case('乙组研究发现','PP'),
                case('本段甲组研究发现','PP'),case('甲组研究发现','P?'),case('甲组研究发现','PF')]
        self.assertEqual([r['eligible'] for r in scores],[True,False,False,False,False])
        self.assertEqual(audit.summarize(scores)['holdout_draft']['eligible_and_preferred'],1)

    def test_repair_transitions(self):
        import v3_check
        def case(i,sem='pass',length=True,missing=False,style='tie'):
            return dict(id=i,condition='draft',shape='single',length_ok=length,
                        missing=['term'] if missing else [],semantic=sem,style=style)
        before=[case('1',length=False),case('2'),case('3',sem='fail'),case('4',sem='uncertain'),case('5')]
        after=[case('1',style='win'),case('2',missing=True,style='loss'),case('3',sem='uncertain'),
               case('4'),case('5')]
        drafts={r['id']:dict(text='a') for r in before}
        post={k:dict(text='b' if k!='5' else 'a') for k in drafts}
        source={k:dict(text='c') for k in drafts}
        result=v3_check.transitions(after,before,post,drafts,source)['all']
        self.assertEqual(result['new_hard_cases'],1)
        self.assertEqual(result['to_pass_from_hard'],1)
        self.assertEqual(result['to_uncertain_from_hard'],1)
        self.assertEqual(result['style_changed_by_prior_status']['pass']['loss'],1)
        self.assertEqual(result['unchanged'],1)
        with self.assertRaises(ValueError):
            v3_check.transitions(after,before,drafts,drafts,source)

    def test_integrity(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'ids.jsonl'
            p.write_text('{"id":"1"}\n{"id":"1"}\n',encoding='utf-8')
            with self.assertRaises(ValueError):audit.rows(p,['id'])
            p.write_text('{"id":"1"}\n',encoding='utf-8')
            with self.assertRaises(ValueError):audit.rows(p,['id'],['1','2'])

if __name__=='__main__':unittest.main()
