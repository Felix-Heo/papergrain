"""Rerun round three on the exact same initial edits. No external services."""
from collections import Counter
import audit as a
import v2_check

def gate(row):
    if not row['length_ok'] or row['missing'] or row['semantic']=='fail':
        return 'hard'
    if row['semantic']=='uncertain':
        return 'uncertain'
    return 'pass'

def transitions(reviews,initial,post,drafts,source):
    first={r['id']:r for r in initial}
    details=[]
    for r in reviews:
        i=r['id']
        left=first[i]
        changed=drafts[i]['text']!=post[i]['text']
        if not changed:
            a.require(left['semantic']==r['semantic'] and r['style']=='tie',i+' inconsistent unchanged pair')
        def issues(t):
            return [k for k,hit in [('length',not t['length_ok']),('literal',bool(t['missing'])),
                       ('semantic',t['semantic']=='fail')] if hit]
        before,after=issues(left),issues(r)
        details.append(dict(id=i,condition=r['condition'],shape=r['shape'],changed=changed,
            before=gate(left),after=gate(r),style=r['style'],
            newly_introduced=sorted(set(after)-set(before)),removed=sorted(set(before)-set(after)),
            restored_source=changed and post[i]['text']==source[i]['text']))
    def groups(rs):
        def styles(xs):
            n=Counter(x['style'] for x in xs)
            return {k:n[k] for k in ('win','loss','tie','unclear')}
        changed=[x for x in rs if x['changed']]
        n=Counter((x['before'],x['after']) for x in rs)
        labels=['pass','hard','uncertain']
        return {
            'cases':len(rs),'changed':len(changed),'unchanged':len(rs)-len(changed),
            'restored_source':sum(x['restored_source'] for x in changed),
            'new_hard_cases':sum(n[k,'hard'] for k in ('pass','uncertain')),
            'pass_to_not_pass':n['pass','hard']+n['pass','uncertain'],
            'to_pass_from_hard':n['hard','pass'],'to_uncertain_from_hard':n['hard','uncertain'],
            'still_hard':n['hard','hard'],
            'new_issue_types':dict(Counter(k for x in rs for k in x['newly_introduced'])),
            'removed_issue_types':dict(Counter(k for x in rs for k in x['removed'])),
            'transitions':{left:{right:n[left,right] for right in labels} for left in labels},
            'style_all':styles(rs),'style_changed':styles(changed),
            'style_changed_by_prior_status':{k:styles([x for x in changed if x['before']==k]) for k in labels},
        }
    return {'all':groups(details),'draft':groups([x for x in details if x['condition']=='draft']),
        'clean':groups([x for x in details if x['condition']=='clean']),'rows':details}

if __name__=='__main__':
    v2_check.main('v3',transitions)
