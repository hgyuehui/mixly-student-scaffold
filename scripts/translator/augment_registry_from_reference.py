#!/usr/bin/env python3
import argparse,json
from pathlib import Path

def merge_meta(a,b):
    out=dict(a)
    for k in ('boards','categories','fields','values','statements','evidence','semantic_hints'):
        out[k]=sorted(set(a.get(k,[]))|set(b.get(k,[])))
    fd=dict(a.get('field_defaults',{})); fd.update({k:v for k,v in b.get('field_defaults',{}).items() if k not in fd}); out['field_defaults']=fd
    sh=dict(a.get('shadows',{})); sh.update(b.get('shadows',{})); out['shadows']=sh
    out['mutations']=a.get('mutations',[]) or b.get('mutations',[])
    out['sources']=(a.get('sources',[])+b.get('sources',[]))[:50]
    out['confidence']=max(a.get('confidence',0),b.get('confidence',0))
    return out

def main():
    ap=argparse.ArgumentParser(); ap.add_argument('--registry',required=True); ap.add_argument('--reference',required=True); ap.add_argument('--out',required=True); args=ap.parse_args()
    reg=json.loads(Path(args.registry).read_text(encoding='utf-8')); ref=json.loads(Path(args.reference).read_text(encoding='utf-8'))
    reg.setdefault('blocks',{}); reg.setdefault('boards',{})
    for board,meta in ref.get('boards',{}).items(): reg['boards'].setdefault(board,meta)
    added=0; merged=0
    for typ,b in ref.get('blocks',{}).items():
        if typ in reg['blocks']:
            reg['blocks'][typ]=merge_meta(reg['blocks'][typ],b); merged+=1
        else: reg['blocks'][typ]=b; added+=1
    reg['block_count']=len(reg['blocks']); reg['reference_merge']={'added':added,'merged':merged,'source':args.reference}
    Path(args.out).write_text(json.dumps(reg,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps(reg['reference_merge'],ensure_ascii=False))
if __name__=='__main__':main()
