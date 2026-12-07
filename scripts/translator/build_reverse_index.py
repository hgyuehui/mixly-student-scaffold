#!/usr/bin/env python3
import argparse,json,re
from pathlib import Path

def norm(s):return s.lower().replace('->','.')
def main():
    ap=argparse.ArgumentParser();ap.add_argument('--generators',required=True);ap.add_argument('--out',required=True);args=ap.parse_args()
    data=json.loads(Path(args.generators).read_text(encoding='utf-8'));idx={'methods':{},'calls':{},'includes':{}}
    for typ,g in data.get('generators',{}).items():
        for m in g.get('method_names',[]):idx['methods'].setdefault(norm(m),[]).append(typ)
        for c in g.get('call_names',[]):idx['calls'].setdefault(norm(c),[]).append(typ)
        for inc in g.get('includes',[]):idx['includes'].setdefault(norm(inc),[]).append(typ)
    for group in idx.values():
        for k in group:group[k]=sorted(set(group[k]))
    Path(args.out).write_text(json.dumps({'format':'mixly-reverse-generator-index/v1',**idx},ensure_ascii=False,indent=2),encoding='utf-8');print(f'Wrote reverse index -> {args.out}')
if __name__=='__main__':main()
