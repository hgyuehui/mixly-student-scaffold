#!/usr/bin/env python3
import argparse,json,re
from pathlib import Path

def walk(nodes):
    for n in nodes:
        yield n
        for key in ('body',):
            if isinstance(n.get(key),list):yield from walk(n[key])

def method_of(name):
    name=name.replace('->','.')
    return name.split('.')[-1] if '.' in name else None

def main():
    ap=argparse.ArgumentParser();ap.add_argument('--semantic-plan',required=True);ap.add_argument('--registry',required=True);ap.add_argument('--reverse-index');ap.add_argument('--out',required=True);args=ap.parse_args()
    sem=json.loads(Path(args.semantic_plan).read_text(encoding='utf-8'));reg=json.loads(Path(args.registry).read_text(encoding='utf-8'));rev=json.loads(Path(args.reverse_index).read_text(encoding='utf-8')) if args.reverse_index and Path(args.reverse_index).exists() else {'methods':{},'calls':{}}
    hints={h for b in reg.get('blocks',{}).values() for h in b.get('semantic_hints',[])}
    builtin={'digitalWrite':'digital_write','digitalRead':'digital_read','analogRead':'analog_read','analogWrite':'analog_write','delay':'delay','millis':'millis','pinMode':'pinmode'}
    rows=[]
    nodes=[]
    nodes+=list(walk(sem.get('globals',[])))
    for f in sem.get('functions',[]):nodes+=list(walk(f.get('body',[])))
    for n in nodes:
        if n.get('kind')!='call':continue
        name=n.get('name','');base=name.split('.')[-1].split('->')[-1];semname=builtin.get(name)
        if semname and semname in hints:status='native-semantic';cands=[]
        else:
            meth=method_of(name)
            cands=(rev.get('methods',{}).get((meth or '').lower(),[]) if meth else []) or rev.get('calls',{}).get(base.lower(),[])
            status='generator-candidate' if cands else 'unsupported'
        rows.append({'source':n.get('source'),'call':name,'status':status,'candidate_blocks':cands,'comment':n.get('comment')})
    total=len(rows);native=sum(r['status']=='native-semantic' for r in rows);cand=sum(r['status']=='generator-candidate' for r in rows);unsupported=total-native-cand
    payload={'format':'mixly-coverage-report/v1','total_calls':total,'native_semantic':native,'generator_candidates':cand,'unsupported':unsupported,'potential_coverage_pct':round((native+cand)*100/total,1) if total else 100.0,'calls':rows}
    Path(args.out).write_text(json.dumps(payload,ensure_ascii=False,indent=2),encoding='utf-8');print(json.dumps({k:payload[k] for k in ('total_calls','native_semantic','generator_candidates','unsupported','potential_coverage_pct')},ensure_ascii=False))
if __name__=='__main__':main()
