"""Exploratory second comparison. Do not pool these 60 items with the primary."""
from pathlib import Path
import argparse, json, hashlib
import audit as a

SEC = a.ROOT / 'secondary'
MAIN = a.RUN

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('stage',choices=['lock','style','finish','verify'])
    ap.add_argument('--corpus',type=Path,default=a.ROOT.parent/'corpus')
    ap.add_argument('--comparator',type=Path,default=a.ROOT.parent/'comparator'/'revised.jsonl')
    args=ap.parse_args()
    check=args.stage=='verify'
    a.RUN=SEC
    salt=bytes.fromhex((MAIN/'random.hex').read_text())
    a.require(hashlib.sha256(salt).hexdigest()==json.loads((MAIN/'plan.json').read_text())['random'],'bad seed')
    salt=hashlib.sha256(salt+b'extra-ordinary').digest()
    orig=args.corpus/'blind-inputs.jsonl'
    v1=MAIN/'proposed.jsonl'
    ctrl=args.comparator
    a.require(a.digest(orig)=='eb5a9cd26f5a6c51a22a5a32f6e99d8c23456a8efa1fee915298d199ac7e54a7','source differs')
    a.require(a.digest(v1)=='ded765f62545d0c62326beb1837df0004a0d6088db3466cff65621afb3cd33aa','v1 differs')
    a.require(a.digest(ctrl)=='101da1209ca35dcc89d6a45182be3ce272cbd666e18ef3c4b7e48aa837972ca4','comparison differs')
    source=a.rows(orig,['id','text','section'])
    guided=a.rows(v1,['id','text'],source)
    generic=a.rows(ctrl,['id','text'],source)
    full={i:dict(r,section=source[i]['section']) for i,r in generic.items()}
    packet,key=a.blind_packet(full,guided,salt)
    a.save('pairs.jsonl',packet,check)
    a.save('pair.lock.json',dict(blind=a.digest(orig),first=a.digest(v1),ordinary=a.digest(ctrl),pairs=a.digest(SEC/'pairs.jsonl')),check)
    if args.stage=='lock':
        print(len(key),'distinct comparisons',len(source)-len(key),'same')
        return
    choices=a.rows(SEC/'choices.jsonl',['id','pick','reason'],key)
    a.require(all(r['pick'] in ('A','B','tie','unclear') and r['reason'].strip() for r in choices.values()),'choices')
    a.save('choices.lock.json',dict(pairs=a.digest(SEC/'pair.lock.json'),choices=a.digest(SEC/'choices.jsonl')),check)
    labels={}
    for split in ('dev','holdout'):
        f=args.corpus/(split+'.jsonl')
        a.require(a.digest(f)==json.loads((MAIN/'source.lock.json').read_text())[split],'changed anchors')
        labels.update(a.rows(f,['id','text','anchors','protected','condition','split']))
    questions=[]; lookup={}
    for r in packet:
        i,pos=key[r['id']]
        questions.append(dict(r,original=source[i]['text'],anchors=labels[i]['anchors']))
        lookup[i]=(r['id'],pos)
    # Directly equal proposals may differ from their common source. Include
    # those cases in semantics once; exclude truly untouched pairs.
    for i in sorted(set(source)-set(lookup)):
        if generic[i]['text']!=source[i]['text']:
            j=f'Q{len(questions)+1:03}'
            questions.append(dict(id=j,A=generic[i]['text'],B=guided[i]['text'],original=source[i]['text'],anchors=labels[i]['anchors']))
            lookup[i]=(j,'A')
    a.save('semantic-review.jsonl',questions,check)
    if args.stage=='style':
        print(len(questions),'semantic checks')
        return
    checks=a.rows(SEC/'semantic.jsonl',['id','A','B','reason'],[q['id'] for q in questions])
    results={}
    for arm,records in [('guided',guided),('ordinary',generic)]:
        records_out=[]
        for i,src in labels.items():
            j=None
            choice='tie'
            ver='P'*(len(src['anchors'])+1)
            if i in lookup:
                j,pos=lookup[i]
                if arm=='ordinary':pos='A' if pos=='B' else 'B'
                pick=choices.get(j,{}).get('pick','tie')
                choice=pick if pick in ('unclear','tie') else ('win' if pick==pos else 'loss')
                ver=checks[j][pos]
                a.require(len(ver)==1+len(src['anchors']) and set(ver)<={'P','F','?'} and checks[j]['reason'].strip(),j+' invalid flags')
            sem=dict(anchors=ver[:-1],extra=ver[-1])
            records_out.append(a.score_row(src,records[i]['text'],choice,sem,i,j))
        results[arm]=a.summarize(records_out)
        a.save(arm+'.jsonl',records_out,check)
    a.save('summary.json',results,check)
    a.save('final.lock.json',{k:a.digest(SEC/k) for k in ('choices.lock.json','semantic-review.jsonl','semantic.jsonl','guided.jsonl','ordinary.jsonl','summary.json')},check)
    for group in ('all','dev_draft','holdout_draft','holdout_clean'):
        for arm,part in results.items():print(group,arm,part[group])
if __name__=='__main__':main()
