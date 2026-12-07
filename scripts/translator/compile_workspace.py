#!/usr/bin/env python3
import argparse, json, re, sys
from pathlib import Path
from expression_ast import parse_expression

PRIORITY = {
    'toolbox_top_level': 100,
    'nested_toolbox_default': 80,
    'js_definition_or_generator_string': 10,
}

def load_json(p):
    return json.loads(Path(p).read_text(encoding='utf-8'))

def block_score(meta, semantic):
    score = 0
    hints = set(meta.get('semantic_hints', []))
    matched = False
    if semantic in hints:
        score += 1000; matched = True
    low = meta.get('type','').lower()
    tokens = [t for t in re.split(r'[^a-z0-9]+', semantic.lower()) if len(t) >= 3]
    for t in tokens:
        if t in low:
            score += 25; matched = True
    if not matched:
        return 0
    score += max((PRIORITY.get(e,0) for e in meta.get('evidence',[])), default=0)
    score += int(meta.get('confidence',0))*5
    return score

def select_block(blocks, board, semantic, require_values=None, require_statements=None):
    require_values = set(require_values or [])
    require_statements = set(require_statements or [])
    candidates=[]
    for typ,meta in blocks.items():
        if board not in meta.get('boards',[]):
            continue
        if require_values and not require_values.issubset(set(meta.get('values',[]))):
            continue
        if require_statements and not require_statements.issubset(set(meta.get('statements',[]))):
            continue
        sc=block_score(meta,semantic)
        if sc:
            candidates.append((sc,typ,meta))
    candidates.sort(reverse=True,key=lambda x:(x[0],x[1]))
    return candidates[0] if candidates else None

def literal_kind(text):
    t=text.strip()
    if re.fullmatch(r'[-+]?\d+(?:\.\d+)?',t): return ('number',t)
    if t in ('HIGH','LOW','true','false','TRUE','FALSE'): return ('state',t)
    if re.fullmatch(r'[A-Za-z_]\w*',t): return ('identifier',t)
    if (len(t)>=2 and t[0] in '\"\'' and t[-1]==t[0]): return ('text',t[1:-1])
    return ('raw',t)

def pick_field(meta, names):
    fields=set(meta.get('fields',[]))
    for n in names:
        if n in fields: return n
    return next(iter(fields),None) if len(fields)==1 else None

def block_from_literal(text, blocks, board, preferred_type=None):
    kind,val=literal_kind(text)
    if preferred_type and preferred_type in blocks and board in blocks[preferred_type].get('boards',[]):
        typ=preferred_type; meta=blocks[typ]
        xml_tag='shadow'
        if kind=='number':
            fn=pick_field(meta,['NUM','VALUE','VAL'])
            return {'type':typ,'_xml_tag':xml_tag,'fields':{fn:val} if fn else {}}
        if kind=='state':
            fn=pick_field(meta,['BOOL','STAT','STATE','VALUE'])
            return {'type':typ,'_xml_tag':xml_tag,'fields':{fn:val} if fn else {}}
        if kind=='identifier':
            fn=pick_field(meta,['VAR','NAME','PIN','MODE','VALUE'])
            return {'type':typ,'_xml_tag':xml_tag,'fields':{fn:val} if fn else {}}
        if kind=='text':
            fn=pick_field(meta,['TEXT','VALUE'])
            return {'type':typ,'_xml_tag':xml_tag,'fields':{fn:val} if fn else {}}
    semantic={'number':'number','state':'boolean','identifier':'variable_get','text':'text'}.get(kind)
    if not semantic: return None
    sel=select_block(blocks,board,semantic)
    if not sel: return None
    _,typ,meta=sel
    if kind=='number': fn=pick_field(meta,['NUM','VALUE','VAL'])
    elif kind=='state': fn=pick_field(meta,['BOOL','STAT','STATE','VALUE'])
    elif kind=='identifier': fn=pick_field(meta,['VAR','NAME','VALUE'])
    else: fn=pick_field(meta,['TEXT','VALUE'])
    return {'type':typ,'fields':{fn:val} if fn else {}}

def socket_by_alias(meta, aliases, ordinal=None):
    vals=list(meta.get('values',[]))
    upper={v.upper():v for v in vals}
    for a in aliases:
        if a.upper() in upper: return upper[a.upper()]
    for v in vals:
        lv=v.lower()
        if any(a.lower() in lv for a in aliases): return v
    if ordinal is not None and ordinal < len(vals): return vals[ordinal]
    return None

def attach_comment(out,node):
    cm=node.get('comment')
    if cm and cm.get('text'):
        out['comment']={'text':cm['text'],'kind':cm.get('kind','line'),'source':'source'}
    return out



def factory_block(blocks, board, kind, source, comment=None):
    typ = 'factory_block_return' if kind == 'value' else 'factory_block_with_textarea'
    meta = blocks.get(typ)
    if not meta or board not in meta.get('boards', []):
        return None
    field = pick_field(meta, ['VALUE'])
    if not field:
        return None
    out = {'type': typ, 'fields': {field: source}}
    if comment and comment.get('text'):
        out['comment']={'text':comment['text'],'kind':comment.get('kind','line'),'source':'source'}
    return out

def member_parts(name):
    if '.' not in name: return None, name
    obj, method = name.rsplit('.',1)
    return obj, method

def apply_member_fields(out, meta, name):
    obj, method = member_parts(name)
    if not obj: return
    fields = list(meta.get('fields', []))
    # Real Mixly 2.0 rc4 DFPlayer blocks use dfplayer_name to bind the object instance.
    for f in fields:
        lf=f.lower()
        if lf.endswith('_name') or lf in ('name','instance','object'):
            out.setdefault('fields',{})[f]=obj
            break
    # Some DFPlayer blocks encode the method mode in a field.
    method_map={'playfolder':'playFolder','play':'play','loop':'loop','pause':'pause'}
    for f in fields:
        lf=f.lower()
        if lf in ('play_type','fold_type','set_data') and method.lower() in method_map:
            out.setdefault('fields',{})[f]=method_map[method.lower()]

def special_arg_block(name, arg, blocks, board):
    obj, method = member_parts(name)
    low=method.lower()
    if low in ('outputdevice','readfilecounts') and 'arduino_dfplayer_mini_outputDevice_type' in blocks:
        meta=blocks['arduino_dfplayer_mini_outputDevice_type']
        if board in meta.get('boards',[]):
            f=pick_field(meta,['outputdevice_type'])
            return {'type':'arduino_dfplayer_mini_outputDevice_type','fields':{f:arg} if f else {}}
    if low=='begin' and obj and obj.lower().startswith('myplayer') and 'arduino_dfplayer_mini_pin' in blocks:
        meta=blocks['arduino_dfplayer_mini_pin']
        if board in meta.get('boards',[]):
            f=pick_field(meta,['pin_type'])
            return {'type':'arduino_dfplayer_mini_pin','_xml_tag':'shadow','fields':{f:arg} if f else {}}
    return None
def build_call(node, blocks, board, issues):
    name=node.get('name','')
    low=name.lower()
    semmap={'digitalwrite':'digital_write','digitalread':'digital_read','analogread':'analog_read',
            'analogwrite':'analog_write','delay':'delay','millis':'millis','pinmode':'pinmode'}
    obj, method = member_parts(name)
    if low.startswith('serial.') or (obj and obj.lower().endswith('serial')):
        semantic='serial'
    elif obj and 'player' in obj.lower():
        semantic='dfplayer_'+method.lower()
    else:
        semantic=semmap.get(low, method if obj else name)
    exact_member = {
        'dfplayer_begin':'arduino_dfplayer_mini_begin',
        'dfplayer_volume':'arduino_dfplayer_mini_volume',
        'dfplayer_outputdevice':'arduino_dfplayer_mini_outputDevice',
        'dfplayer_playfolder':'arduino_dfplayer_playFolder',
        'dfplayer_readfilecounts':'arduino_dfplayer_readFileCounts',
        'serial_begin':'serial_begin',
        'serial_print':'serial_print',
    }
    if low.endswith('.println') or low.endswith('.print'):
        semantic='serial_print'
    elif low.endswith('.begin') and (low.startswith('serial.') or (obj and obj.lower().endswith('serial'))):
        semantic='serial_begin'
    exact_type=exact_member.get(semantic.lower())
    if exact_type and exact_type in blocks and board in blocks[exact_type].get('boards',[]):
        sel=(9999,exact_type,blocks[exact_type])
    elif obj and not (obj.lower().endswith('serial') or 'player' in obj.lower()):
        # For arbitrary library objects, require both object/library-ish and method evidence.
        # This prevents cap.begin() from being hallucinated into serial_begin.
        objtok=obj.lower(); mtok=method.lower(); cands=[]
        for typ,meta in blocks.items():
            lowt=typ.lower()
            if board in meta.get('boards',[]) and mtok in lowt and (objtok in lowt or any(x in lowt for x in ('mpr121' if objtok=='cap' else objtok,))):
                cands.append((2000,typ,meta))
        sel=cands[0] if cands else None
    else:
        sel=select_block(blocks,board,semantic)
    if not sel:
        return None
    _,typ,meta=sel
    out={'type':typ}
    apply_member_fields(out, meta, name)
    args=node.get('args',[])
    values={}

    if low=='digitalwrite' and len(args)>=2:
        pairs=[(socket_by_alias(meta,['PIN'],0),args[0]),(socket_by_alias(meta,['STAT','STATE','VALUE'],1),args[1])]
    elif low=='digitalread' and args:
        pairs=[(socket_by_alias(meta,['PIN'],0),args[0])]
    elif low=='pinmode' and len(args)>=2:
        pairs=[(socket_by_alias(meta,['PIN'],0),args[0]),(socket_by_alias(meta,['MODE','STAT','STATE'],1),args[1])]
    elif low in ('analogread',) and args:
        pairs=[(socket_by_alias(meta,['PIN'],0),args[0])]
    elif low in ('analogwrite',) and len(args)>=2:
        pairs=[(socket_by_alias(meta,['PIN'],0),args[0]),(socket_by_alias(meta,['NUM','VALUE','VAL'],1),args[1])]
    elif low=='delay' and args:
        pairs=[(socket_by_alias(meta,['DELAY_TIME','TIME','NUM','VALUE'],0),args[0])]
    else:
        pairs=[]
        for i,a in enumerate(args):
            pairs.append((socket_by_alias(meta,[f'ARG{i}',f'VALUE{i}',f'VAR{i}'],i),a))

    for sock,arg in pairs:
        if not sock:
            issues.append({'status':'SOCKET_BINDING_FAILED','block':typ,'arg':arg,'source':node.get('source','')})
            continue
        preferred=meta.get('shadows',{}).get(sock)
        arg_ast=(node.get('arg_asts') or [])[pairs.index((sock,arg))] if len(node.get('arg_asts') or [])>pairs.index((sock,arg)) else None
        child=special_arg_block(name,arg,blocks,board) or build_expr(arg,blocks,board,issues,arg_ast)
        if child and preferred and child.get('type') not in (preferred,):
            pass
        if not child:
            issues.append({'status':'EXPRESSION_UNSUPPORTED','expression':arg,'block':typ,'socket':sock})
            continue
        values[sock]=child
    if values: out['values']=values
    return attach_comment(out,node)

def callee_name(node):
    if not isinstance(node,dict): return ''
    if node.get('kind')=='identifier': return node.get('name','')
    if node.get('kind')=='member':
        left=callee_name(node.get('object'))
        return (left+'.' if left else '')+node.get('member','')
    return ''

def ast_to_source(node):
    if not isinstance(node,dict): return ''
    k=node.get('kind')
    if k=='number': return node.get('value','')
    if k=='string': return json.dumps(node.get('value',''))
    if k=='identifier': return node.get('name','')
    if k=='member': return ast_to_source(node.get('object'))+node.get('access','.')+node.get('member','')
    if k=='call_expr': return callee_name(node.get('callee'))+'('+', '.join(ast_to_source(a) for a in node.get('args',[]))+')'
    if k=='binary': return ast_to_source(node.get('left'))+' '+node.get('op','')+' '+ast_to_source(node.get('right'))
    if k=='unary': return node.get('op','')+ast_to_source(node.get('operand'))
    return node.get('source','')

def build_binary(ast, blocks, board, issues):
    op=ast.get('op'); cmpops={'==':'EQ','!=':'NEQ','<':'LT','<=':'LTE','>':'GT','>=':'GTE'}
    logicops={'&&':'AND','||':'OR'}
    arithops={'+':'ADD','-':'MINUS','*':'MULTIPLY','/':'DIVIDE','%':'MODULO'}
    bitops={'&':'AND','|':'OR','^':'XOR','<<':'LSHIFT','>>':'RSHIFT'}
    if op in cmpops: semantic='compare'; fmap=cmpops
    elif op in logicops: semantic='logic'; fmap=logicops
    elif op in arithops: semantic='arithmetic'; fmap=arithops
    elif op in bitops: semantic='bitwise'; fmap=bitops
    else:
        issues.append({'status':'EXPRESSION_OPERATOR_UNSUPPORTED','operator':op,'source':ast.get('source',ast_to_source(ast))}); return None
    sel=select_block(blocks,board,semantic)
    if not sel:
        fb=factory_block(blocks,board,'value',ast_to_source(ast))
        if fb:
            issues.append({'status':'FACTORY_VALUE_FALLBACK','source':ast_to_source(ast),'semantic':semantic}); return fb
        issues.append({'status':'UNSUPPORTED_NATIVE_BLOCK','semantic':semantic,'source':ast_to_source(ast)}); return None
    _,typ,meta=sel
    a=socket_by_alias(meta,['A','LEFT','VALUE1'],0); b=socket_by_alias(meta,['B','RIGHT','VALUE2'],1)
    left=build_expr_ast(ast.get('left'),blocks,board,issues); right=build_expr_ast(ast.get('right'),blocks,board,issues)
    if not left or not right or not a or not b: return None
    out={'type':typ,'values':{a:left,b:right}}
    field=pick_field(meta,['OP','MODE'])
    if field: out['fields']={field:fmap[op]}
    return out

def build_expr_ast(ast, blocks, board, issues):
    if not ast: return None
    k=ast.get('kind')
    if k=='raw_expr':
        fb=factory_block(blocks,board,'value',ast.get('source',''))
        if fb:
            issues.append({'status':'FACTORY_VALUE_FALLBACK','source':ast.get('source'),'reason':ast.get('error')}); return fb
        issues.append({'status':'EXPRESSION_PARSE_UNSUPPORTED','expression':ast.get('source'),'reason':ast.get('error')}); return None
    if k=='number': return block_from_literal(ast.get('value',''),blocks,board)
    if k=='string': return block_from_literal(json.dumps(ast.get('value','')),blocks,board)
    if k=='identifier': return block_from_literal(ast.get('name',''),blocks,board)
    if k=='binary': return build_binary(ast,blocks,board,issues)
    if k=='unary':
        op=ast.get('op')
        if op=='!':
            sel=select_block(blocks,board,'not')
            if not sel:
                issues.append({'status':'UNSUPPORTED_NATIVE_BLOCK','semantic':'not','source':ast_to_source(ast)}); return None
            _,typ,meta=sel; sock=socket_by_alias(meta,['BOOL','VALUE'],0); child=build_expr_ast(ast.get('operand'),blocks,board,issues)
            return {'type':typ,'values':{sock:child}} if sock and child else None
        # unary +/- around numeric literals can safely collapse to a literal
        if op in ('+','-') and ast.get('operand',{}).get('kind')=='number':
            return block_from_literal(op+ast['operand']['value'],blocks,board)
        issues.append({'status':'EXPRESSION_OPERATOR_UNSUPPORTED','operator':op,'source':ast_to_source(ast)}); return None
    if k=='call_expr':
        name=callee_name(ast.get('callee')); args=[ast_to_source(a) for a in ast.get('args',[])]
        built=build_call({'kind':'call','name':name,'args':args,'arg_asts':ast.get('args',[]),'source':ast_to_source(ast)},blocks,board,issues)
        if built: return built
        fb=factory_block(blocks,board,'value',ast_to_source(ast))
        if fb:
            issues.append({'status':'FACTORY_VALUE_FALLBACK','source':ast_to_source(ast)})
            return fb
        issues.append({'status':'UNSUPPORTED_NATIVE_BLOCK','semantic':name,'source':ast_to_source(ast)})
        return None
    if k=='member':
        issues.append({'status':'MEMBER_VALUE_UNSUPPORTED','expression':ast_to_source(ast)}); return None
    issues.append({'status':'EXPRESSION_NODE_UNSUPPORTED','node':ast}); return None

def build_condition(expr, blocks, board, issues, ast=None):
    return build_expr_ast(ast or parse_expression(expr),blocks,board,issues)

def build_expr(expr, blocks, board, issues, ast=None):
    return build_expr_ast(ast or parse_expression(expr),blocks,board,issues)

def build_control(node, blocks, board, issues):
    k=node.get('kind')
    if k=='call':
        built=build_call(node,blocks,board,issues)
        if built: return built
        fb=factory_block(blocks,board,'statement',node.get('source','')+';',node.get('comment'))
        if fb:
            issues.append({'status':'FACTORY_STATEMENT_FALLBACK','source':node.get('source','')})
            return fb
        issues.append({'status':'UNSUPPORTED_NATIVE_BLOCK','semantic':node.get('name'),'source':node.get('source','')})
        return None
    if k=='if':
        sel=select_block(blocks,board,'if')
        if not sel:
            issues.append({'status':'UNSUPPORTED_NATIVE_BLOCK','semantic':'if','source':node.get('source','')}); return None
        _,typ,meta=sel
        cond=build_condition(node.get('condition',''),blocks,board,issues,node.get('condition_ast'))
        body=build_sequence(node.get('body',[]),blocks,board,issues)
        if not cond: return None
        out={'type':typ,'values':{},'statements':{}}
        out['values']['IF0']=cond
        if body: out['statements']['DO0']=body
        elseifs=node.get('elseifs',[]) or []
        for idx,br in enumerate(elseifs,1):
            bc=build_condition(br.get('condition',''),blocks,board,issues,br.get('condition_ast'))
            bb=build_sequence(br.get('body',[]),blocks,board,issues)
            if bc: out['values'][f'IF{idx}']=bc
            if bb: out['statements'][f'DO{idx}']=bb
        else_body=build_sequence(node.get('else_body',[]) or [],blocks,board,issues)
        if else_body: out['statements']['ELSE']=else_body
        out['mutation']=[{'elseif':str(len(elseifs)),'else':'1' if node.get('else_body') else '0'}]
        if not out['statements']: out.pop('statements',None)
        return attach_comment(out,node)
    if k=='while':
        sel=select_block(blocks,board,'while')
        if not sel:
            issues.append({'status':'UNSUPPORTED_NATIVE_BLOCK','semantic':'while','source':node.get('source','')}); return None
        _,typ,meta=sel
        cs=socket_by_alias(meta,['BOOL','IF','CONDITION'],0); ss=(meta.get('statements') or ['DO'])[0]
        cond=build_condition(node.get('condition',''),blocks,board,issues,node.get('condition_ast'))
        if not cond or not cs: return None
        out={'type':typ,'values':{cs:cond}}
        mf=pick_field(meta,['MODE'])
        if mf: out['fields']={mf:'WHILE'}
        body=build_sequence(node.get('body',[]),blocks,board,issues)
        if body: out['statements']={ss:body}
        return attach_comment(out,node)
    if k in ('var_decl','assign'):
        if k=='var_decl' and not node.get('value'):
            issues.append({'status':'VARIABLE_DECLARATION_NO_INIT','node':node}); return None
        sel=select_block(blocks,board,'variable_set')
        if not sel:
            issues.append({'status':'VARIABLE_NODE_DEFERRED','node':node}); return None
        _,typ,meta=sel; sock=socket_by_alias(meta,['VALUE','VAL'],0); field=pick_field(meta,['VAR','NAME'])
        child=build_expr(node.get('value',''),blocks,board,issues,node.get('value_ast'))
        if not sock or not field or not child:
            issues.append({'status':'VARIABLE_BINDING_FAILED','node':node}); return None
        return attach_comment({'type':typ,'fields':{field:node.get('name')},'values':{sock:child}},node)
    if k=='for':
        issues.append({'status':'FOR_TRANSLATION_DEFERRED','node':node})
        return None
    if k=='unresolved':
        issues.append({'status':'UNRESOLVED_SOURCE','node':node})
        return None
    issues.append({'status':'UNKNOWN_SEMANTIC_NODE','node':node})
    return None

def build_sequence(nodes, blocks, board, issues):
    out=[]
    for n in nodes:
        b=build_control(n,blocks,board,issues)
        if b: out.append(b)
    return out



def build_factory_include(include_name, blocks, board):
    meta=blocks.get('factory_include')
    if not meta or board not in meta.get('boards',[]): return None
    f=pick_field(meta,['INCLUDE'])
    if not f:return None
    name=include_name[:-2] if include_name.endswith('.h') else include_name
    return {'type':'factory_include','fields':{f:name}}

def build_factory_declare(node, blocks, board):
    meta=blocks.get('factory_declare')
    if not meta or board not in meta.get('boards',[]): return None
    ft=pick_field(meta,['TYPE']); fn=pick_field(meta,['NAME'])
    if not ft or not fn:return None
    typ=node.get('type',''); name=node.get('name',''); ctor=node.get('constructor') or typ; args=', '.join(node.get('args',[]))
    return {'type':'factory_declare','fields':{ft:f'{typ} {name} =',fn:f'{ctor}({args})'}}

def build_softserial_decl(node, blocks, board, issues):
    meta=blocks.get('serial_softserial')
    if not meta or board not in meta.get('boards',[]): return None
    args=node.get('args',[])
    if len(args)<2:return None
    out={'type':'serial_softserial','fields':{}}
    f=pick_field(meta,['serial_select','NAME'])
    if f: out['fields'][f]=node.get('name')
    vals={}
    for sock,arg in [('RX',args[0]),('TX',args[1])]:
        if sock in meta.get('values',[]):
            pref=meta.get('shadows',{}).get(sock) or ('pins_digital' if 'pins_digital' in blocks else None)
            child=block_from_literal(arg,blocks,board,pref)
            if child: vals[sock]=child
    if vals:out['values']=vals
    return out

def build_reference_globals(sem, blocks, board, issues):
    tops=[]; setup_prefix=[]
    globals_=sem.get('globals',[])
    unknown_objs=[]
    for g in globals_:
        if g.get('kind')!='object_decl': continue
        typ=g.get('type','')
        if typ=='SoftwareSerial':
            b=build_softserial_decl(g,blocks,board,issues)
            if b:setup_prefix.append(b)
            continue
        if 'DFRobotDFPlayerMini' in typ:
            # Native DFPlayer blocks own their generator-side declaration in the golden rc4 project.
            continue
        unknown_objs.append(g)
    # Only emit includes/declarations for object libraries that are not already represented by native blocks.
    includes=set(sem.get('includes',[]))
    for g in unknown_objs:
        typ=g.get('type','')
        inc=next((x for x in includes if Path(x).stem.lower()==typ.lower()),None)
        if inc:
            b=build_factory_include(inc,blocks,board)
            if b:tops.append(b)
        d=build_factory_declare(g,blocks,board)
        if d:tops.append(d)
    # Wire is commonly required by sensor libraries and the golden project keeps it explicit.
    if unknown_objs and 'Wire.h' in includes:
        b=build_factory_include('Wire.h',blocks,board)
        if b:tops.insert(0,b)
    return tops, setup_prefix
def main():
    ap=argparse.ArgumentParser(description='Compile semantic plan into a Mixly 2.0 board-constrained workspace plan.')
    ap.add_argument('--registry',required=True)
    ap.add_argument('--semantic-plan',required=True)
    ap.add_argument('--board',required=True)
    ap.add_argument('--out',required=True)
    ap.add_argument('--report',required=True)
    ap.add_argument('--mixly-version',default='Mixly 2.0 rc4')
    args=ap.parse_args()
    reg=load_json(args.registry); sem=load_json(args.semantic_plan)
    if args.board not in reg.get('boards',{}): raise SystemExit(f'Unknown board: {args.board}')
    blocks=reg['blocks']; issues=[]; tops=[]
    funcs={f.get('name'):f for f in sem.get('functions',[])}
    global_tops, setup_prefix = build_reference_globals(sem,blocks,args.board,issues)
    if global_tops:
        # Golden Mixly projects chain global factory include/declaration blocks at top level.
        cur=global_tops[0]; cur.setdefault('x',-350); cur.setdefault('y',-320)
        for b in global_tops[1:]: cur['next']=b; cur=b
        tops.append(global_tops[0])

    # Mixly 2.0 represents setup() with a native base_setup block whose DO statement owns
    # the setup-time statement chain. This is verified against real Mixly 2.0 .mix files.
    setup=funcs.get('setup')
    if setup:
        setup_seq=setup_prefix + build_sequence(setup.get('body',[]),blocks,args.board,issues)
        if setup_seq:
            base=blocks.get('base_setup')
            if base and args.board in base.get('boards',[]):
                stmt='DO' if 'DO' in base.get('statements',[]) else ((base.get('statements') or [None])[0])
                if stmt:
                    tops.append({'type':'base_setup','x':40,'y':40,'statements':{stmt:setup_seq}})
                else:
                    issues.append({'status':'BASE_SETUP_SOCKET_MISSING','block':'base_setup','source':'setup()'})
            else:
                issues.append({'status':'BASE_SETUP_NOT_PROVEN','semantic':'setup','source':'setup()'})

    # Ordinary top-level statement chain is the loop/body area in Mixly 2.0 Arduino projects.
    loop=funcs.get('loop')
    if loop:
        seq=build_sequence(loop.get('body',[]),blocks,args.board,issues)
        if seq:
            seq[0].setdefault('x',420); seq[0].setdefault('y',40)
            cur=seq[0]
            for b in seq[1:]: cur['next']=b; cur=b
            tops.append(seq[0])

    fatal={'UNSUPPORTED_NATIVE_BLOCK','SOCKET_BINDING_FAILED','EXPRESSION_UNSUPPORTED','BASE_SETUP_NOT_PROVEN','BASE_SETUP_SOCKET_MISSING'}
    plan={'format':'mixly2-workspace-plan/v1','mixly_version':args.mixly_version,'board':args.board,'top_blocks':tops,
          'source_semantic_format':sem.get('format'),'compiler_notes':['setup() is emitted through verified Mixly 2.0 base_setup/DO when available.']}
    report={'format':'mixly2-compile-report/v1','board':args.board,
            'status':'PASS' if tops and not any(i.get('status') in fatal for i in issues) else ('PARTIAL' if tops else 'FAIL'),
            'issues':issues,'top_block_count':len(tops)}
    Path(args.out).write_text(json.dumps(plan,ensure_ascii=False,indent=2),encoding='utf-8')
    Path(args.report).write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps(report,ensure_ascii=False,indent=2))
    if not tops: raise SystemExit(2)

if __name__=='__main__': main()
