"""Static, scoped Blockly evidence. No execution of library code."""
import argparse,json,re,sys,os
from pathlib import Path
import xml.etree.ElementTree as ET
p=argparse.ArgumentParser()
p.add_argument('--board',required=True,help='exact XML board attribute')
p.add_argument('--base',action='append',required=True,type=Path)
p.add_argument('--lib',action='append',default=[],type=Path)
p.add_argument('--query')
p.add_argument('--mix',type=Path)
p.add_argument('--out',type=Path)
a=p.parse_args()
idx={}; skipped=[]; counts={}
pat=re.compile(r"""(?m)^[ \t]*(?:(export\s+(?:const|let|var|function))\s+(\w+)|(?:Blockly\.)?(Blocks|Arduino|Python|[\w.]+\.forBlock|forBlock)\s*(?:\.\s*(\w+)|\[\s*['"]([^'"]+)['"]\s*\])\s*=)""")
for kind,roots in [('builtin',a.base),('user',a.lib)]:
 for root in roots:
    root=root.resolve()
    if not root.is_dir(): p.error('Missing directory '+str(root))
    origin=kind+':'+str(root)
    counts[origin]=0
    for folder,dirs,files in os.walk(root,onerror=lambda e:skipped.append(str(e))):
        dirs[:]=sorted(d for d in dirs if d not in ('node_modules','.git','dist','build'))
        for name in sorted(files):
            f=Path(folder)/name
            if f.suffix.lower() not in ('.js','.mjs'): continue
            try:
                if f.stat().st_size>5000000: skipped.append(str(f));continue
                src=f.read_text(encoding='utf-8-sig')
            except (OSError,UnicodeError): skipped.append(str(f));continue
            parts=set(x.lower() for x in f.parent.parts)
            hits=list(pat.finditer(src))
            for i,m in enumerate(hits):
                exp,t,reg,d,b=m.groups()
                if exp:
                    if parts & {'blocks','block'}: side='block'
                    elif parts & {'generators','generator'}: side='gen'
                    else: continue
                else: side='block' if reg=='Blocks' else 'gen'
                t=t or d or b
                body=src[m.start():hits[i+1].start() if i+1<len(hits) else len(src)]
                rec=idx.setdefault(t,{}).setdefault(origin,{'block':[],'gen':[]})
                def names(rx): return sorted(set(re.findall(rx,body)))
                rec[side].append(dict(file=str(f),line=src.count('\n',0,m.start())+1,
                  field=names(r"""getFieldValue\(\s*['"]([^'"]+)['"]\s*\)"""),
                  value=names(r"""(?:appendValueInput\(|valueToCode\([^,]+,)\s*['"]([^'"]+)['"]\s*[,)]"""),
                  statement=names(r"""(?:appendStatementInput\(|statementToCode\([^,]+,)\s*['"]([^'"]+)['"]\s*[,)]"""),
                  terms=names(r"""(?:\.|::)([A-Za-z_]\w*)\s*\(""") if side=='gen' else [],preview=body[:250]))
                counts[origin]+=1
errors=[];review=[];used=set()
if a.mix:
    raw=a.mix.read_text(encoding='utf-8-sig')
    root=ET.fromstring(raw[:raw.index('</xml>')+6])
    if root.get('board')!=a.board: errors.append(['board',root.get('board'),a.board])
    ids=set()
    for n in root.iter():
        if n.tag.split('}')[-1] not in ('block','shadow'):continue
        t=n.get('type','');used.add(t); uid=n.get('id')
        if uid and uid in ids:errors.append(['duplicate id',uid])
        if uid:ids.add(uid)
        sources=idx.get(t,{})
        if not sources:errors.append(['unknown',t]);continue
        if len(sources)>1:review.append(['multiple origins',t])
        pairs=[r for r in sources.values() if r['block'] and r['gen']]
        if not pairs:errors.append(['no same-source pair',t]);continue
        if len(pairs)!=1 or any(len(v)!=1 for v in pairs[0].values()):
            review.append(['ambiguous',t]);continue
        mut=next((c.attrib for c in n if c.tag.split('}')[-1]=='mutation'),{})
        slots=set()
        for c in n:
            k=c.tag.split('}')[-1]; key=c.get('name','')
            if k not in ('field','statement','value','next'):continue
            if (k,key) in slots:errors.append(['duplicate slot',t,k,key])
            slots.add((k,key))
            if k=='next':continue
            known=set(pairs[0]['block'][0][k]+pairs[0]['gen'][0][k])
            if t=='controls_if' and re.fullmatch(r'(IF|DO)[0-9]+',key):
                if int(key[2:])>int(mut.get('elseif',0)) or k!=('value' if key.startswith('IF') else 'statement'): errors.append(['branch mutation',key])
                continue
            if t=='controls_if' and key=='ELSE' and mut.get('else')!='1': errors.append(['else mutation',key])
            if t in ('factory_function_return','factory_function_noreturn') and re.fullmatch('ADD[0-9]+',key):
                if int(key[3:])>=int(mut.get('items',0)) or k!='value': errors.append(['argument mutation',key])
                continue
            if key not in known:review.append(['unconfirmed slot',t,k,key])
def unique(x):return list(dict.fromkeys(map(str,x)))
report=dict(board=a.board,registrations=counts,skipped=skipped,types=len(idx),used=sorted(used),errors=unique(errors),review=unique(review))
if a.out:
    if a.out.suffix.lower()!='.json' or a.out.exists():p.error('Use a fresh .json path')
    a.out.write_text(json.dumps(dict(report=report,index=idx),ensure_ascii=False),encoding='utf8')
if a.query:
    q=a.query.casefold()
    report['matches']={t:r for t,r in idx.items() if q in t.casefold() or any(q in v['preview'].casefold() or q in map(str.casefold,v['terms']) for x in r.values() for side in x.values() for v in side)}
print(json.dumps(report,ensure_ascii=False,indent=2))
sys.exit(1 if errors or not idx else 2 if review or skipped or not all(counts.values()) else 0)
