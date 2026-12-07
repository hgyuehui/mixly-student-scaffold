#!/usr/bin/env python3
import argparse, json, re
from pathlib import Path

def candidates(blocks, board, semantic):
    out=[]
    s=semantic.lower()
    for typ,b in blocks.items():
        if board not in b.get('boards',[]): continue
        hints=set(b.get('semantic_hints',[])); low=typ.lower(); score=0; why=[]
        if s in hints: score+=100; why.append('semantic_hint')
        toks=[t for t in re.split(r'[^a-z0-9]+',s) if len(t)>2]
        for t in toks:
            if t in low: score+=8; why.append(f'type:{t}')
        if 'toolbox_top_level' in b.get('evidence',[]): score+=5
        if score: out.append({'type':typ,'score':score,'why':why,'confidence':b.get('confidence',0)})
    return sorted(out,key=lambda x:(x['score'],x['confidence']),reverse=True)

def call_semantic(name):
    n=name.lower()
    mapping={'digitalwrite':'digital_write','digitalread':'digital_read','analogread':'analog_read','analogwrite':'analog_write','delay':'delay','millis':'millis','pinmode':'pinmode'}
    if n in mapping:return mapping[n]
    if n.startswith('serial.'): return 'serial'
    return name

def walk(nodes, blocks, board, matches, unsupported):
    for node in nodes:
        k=node.get('kind')
        sem=None
        if k=='call': sem=call_semantic(node.get('name',''))
        elif k in ('if','while','for'): sem=k
        elif k in ('var_decl','assign'): sem='variable_set'
        elif k=='unresolved': unsupported.append({'status':'UNRESOLVED_SOURCE','node':node}); continue
        if sem:
            c=candidates(blocks,board,sem)[:8]
            if c: matches.append({'semantic':sem,'source':node.get('source',''),'candidates':c,'selected':c[0] if c[0]['score']>=20 else None})
            else: unsupported.append({'status':'UNSUPPORTED_NATIVE_BLOCK','semantic':sem,'source':node.get('source','')})
        if k in ('if','while','for'): walk(node.get('body',[]),blocks,board,matches,unsupported)

def main():
    ap=argparse.ArgumentParser(); ap.add_argument('--registry',required=True); ap.add_argument('--semantic-plan',required=True); ap.add_argument('--board',required=True); ap.add_argument('--out',required=True); args=ap.parse_args()
    reg=json.loads(Path(args.registry).read_text(encoding='utf-8')); plan=json.loads(Path(args.semantic_plan).read_text(encoding='utf-8'))
    if args.board not in reg.get('boards',{}): raise SystemExit(f'Unknown board: {args.board}')
    matches=[]; unsupported=[]; blocks=reg['blocks']
    walk(plan.get('globals',[]),blocks,args.board,matches,unsupported)
    for f in plan.get('functions',[]): walk(f.get('body',[]),blocks,args.board,matches,unsupported)
    report={'format':'mixly-match-report/v1','board':args.board,'matches':matches,'unsupported':unsupported,
            'note':'Selected candidates are suggestions unless score is strong; workspace construction must still validate exact socket mappings.'}
    Path(args.out).write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8'); print(f'Wrote match report -> {args.out}')
if __name__=='__main__': main()
