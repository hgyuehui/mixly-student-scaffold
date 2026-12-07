#!/usr/bin/env python3
import argparse, json, re
from pathlib import Path

INCLUDE_RE = re.compile(r'^\s*#include\s*[<\"]([^>\"]+)[>\"]', re.M)
# Conservative Arduino-style global/local object declarations: Type name(args); / Type name;
OBJ_DIRECT_RE = re.compile(r'(?m)^\s*(?:static\s+|const\s+)?([A-Za-z_]\w*(?:::\w+)*)\s+([A-Za-z_]\w*)\s*\(([^;{}]*)\)\s*;')
OBJ_DEFAULT_RE = re.compile(r'(?m)^\s*(?:static\s+|const\s+)?([A-Za-z_]\w*(?:::\w+)*)\s+([A-Za-z_]\w*)\s*;')
OBJ_ASSIGN_CTOR_RE = re.compile(r'(?m)^\s*(?:static\s+|const\s+)?([A-Za-z_]\w*(?:::\w+)*)\s+([A-Za-z_]\w*)\s*=\s*([A-Za-z_]\w*(?:::\w+)*)\s*\(([^;{}]*)\)\s*;')
METHOD_RE = re.compile(r'\b([A-Za-z_]\w*)\s*(?:\.|->)\s*([A-Za-z_]\w*)\s*\((.*?)\)', re.S)
FREE_CALL_RE = re.compile(r'(?<![.>])\b([A-Za-z_]\w*)\s*\((.*?)\)', re.S)

BUILTIN_TYPES = {'int','long','float','double','bool','char','String','void','byte','word','short','unsigned','signed'}
BUILTIN_CALLS = {'if','for','while','switch','sizeof','digitalWrite','digitalRead','analogRead','analogWrite','delay','millis','pinMode'}

def split_args(s):
    if not s.strip(): return []
    out=[]; start=0; depth=0; quote=None; esc=False
    for i,c in enumerate(s):
        if quote:
            if esc: esc=False
            elif c=='\\': esc=True
            elif c==quote: quote=None
            continue
        if c in "'\"": quote=c; continue
        if c in '([{': depth+=1
        elif c in ')]}': depth=max(0,depth-1)
        elif c==',' and depth==0:
            out.append(s[start:i].strip()); start=i+1
    out.append(s[start:].strip())
    return out

def infer_usage_context(raw,start,end):
    before=raw[max(0,start-120):start]
    after=raw[end:min(len(raw),end+40)]
    line_start=raw.rfind('\n',0,start)+1
    stmt_before=raw[line_start:start]
    # Value contexts: assignment/initializer, return, condition, operator participation, nested argument.
    if re.search(r'(?:=|return\s+)$', stmt_before.strip()): return 'value'
    if re.search(r'\b(if|while|for)\s*\([^)]*$', before,re.S): return 'value'
    if re.search(r'[+\-*/%&|^<>!=]\s*$', stmt_before): return 'value'
    if re.match(r'\s*[+\-*/%&|^<>!=]',after): return 'value'
    # Standalone method call ending in semicolon is a statement context.
    if re.match(r'\s*;',after): return 'statement'
    return 'unknown'

def main():
    ap=argparse.ArgumentParser(description='Infer Arduino library object/API usage from C++/INO source')
    ap.add_argument('source'); ap.add_argument('--coverage-report'); ap.add_argument('--out',required=True)
    args=ap.parse_args()
    p=Path(args.source); raw=p.read_text(encoding='utf-8',errors='ignore')
    includes=INCLUDE_RE.findall(raw)
    objects={}
    # Assignment-style constructors first so a default-declaration regex cannot steal the line.
    for m in OBJ_ASSIGN_CTOR_RE.finditer(raw):
        typ,name,ctor_type,args_s=m.groups()
        if typ in BUILTIN_TYPES or name in {'setup','loop'}: continue
        objects[name]={'type':typ,'constructor_type':ctor_type,'constructor_args':split_args(args_s or ''),'declaration_style':'assignment_ctor','span':[m.start(),m.end()]}
    occupied=[tuple(v['span']) for v in objects.values()]
    def overlaps(a,b): return any(not (b<=x or a>=y) for x,y in occupied)
    for regex,style in ((OBJ_DIRECT_RE,'direct_ctor'),(OBJ_DEFAULT_RE,'default_ctor')):
        for m in regex.finditer(raw):
            if overlaps(m.start(),m.end()): continue
            groups=m.groups(); typ,name=groups[:2]; args_s=groups[2] if len(groups)>2 else ''
            if typ in BUILTIN_TYPES or name in {'setup','loop'}: continue
            # Exclude return statements / obvious control fragments that can resemble declarations.
            objects[name]={'type':typ,'constructor_type':typ,'constructor_args':split_args(args_s or ''),'declaration_style':style,'span':[m.start(),m.end()]}
            occupied.append((m.start(),m.end()))
    methods=[]
    for m in METHOD_RE.finditer(raw):
        obj,method,args_s=m.groups(); typ=objects.get(obj,{}).get('type')
        methods.append({'object':obj,'object_type':typ,'method':method,'args':split_args(args_s),'source':m.group(0).strip(),'span':[m.start(),m.end()],'usage_context':infer_usage_context(raw,m.start(),m.end())})
    free=[]
    for m in FREE_CALL_RE.finditer(raw):
        name,args_s=m.groups()
        if name in BUILTIN_CALLS or name in objects or name in {'setup','loop'}: continue
        # Skip calls that are actually method suffixes; regex lookbehind is intentionally conservative.
        prefix=raw[max(0,m.start()-3):m.start()]
        if '.' in prefix or '->' in prefix: continue
        free.append({'name':name,'args':split_args(args_s),'source':m.group(0).strip(),'span':[m.start(),m.end()]})
    coverage=None
    unsupported_sources=set()
    if args.coverage_report and Path(args.coverage_report).exists():
        coverage=json.loads(Path(args.coverage_report).read_text(encoding='utf-8'))
        unsupported_sources={r.get('source') for r in coverage.get('calls',[]) if r.get('status')=='unsupported'}
        for row in methods:
            row['coverage_status']='unsupported' if row['source'] in unsupported_sources else 'unknown_or_candidate'
    by_type={}
    for obj,meta in objects.items():
        ent=by_type.setdefault(meta['type'],{'objects':[],'methods':{},'headers':[]})
        ent['objects'].append({'name':obj,'constructor_args':meta['constructor_args']})
    for row in methods:
        if not row.get('object_type'): continue
        ent=by_type.setdefault(row['object_type'],{'objects':[],'methods':{},'headers':[]})
        meth=ent['methods'].setdefault(row['method'],{'arity':len(row['args']),'examples':[],'coverage_statuses':set(),'usage_contexts':set()})
        meth['arity']=max(meth['arity'],len(row['args'])); meth['examples'].append(row['source'])
        if row.get('coverage_status'): meth['coverage_statuses'].add(row['coverage_status'])
        meth['usage_contexts'].add(row.get('usage_context','unknown'))
    # Heuristic header-to-type association by normalized stem containment.
    for typ,ent in by_type.items():
        nt=re.sub(r'[^a-z0-9]','',typ.lower())
        for h in includes:
            stem=re.sub(r'[^a-z0-9]','',Path(h).stem.lower())
            if stem and (stem in nt or nt in stem): ent['headers'].append(h)
        for meth in ent['methods'].values():
            meth['coverage_statuses']=sorted(meth['coverage_statuses']); meth['usage_contexts']=sorted(meth['usage_contexts']); meth['returns_value']=('value' in meth['usage_contexts'])
    payload={'format':'mixly-library-api/v1','source_file':str(p),'includes':includes,'objects':objects,'method_calls':methods,'free_calls':free,'types':by_type}
    Path(args.out).write_text(json.dumps(payload,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps({'includes':len(includes),'objects':len(objects),'method_calls':len(methods),'types':list(by_type)},ensure_ascii=False))

if __name__=='__main__': main()
