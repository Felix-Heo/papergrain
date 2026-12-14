"""Replay a fixed synthetic forward test. Standard library, Python 3.10+.

Run in order: python audit.py prepare; python audit.py lock; python audit.py
style; python audit.py finish. Supply the three recorded human-readable JSONL
files at the corresponding steps. "python audit.py verify" never rewrites them.
"""
import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
from statistics import median

ROOT = Path(__file__).resolve().parent
RUN = ROOT / 'run'
TOTAL = 60


def require(condition, msg):
    if not condition:
        raise ValueError(msg)


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def encode(item):
    return (json.dumps(item, ensure_ascii=False, sort_keys=True) + '\n').encode()


def save(name, item, check=False):
    data = b''.join(encode(row) for row in item) if name.endswith('jsonl') else encode(item)
    dest = RUN / name
    if check or dest.exists():
        require(dest.read_bytes() == data, 'different or stale: ' + name)
    else:
        with dest.open('xb') as f:
            f.write(data)


def rows(path, keys, ids=None):
    raw = [json.loads(row) for row in path.read_text(encoding='utf-8').splitlines()]
    for x in raw:
        require(set(keys) <= set(x) and isinstance(x['id'], str) and x['id'].strip(), str(path))
    data = {x['id']:x for x in raw}
    require(len(data)==len(raw), str(path)+' has duplicate id')
    if ids is not None:
        require(set(data)==set(ids), str(path)+' has missing/extra id')
    return data


def size(text):
    return sum(not x.isspace() for x in text)


def fits(x,y):
    return 90*size(x) <= 100*size(y) <= 110*size(x)


def blind_packet(original, edited, salt):
    # Never send an identification key to the judge. Randomize order separately
    # from assignment; identical pairs are ties by construction.
    def rand(prefix):
        return lambda i: sha256(salt + (prefix + i).encode()).digest()
    changed = [i for i in original if edited[i]['text']!=original[i]['text']]
    revised_at_a = set(sorted(changed, key=rand('assignment:'))[:len(changed)//2])
    packet, key = [], {}
    for n, i in enumerate(sorted(changed, key=rand('order:')), 1):
        left, right = original[i]['text'], edited[i]['text']
        if i in revised_at_a:
            left, right = right, left
        rid = f'P{n:03}'
        key[rid] = (i, 'A' if i in revised_at_a else 'B')
        packet.append({'id':rid,'section':original[i]['section'],'A':left,'B':right})
    return packet, key


def summarize(records):
    def agg(rs):
        st = Counter(r['style'] for r in rs)
        good = sum(r['eligible'] and r['style']=='win' for r in rs)
        n = len(rs)
        return {
            'paragraphs':n,
            'changed':sum(r['changed'] for r in rs),
            'unchanged':sum(not r['changed'] for r in rs),
            'length_in_range':sum(r['length_ok'] for r in rs),
            'median_length_ratio':round(median([r['n_after']/r['n_before'] for r in rs]),4) if n else None,
            'all_protected_present':sum(not r['missing'] for r in rs),
            'semantic_pass':sum(r['semantic']=='pass' for r in rs),
            'semantic_fail':sum(r['semantic']=='fail' for r in rs),
            'semantic_uncertain':sum(r['semantic']=='uncertain' for r in rs),
            'style':{k:st[k] for k in ('win','loss','tie','unclear')},
            'eligible_first_pass':sum(r['eligible'] for r in rs),
            'revert':sum(not r['eligible'] for r in rs),
            'changed_after_oracle_reversion':sum(r['eligible'] and r['changed'] for r in rs),
            'eligible_and_preferred':good,
        }
    out = {'all':agg(records)}
    for split in ('dev','holdout'):
        group = [r for r in records if r['split']==split]
        out[split]=agg(group)
        for condition in ('draft','clean'):
            out[split+'_'+condition]=agg([r for r in group if r['condition']==condition])
    return out


def score_row(src, edited_text, style, semantic, source_id, reviewer_id):
    same = src['text']==edited_text
    missing = [p for p in src['protected'] if p not in edited_text]
    length_ok = fits(src['text'],edited_text)
    checks = semantic['anchors']+semantic['extra']
    verdict = 'fail' if 'F' in checks else ('uncertain' if '?' in checks else 'pass')
    return dict(id=source_id, judge_id=reviewer_id, split=src['split'],condition=src['condition'],
        section=src['section'], changed=not same,
        n_before=size(src['text']),n_after=size(edited_text), length_ok=length_ok, missing=missing,
        semantic=verdict, style=style, eligible=not missing and length_ok and verdict=='pass')


def main():
    ap=argparse.ArgumentParser()
    ap.add_argument('stage',choices=['prepare','lock','style','finish','verify'])
    ap.add_argument('--corpus',type=Path,default=ROOT.parent/'corpus')
    args=ap.parse_args()
    check=args.stage=='verify'
    lock=json.loads((RUN/'plan.json').read_text(encoding='utf-8'))
    salt=bytes.fromhex((RUN/'random.hex').read_text())
    require(sha256(salt).hexdigest()==lock['random'],'bad seed')
    require(digest(ROOT/'PROTOCOL.md')==lock['protocol'],'protocol differs')
    require(digest(ROOT/'v1-skill.snapshot.md')==lock['skill'],'v1 skill snapshot differs')
    orig_file=args.corpus/'blind-inputs.jsonl'
    source=rows(orig_file,['id','section','text'])
    require(len(source)==TOTAL and all(set(x)=={'id','section','text'} and size(x['text']) for x in source.values()),'source shape')
    require(len({x['text'] for x in source.values()})==TOTAL,'duplicate text')
    save('input.json',{'plan':digest(RUN/'plan.json'),'input':digest(orig_file)},check)
    if args.stage=='prepare':return
    edits=rows(RUN/'proposed.jsonl',['id','text'],source)
    require(all(set(x)=={'id','text'} and size(x['text']) for x in edits.values()),'edit shape')
    save('proposed.lock.json',{'input':digest(RUN/'input.json'),'edits':digest(RUN/'proposed.jsonl')},check)
    packet,key=blind_packet(source,edits,salt)
    save('pairs.jsonl',packet,check)
    save('pair.lock.json',{'proposed':digest(RUN/'proposed.lock.json'),'pairs':digest(RUN/'pairs.jsonl')},check)
    if args.stage=='lock':
        print(len(packet),'distinct pairs,',TOTAL-len(packet),'identical')
        return
    choices=rows(RUN/'choices.jsonl',['id','pick','reason'],key)
    require(all(x['pick'] in ('A','B','tie','unclear') and x['reason'].strip() for x in choices.values()),'bad choice')
    save('choices.lock.json',{'pairs':digest(RUN/'pair.lock.json'),'choices':digest(RUN/'choices.jsonl')},check)
    labels, refs={},{}
    for split in ('dev','holdout'):
        f=args.corpus/(split+'.jsonl')
        group=rows(f,['id','section','text','split','condition','protected','anchors','topic'])
        require(len(group)==TOTAL//2 and not set(labels)&set(group),'split size/overlap')
        for i,row in group.items():
            require(row['split']==split and row['condition'] in ('draft','clean'),i+' invalid split or condition')
            require(all(row[k]==v for k,v in source[i].items()),i+' text mismatch')
            require(all(p and p in row['text'] for p in row['protected']),i+' absent protected token in original')
            require(row['anchors'] and all(a.strip() for a in row['anchors']),i+' anchor')
        labels.update(group)
        refs[split]=digest(f)
    require(set(labels)==set(source),'different label ids')
    topics=lambda s:{x['topic'] for x in labels.values() if x['split']==s}
    require(not topics('dev')&topics('holdout'),'overlapping topic')
    questions=[]
    unblind={}
    for j,(i,pos) in key.items():
        unblind[i]=(j,pos)
        questions.append({'id':j,'original':source[i]['text'],'proposed':edits[i]['text'],'anchors':labels[i]['anchors']})
    save('semantic-review.jsonl',questions,check)
    save('source.lock.json',dict(refs,style=digest(RUN/'choices.lock.json'),questions=digest(RUN/'semantic-review.jsonl')),check)
    if args.stage=='style':return
    judgments=rows(RUN/'semantic.jsonl',['id','anchors','extra','reason'],key)
    records=[]
    for i,src in source.items():
        j=None
        choice='tie'
        sem={'anchors':'P'*len(labels[i]['anchors']),'extra':'P'}
        if i in unblind:
            j,pos=unblind[i]
            judgment=choices[j]['pick']
            choice=judgment if judgment not in ('A','B') else ('win' if judgment==pos else 'loss')
            sem=judgments[j]
            require(len(sem['anchors'])==len(labels[i]['anchors']) and len(sem['extra'])==1
                and set(sem['anchors']+sem['extra'])<={'P','F','?'} and sem['reason'].strip(),j+' invalid semantic')
        records.append(score_row(labels[i],edits[i]['text'],choice,sem,i,j))
    summary=summarize(records)
    save('outcomes.jsonl',records,check)
    save('summary.json',summary,check)
    save('final.lock.json',{k:digest(RUN/k) for k in ('source.lock.json','semantic.jsonl','outcomes.jsonl','summary.json')},check)
    print(json.dumps(summary,indent=2,ensure_ascii=False))

if __name__=='__main__':main()
