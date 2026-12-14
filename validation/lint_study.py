"""Compare read-only tool output against trial constraints, not writing quality."""
import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import runpy
import audit

def run(corpus,ordinary,tool,proposed=audit.RUN/'proposed.jsonl',splits=('dev','holdout')):
    compare=runpy.run_path(str(tool))['compare']
    source={i:r for key in splits for i,r in audit.rows(corpus/(key+'.jsonl'),['id','text','protected','split']).items()}
    result={'tool':sha256(tool.read_bytes()).hexdigest()}
    for arm,p in [('skill',proposed),('ordinary',ordinary)]:
        edits=audit.rows(p,['id','text'],source)
        samples=[]
        for i,row in source.items():
            s,e=row['text'],edits[i]['text']
            plain=compare(s,e)
            keyed=compare(s,e,terms=row['protected'])
            samples.append({'id':i,'split':row['split'],'plain':plain['status'],'with_terms':keyed['status'],
                        'rules':[z['rule'] for z in plain['findings']]})
        result[arm]={key:dict(Counter(s[key] for s in samples)) for key in ('plain','with_terms')}
        result[arm]['cases']=samples
    return result

if __name__=='__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('tool',type=Path)
    ap.add_argument('--corpus',type=Path,default=audit.ROOT.parent/'corpus')
    ap.add_argument('--comparator',type=Path,default=audit.ROOT.parent/'comparator'/'revised.jsonl')
    ap.add_argument('--round',choices=('v1','v2','v3'),default='v1')
    args=ap.parse_args()
    if args.round=='v1':
        result=run(args.corpus,args.comparator,args.tool)
    else:
        base=audit.ROOT.parent
        result=run(base/('corpus_'+args.round),base/(args.round+'_comparator')/'revised.jsonl',args.tool,
                   base/(args.round+'_editor')/'proposed.jsonl',('holdout',))
    print(json.dumps(result,ensure_ascii=False,indent=2))
