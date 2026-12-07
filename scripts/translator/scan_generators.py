#!/usr/bin/env python3
import argparse,json,re
from pathlib import Path

ASSIGN_PATTERNS=[
 re.compile(r"(?:Blockly\.)?(?:Arduino|Python|MicroPython)?\.?forBlock\s*\[\s*['\"]([^'\"]+)['\"]\s*\]\s*=\s*function\s*\([^)]*\)\s*\{",re.M),
 re.compile(r"Blockly\.(?:Arduino|Python|MicroPython)\s*\[\s*['\"]([^'\"]+)['\"]\s*\]\s*=\s*function\s*\([^)]*\)\s*\{",re.M),
 re.compile(r"Blockly\.(?:Arduino|Python|MicroPython)\.([A-Za-z0-9_]+)\s*=\s*function\s*\([^)]*\)\s*\{",re.M),
]

def match_brace(s,start):
    d=0;quote=None;esc=False
    for i in range(start,len(s)):
        c=s[i]
        if quote:
            if esc:esc=False
            elif c=='\\':esc=True
            elif c==quote:quote=None
            continue
        if c in "'\"`":quote=c;continue
        if c=='{':d+=1
        elif c=='}':
            d-=1
            if d==0:return i
    return -1

def signatures(body):
    methods=set(re.findall(r'\.([A-Za-z_]\w*)\s*\(',body))
    calls=set(re.findall(r'\b([A-Za-z_]\w*)\s*\(',body))
    calls={x for x in calls if x not in {'if','for','while','switch','function','String','Number'}}
    includes=set(re.findall(r'#include\s*[<\"]([^>\"]+)[>\"]',body))
    defs=[];setups=[]
    for m in re.finditer(r'(?:definitions_|definitions)\s*\[.*?\]\s*=\s*([^;]+);',body,re.S):defs.append(m.group(1)[:500])
    for m in re.finditer(r'(?:setups_|setups)\s*\[.*?\]\s*=\s*([^;]+);',body,re.S):setups.append(m.group(1)[:500])
    generated_literals=[]
    for q in re.findall(r"['\"]([^'\"\n]{3,300})['\"]",body):
        if '(' in q or '#include' in q:generated_literals.append(q)
    return {'method_names':sorted(methods),'call_names':sorted(calls),'includes':sorted(includes),'definition_fragments':defs,'setup_fragments':setups,'generated_literals':generated_literals[:30]}

def main():
    ap=argparse.ArgumentParser();ap.add_argument('--mixly-root',required=True);ap.add_argument('--out',required=True);args=ap.parse_args()
    root=Path(args.mixly_root).expanduser().resolve();records={}
    for p in root.rglob('*'):
        if not p.is_file() or p.suffix.lower() not in {'.js','.ts','.mjs','.cjs'}:continue
        try:
            if p.stat().st_size>12_000_000:continue
            txt=p.read_text(encoding='utf-8',errors='ignore')
        except Exception:continue
        for pat in ASSIGN_PATTERNS:
            for m in pat.finditer(txt):
                typ=m.group(1);brace=txt.find('{',m.end()-1);end=match_brace(txt,brace)
                if end<0:continue
                body=txt[brace+1:end];sig=signatures(body)
                r=records.setdefault(typ,{'type':typ,'sources':[],'method_names':set(),'call_names':set(),'includes':set(),'definition_fragments':[],'setup_fragments':[],'generated_literals':[]})
                r['sources'].append(str(p));r['method_names'].update(sig['method_names']);r['call_names'].update(sig['call_names']);r['includes'].update(sig['includes']);r['definition_fragments']+=sig['definition_fragments'];r['setup_fragments']+=sig['setup_fragments'];r['generated_literals']+=sig['generated_literals']
    out={}
    for typ,r in records.items():
        out[typ]={**r,'method_names':sorted(r['method_names']),'call_names':sorted(r['call_names']),'includes':sorted(r['includes']),'sources':r['sources'][:20],'definition_fragments':r['definition_fragments'][:20],'setup_fragments':r['setup_fragments'][:20],'generated_literals':r['generated_literals'][:40]}
    payload={'format':'mixly-generator-registry/v1','mixly_root':str(root),'generator_count':len(out),'generators':dict(sorted(out.items()))}
    Path(args.out).write_text(json.dumps(payload,ensure_ascii=False,indent=2),encoding='utf-8');print(f'Wrote {len(out)} generator records -> {args.out}')
if __name__=='__main__':main()
