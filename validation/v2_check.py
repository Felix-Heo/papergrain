"""Shared scoring for rounds two and three. No network or model calls."""
import argparse, json
from hashlib import sha256
from pathlib import Path
import audit as a




def summarize(rows):
    groups={}
    for sub in ('all','single','multi'):
        for kind in ('all','draft','clean'):
            rs=[r for r in rows if (sub=='all' or r['shape']==sub) and (kind=='all' or r['condition']==kind)]
            groups[sub+'_'+kind]=dict(a.summarize(rs)['all'],paragraph_count_changes=sum(r['boundary_change'] for r in rs))
    return groups


def main(series='v2', transition_report=None):
    ROOT = a.ROOT / series
    ap=argparse.ArgumentParser()
    ap.add_argument('arm',choices=['primary','secondary'])
    ap.add_argument('stage',choices=['lock','style','finish','verify'])
    ap.add_argument('--corpus',type=Path,default=a.ROOT.parent/('corpus_'+series))
    ap.add_argument('--editor',type=Path,default=a.ROOT.parent/(series+'_editor')/'proposed.jsonl')
    ap.add_argument('--comparator',type=Path,default=a.ROOT.parent/(series+'_comparator')/'revised.jsonl')
    args=ap.parse_args()
    primary=args.arm=='primary'; check=args.stage=='verify'
    a.RUN=ROOT/args.arm
    d=a.RUN
    plan=json.loads((ROOT/'plan.json').read_text())
    salt=bytes.fromhex((ROOT/'random.hex').read_text())
    a.require(sha256(salt).hexdigest()==plan['random'],'random changed')
    a.require(a.digest(ROOT/'PROTOCOL.md')==plan['protocol'],'protocol changed')
    if series=='v2':
        a.require(a.digest(a.ROOT/'v2-skill.snapshot.md')==plan['skill'],'v2 skill snapshot differs')
    else:
        a.require(a.digest(ROOT/'SKILL.sha256')==plan['bundle'],'v3 skill bundle digest differs')
        a.require(a.digest(ROOT/'design.json')==plan['design'],'v3 protocol design differs')
        a.require(a.digest(args.comparator)==plan['draft'],'v3 first draft changed')
    salt=sha256(salt+series.encode()+b':'+args.arm.encode()).digest()
    inp=args.corpus/'blind-inputs.jsonl'; ref=args.corpus/'holdout.jsonl'
    a.require(a.digest(inp)==plan['input'] and a.digest(ref)==plan['reference'],'sources changed')
    src=a.rows(inp,['id','section','text'])
    a.require(len(src)==plan.get('n',30) and len({r['text'] for r in src.values()})==len(src),'size or repeated input')
    guided=a.rows(args.editor,['id','text'],src)
    other=src if primary else a.rows(args.comparator,['id','text'],src)
    a.require(all(r['text'].strip() for version in (guided,other) for r in version.values()),'empty proposal')
    if series=='v3':
        first=a.rows(args.comparator,['id','text'],src)
        joint=[dict(id=i,section=row['section'],original=row['text'],draft=first[i]['text']) for i,row in src.items()]
        a.require((ROOT/'editor-inputs.jsonl').read_bytes()==b''.join(a.encode(r) for r in joint),'paired editor input differs')
        a.require(a.digest(ROOT/'editor-inputs.jsonl')==plan['joint'],'editor input hash changed')
    base={i:dict(row,section=src[i]['section']) for i,row in other.items()}
    packet,key=a.blind_packet(base,guided,salt)
    a.save('pairs.jsonl',packet,check)
    a.save('pair.lock.json',dict(plan=a.digest(ROOT/'plan.json'),editor=a.digest(args.editor),
      baseline=a.digest(inp if primary else args.comparator),pairs=a.digest(d/'pairs.jsonl')),check)
    if args.stage=='lock':
        print(args.arm,len(packet),'changed,',len(src)-len(packet),'unchanged',a.digest(d/'pairs.jsonl'))
        return
    choices=a.rows(d/'choices.jsonl',['id','pick','reason'],key)
    a.require(all(row['pick'] in ('A','B','tie','unclear') and row['reason'].strip() for row in choices.values()),'invalid choice')
    a.save('choices.lock.json',dict(pairs=a.digest(d/'pair.lock.json'),choices=a.digest(d/'choices.jsonl')),check)
    labels=a.rows(ref,['id','section','text','anchors','protected','condition','split'],src)
    a.require(sum(r['condition']=='draft' for r in labels.values())==plan.get('drafts',21),'wrong draft count')
    a.require(sum(r['condition']=='clean' for r in labels.values())==plan.get('clean',9),'wrong clean count')
    for i,r in labels.items():
        a.require(all(r[k]==v for k,v in src[i].items()) and all(t and t in r['text'] for t in r['protected']),i+' reference mismatch')
    questions=[]; lookup={}
    for pair in packet:
        j=pair['id']; i,pos=key[j]
        lookup[i]=(j,pos)
        if primary:
            q=dict(id=j,original=src[i]['text'],proposed=guided[i]['text'],anchors=labels[i]['anchors'])
        else:
            q=dict(pair,original=src[i]['text'],anchors=labels[i]['anchors'])
        questions.append(q)
    for i in sorted(set(src)-set(lookup)):
        if guided[i]['text']!=src[i]['text']:
            j=f'Q{len(questions)+1:03}'
            questions.append(dict(id=j,A=other[i]['text'],B=guided[i]['text'],original=src[i]['text'],anchors=labels[i]['anchors']))
            lookup[i]=(j,'B')
    a.save('semantic-review.jsonl',questions,check)
    if args.stage=='style':
        print(len(questions),'cases',a.digest(d/'semantic-review.jsonl'))
        return
    keys=['id','anchors','extra','reason'] if primary else ['id','A','B','reason']
    answers=a.rows(d/'semantic.jsonl',keys,[q['id'] for q in questions])
    arms=[('guided',guided)] if primary else [('guided',guided),('ordinary',other)]
    totals={}
    judged={}
    for arm,version in arms:
        rows=[]
        for i,r in labels.items():
            j=None
            choice='tie'; verdict='P'*(len(r['anchors'])+1)
            if i in lookup:
                j,pos=lookup[i]
                if arm=='ordinary':pos='B' if pos=='A' else 'A'
                pick=choices.get(j,{}).get('pick','tie')
                choice=pick if pick in ('unclear','tie') else ('win' if pick==pos else 'loss')
                ans=answers[j]
                verdict=ans['anchors']+ans['extra'] if primary else ans[pos]
                a.require(len(verdict)==len(r['anchors'])+1 and set(verdict)<={'P','F','?'} and ans['reason'].strip(),j+' invalid semantic flags')
                if version[i]['text']==r['text']:
                    a.require(set(verdict)=={'P'},j+' unchanged vs original should pass by convention')
            row=a.score_row(r,version[i]['text'],choice,dict(anchors=verdict[:-1],extra=verdict[-1]),i,j)
            def nparas(s):return len([line for line in s.splitlines() if line.strip()])
            row['shape']='multi' if nparas(r['text'])>1 else 'single'
            row['boundary_change']=nparas(r['text'])!=nparas(version[i]['text'])
            rows.append(row)
        a.save(arm+'.jsonl',rows,check)
        totals[arm]=summarize(rows)
        judged[arm]=rows
    a.save('summary.json',totals,check)
    files=['choices.lock.json','semantic-review.jsonl','semantic.jsonl','summary.json']+[n+'.jsonl' for n,_ in arms]
    if not primary and transition_report:
        transitions=transition_report(judged['guided'],judged['ordinary'],guided,other,src)
        a.save('transitions.json',transitions,check)
        files.append('transitions.json')
    a.save('final.lock.json',{k:a.digest(d/k) for k in files},check)
    for arm,values in totals.items():
        for k in ('all_all','all_draft','all_clean','single_draft','multi_draft'):
            print(args.arm,arm,k,values[k])


if __name__=='__main__':main()
