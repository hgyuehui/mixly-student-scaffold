#!/usr/bin/env python3
import argparse, json, re
from pathlib import Path
from expression_ast import parse_expression

COMMENT_RE=re.compile(r'//[^\n]*|/\*.*?\*/',re.S)

def collect_comments(raw):
    out=[]
    for m in COMMENT_RE.finditer(raw):
        txt=m.group(0)
        if txt.startswith('//'): body=txt[2:].strip(); kind='line'
        else:
            body=txt[2:-2]
            body='\n'.join(re.sub(r'^\s*\*\s?','',x).rstrip() for x in body.splitlines()).strip(); kind='block'
        out.append({'start':m.start(),'end':m.end(),'text':body,'comment_kind':kind})
    return out

def mask_comments(raw):
    chars=list(raw)
    for m in COMMENT_RE.finditer(raw):
        for i in range(m.start(),m.end()):
            if chars[i]!='\n': chars[i]=' '
    return ''.join(chars)

def find_matching(src,start,op='{',cl='}'):
    depth=0; quote=None; esc=False
    for i in range(start,len(src)):
        c=src[i]
        if quote:
            if esc: esc=False
            elif c=='\\': esc=True
            elif c==quote: quote=None
            continue
        if c in "'\"": quote=c; continue
        if c==op: depth+=1
        elif c==cl:
            depth-=1
            if depth==0:return i
    return -1

def split_args(s):
    if not s.strip(): return []
    out=[]; start=0; dp=db=dc=0; quote=None; esc=False
    for i,c in enumerate(s):
        if quote:
            if esc: esc=False
            elif c=='\\': esc=True
            elif c==quote: quote=None
            continue
        if c in "'\"": quote=c; continue
        if c=='(': dp+=1
        elif c==')': dp-=1
        elif c=='[': db+=1
        elif c==']': db-=1
        elif c=='{': dc+=1
        elif c=='}': dc-=1
        elif c==',' and dp==db==dc==0:
            out.append(s[start:i].strip()); start=i+1
    out.append(s[start:].strip())
    return out

def nearest_comment(comments,node_start,lower_bound,raw):
    cand=[c for c in comments if lower_bound<=c['end']<=node_start]
    if not cand:return None
    c=cand[-1]
    between=raw[c['end']:node_start]
    if between.strip(): return None
    # At most one blank line between comment and statement.
    if between.count('\n')>2:return None
    return {'text':c['text'],'kind':c['comment_kind'],'source':'source'} if c['text'] else None

def _callee_name(ast):
    if not isinstance(ast,dict): return ''
    if ast.get('kind')=='identifier': return ast.get('name','')
    if ast.get('kind')=='member':
        left=_callee_name(ast.get('object'))
        return (left + ast.get('access','.') if left else '') + ast.get('member','')
    return ''

def parse_calls(stmt, stmt_start, comments, raw, lower_bound):
    # Prefer the expression parser so nested calls such as
    # Serial.println(myPlayer.readFileCounts(...)) stay intact.
    expr=stmt.strip()
    if expr.endswith(';'): expr=expr[:-1].strip()
    ast=parse_expression(expr)
    if isinstance(ast,dict) and ast.get('kind')=='call_expr':
        name=_callee_name(ast.get('callee'))
        args_ast=ast.get('args',[])
        args=[a.get('source','') if isinstance(a,dict) else '' for a in args_ast]
        node={'kind':'call','name':name,'args':args,'arg_asts':args_ast,'source':expr,'span':[stmt_start,stmt_start+len(expr)]}
        cm=nearest_comment(comments,stmt_start,lower_bound,raw)
        if cm: node['comment']=cm
        return [node]
    return []

def add_comment(node,start,comments,raw,lower):
    cm=nearest_comment(comments,start,lower,raw)
    if cm:node['comment']=cm
    return node

def parse_block(src, base_offset, comments, raw):
    nodes=[]; i=0; n=len(src); last_boundary=base_offset
    while i<n:
        if src[i].isspace():i+=1;continue
        abs_i=base_offset+i
        m=re.match(r'if\s*\((.*?)\)\s*\{',src[i:],re.S)
        if m:
            brace=i+m.end()-1; end=find_matching(src,brace)
            if end<0:
                nodes.append(add_comment({'kind':'unresolved','source':src[i:].strip(),'reason':'unclosed if'},abs_i,comments,raw,last_boundary));break
            cond=m.group(1).strip()
            node={'kind':'if','condition':cond,'condition_ast':parse_expression(cond),'body':parse_block(src[brace+1:end],base_offset+brace+1,comments,raw),'elseifs':[],'else_body':[]}
            consumed=end+1
            # Consume C/C++ else-if chains into one semantic if node.
            while True:
                j=consumed
                while j<n and src[j].isspace(): j+=1
                em=re.match(r'else\s+if\s*\((.*?)\)\s*\{',src[j:],re.S)
                if em:
                    ebrace=j+em.end()-1; eend=find_matching(src,ebrace)
                    if eend<0: break
                    ec=em.group(1).strip()
                    node['elseifs'].append({'condition':ec,'condition_ast':parse_expression(ec),'body':parse_block(src[ebrace+1:eend],base_offset+ebrace+1,comments,raw)})
                    consumed=eend+1; continue
                ee=re.match(r'else\s*\{',src[j:],re.S)
                if ee:
                    ebrace=j+ee.end()-1; eend=find_matching(src,ebrace)
                    if eend>=0:
                        node['else_body']=parse_block(src[ebrace+1:eend],base_offset+ebrace+1,comments,raw); consumed=eend+1
                break
            node['source']=src[i:consumed].strip(); node['span']=[abs_i,base_offset+consumed]
            nodes.append(add_comment(node,abs_i,comments,raw,last_boundary)); i=consumed; last_boundary=base_offset+i; continue
        m=re.match(r'while\s*\((.*?)\)\s*\{',src[i:],re.S)
        if m:
            brace=i+m.end()-1; end=find_matching(src,brace)
            if end<0: nodes.append(add_comment({'kind':'unresolved','source':src[i:].strip(),'reason':'unclosed while'},abs_i,comments,raw,last_boundary));break
            cond=m.group(1).strip(); node={'kind':'while','condition':cond,'condition_ast':parse_expression(cond),'body':parse_block(src[brace+1:end],base_offset+brace+1,comments,raw),'source':src[i:end+1].strip(),'span':[abs_i,base_offset+end+1]}
            nodes.append(add_comment(node,abs_i,comments,raw,last_boundary)); i=end+1; last_boundary=base_offset+i; continue
        m=re.match(r'for\s*\((.*?)\)\s*\{',src[i:],re.S)
        if m:
            brace=i+m.end()-1; end=find_matching(src,brace); parts=[x.strip() for x in m.group(1).split(';')]
            if end<0: nodes.append(add_comment({'kind':'unresolved','source':src[i:].strip(),'reason':'unclosed for'},abs_i,comments,raw,last_boundary));break
            node={'kind':'for','header':parts,'body':parse_block(src[brace+1:end],base_offset+brace+1,comments,raw),'source':src[i:end+1].strip(),'span':[abs_i,base_offset+end+1]}
            nodes.append(add_comment(node,abs_i,comments,raw,last_boundary));i=end+1;last_boundary=base_offset+i;continue
        semi=src.find(';',i)
        if semi<0:
            frag=src[i:].strip()
            if frag:nodes.append(add_comment({'kind':'unresolved','source':frag,'reason':'non-statement fragment'},abs_i,comments,raw,last_boundary))
            break
        stmt=src[i:semi+1].strip(); stmt_start=abs_i; i=semi+1
        if not stmt:continue
        od=re.match(r'([A-Za-z_]\w*(?:\s*<[^;]+>)?)\s+([A-Za-z_]\w*)\s*(?:=\s*([A-Za-z_]\w*)\s*\((.*)\)|\((.*)\))?;$',stmt,re.S)
        if od and od.group(1) not in ('int','long','float','double','bool','char','String'):
            typ=od.group(1).strip(); name=od.group(2); ctor=od.group(3) or typ; argtext=(od.group(4) if od.group(3) else od.group(5)) or ''
            args=split_args(argtext) if argtext.strip() else []
            nodes.append(add_comment({'kind':'object_decl','type':typ,'name':name,'constructor':ctor,'args':args,'arg_asts':[parse_expression(a) for a in args],'source':stmt,'span':[stmt_start,base_offset+semi+1]},stmt_start,comments,raw,last_boundary)); last_boundary=base_offset+i; continue
        vd=re.match(r'(?:const\s+)?(?:unsigned\s+)?(?:int|long|float|double|bool|char|String|uint\d+_t|int\d+_t)\s+([A-Za-z_]\w*)\s*(?:=\s*(.*?))?;$',stmt,re.S)
        if vd:
            val=(vd.group(2) or '').strip(); nodes.append(add_comment({'kind':'var_decl','name':vd.group(1),'value':val,'value_ast':parse_expression(val) if val else None,'source':stmt,'span':[stmt_start,base_offset+semi+1]},stmt_start,comments,raw,last_boundary));last_boundary=base_offset+i;continue
        am=re.match(r'([A-Za-z_]\w*)\s*=\s*(.*);$',stmt,re.S)
        if am:
            val=am.group(2).strip(); nodes.append(add_comment({'kind':'assign','name':am.group(1),'value':val,'value_ast':parse_expression(val),'source':stmt,'span':[stmt_start,base_offset+semi+1]},stmt_start,comments,raw,last_boundary));last_boundary=base_offset+i;continue
        calls=parse_calls(stmt,stmt_start,comments,raw,last_boundary)
        if calls:nodes.extend(calls)
        else:nodes.append(add_comment({'kind':'unresolved','source':stmt,'reason':'statement not recognized','span':[stmt_start,base_offset+semi+1]},stmt_start,comments,raw,last_boundary))
        last_boundary=base_offset+i
    return nodes

def main():
    ap=argparse.ArgumentParser();ap.add_argument('source');ap.add_argument('--out',required=True);args=ap.parse_args()
    p=Path(args.source);raw=p.read_text(encoding='utf-8',errors='ignore');comments=collect_comments(raw);src=mask_comments(raw)
    includes=re.findall(r'^\s*#include\s*[<\"]([^>\"]+)[>\"]',raw,re.M)
    funcs=[];occupied=[]
    pat=re.compile(r'\b(?:void|int|long|float|double|bool|String|uint\d+_t|int\d+_t)\s+([A-Za-z_]\w*)\s*\(([^)]*)\)\s*\{',re.M)
    for m in pat.finditer(src):
        brace=m.end()-1;end=find_matching(src,brace)
        if end<0:continue
        f={'name':m.group(1),'params':m.group(2).strip(),'body':parse_block(src[brace+1:end],brace+1,comments,raw),'span':[m.start(),end+1]}
        cm=nearest_comment(comments,m.start(),0,raw)
        if cm:f['comment']=cm
        funcs.append(f);occupied.append((m.start(),end+1))
    top=src
    for a,b in reversed(occupied):top=top[:a]+' '*(b-a)+top[b:]
    # Preprocessor directives are metadata, not C++ statements; blank them before parsing globals.
    top=re.sub(r'^\s*#.*$',lambda m:' '*len(m.group(0)),top,flags=re.M)
    plan={'format':'mixly-semantic-plan/v2','source_file':str(p),'language':'cpp','includes':includes,'comments':comments,
          'globals':parse_block(top,0,comments,raw),'functions':funcs,
          'limitations':['Conservative parser; macros/templates/classes/complex expressions may remain unresolved.']}
    Path(args.out).write_text(json.dumps(plan,ensure_ascii=False,indent=2),encoding='utf-8');print(f'Wrote semantic plan -> {args.out}')
if __name__=='__main__':main()
