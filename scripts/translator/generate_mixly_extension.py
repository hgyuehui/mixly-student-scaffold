#!/usr/bin/env python3
import argparse, json, re
from pathlib import Path
from xml.etree import ElementTree as ET

SAFE=re.compile(r'[^a-zA-Z0-9_]+')
def slug(s):
    s=SAFE.sub('_',s).strip('_').lower()
    return s or 'library'

def js_str(s): return json.dumps(s,ensure_ascii=False)

def block_id(prefix,typ,method=None):
    parts=[prefix,slug(typ)] + ([slug(method)] if method else ['init'])
    return '_'.join(parts)

def block_def(block_type,label,arg_names,output=False):
    args=[]; msg=label
    for i,name in enumerate(arg_names,1):
        msg += f' {name} %'+str(i)
        args.append({'type':'input_value','name':name})
    obj={'type':block_type,'message0':msg,'args0':args,'previousStatement':None,'nextStatement':None,'colour':230,'tooltip':'Auto-generated Mixly 2.0 extension skeleton. Verify generator and field types before production use.','helpUrl':''}
    if output:
        obj.pop('previousStatement',None); obj.pop('nextStatement',None); obj['output']=None
    return obj

def main():
    ap=argparse.ArgumentParser(description='Generate conservative Mixly 2.0 extension skeleton from inferred Arduino library API')
    ap.add_argument('--api-report',required=True); ap.add_argument('--out-dir',required=True); ap.add_argument('--prefix',default='auto'); ap.add_argument('--only-unsupported',action='store_true')
    args=ap.parse_args()
    api=json.loads(Path(args.api_report).read_text(encoding='utf-8')); out=Path(args.out_dir); out.mkdir(parents=True,exist_ok=True)
    (out/'blocks').mkdir(exist_ok=True); (out/'generators').mkdir(exist_ok=True); (out/'language').mkdir(exist_ok=True); (out/'libraries').mkdir(exist_ok=True)
    defs=[]; gen=[]; manifest={'format':'mixly-extension-skeleton/v1','source_api_report':args.api_report,'status':'DRAFT_REQUIRES_VERIFICATION','types':{}}
    root=ET.Element('xml'); cat=ET.SubElement(root,'category',{'name':'Auto Generated','colour':'230'})
    for typ,ent in sorted(api.get('types',{}).items()):
        tinfo={'headers':ent.get('headers',[]),'objects':ent.get('objects',[]),'blocks':[]}
        # Constructor/init block if an object was declared.
        if ent.get('objects'):
            max_ctor=max((len(o.get('constructor_args',[])) for o in ent['objects']),default=0)
            btype=block_id(args.prefix,typ)
            names=[f'ARG{i}' for i in range(1,max_ctor+1)]
            defs.append(block_def(btype,f'{typ} 初始化',names))
            ET.SubElement(cat,'block',{'type':btype})
            gen.append((btype,typ,'__init__',names,ent.get('headers',[]),False))
            tinfo['blocks'].append({'type':btype,'kind':'constructor','args':names})
        for method,m in sorted(ent.get('methods',{}).items()):
            statuses=set(m.get('coverage_statuses',[]))
            if args.only_unsupported and 'unsupported' not in statuses: continue
            btype=block_id(args.prefix,typ,method); names=['OBJECT']+[f'ARG{i}' for i in range(1,int(m.get('arity',0))+1)]
            output=bool(m.get('returns_value')); defs.append(block_def(btype,f'{typ}.{method}',names,output=output))
            ET.SubElement(cat,'block',{'type':btype})
            gen.append((btype,typ,method,names,ent.get('headers',[]),output))
            tinfo['blocks'].append({'type':btype,'kind':'method','method':method,'args':names,'evidence':m.get('examples',[])[:5],'coverage_statuses':m.get('coverage_statuses',[]),'usage_contexts':m.get('usage_contexts',[]),'returns_value':output})
        manifest['types'][typ]=tinfo
    # blocks JSON definition JS
    blocks_js="// AUTO-GENERATED DRAFT. Verify against your exact Mixly 2.0 build.\n" + \
              "Blockly.defineBlocksWithJsonArray("+json.dumps(defs,ensure_ascii=False,indent=2)+");\n"
    (out/'blocks'/'auto_blocks.js').write_text(blocks_js,encoding='utf-8')
    # Arduino generator skeleton. Use forBlock style compatible with newer Blockly; scanner supports old style too.
    lines=["// AUTO-GENERATED DRAFT. Generator signatures require verification.","Blockly.Arduino = Blockly.Arduino || {};","Blockly.Arduino.forBlock = Blockly.Arduino.forBlock || {};",""]
    for btype,typ,method,names,headers,output in gen:
        lines.append(f"Blockly.Arduino.forBlock[{js_str(btype)}] = function(block, generator) {{")
        for h in headers:
            key=slug(h); lines.append(f"  Blockly.Arduino.definitions_[{js_str('include_'+key)}] = {js_str('#include <'+h+'>')};")
        for n in names:
            lines.append(f"  const {n.lower()} = generator.valueToCode(block, {js_str(n)}, generator.ORDER_ATOMIC) || '0';")
        if method=='__init__':
            lines.append(f"  // TODO: reconstruct the exact {typ} object declaration from source evidence.")
            lines.append("  return ''; // declaration/setup should normally be emitted through definitions_/setups_")
        else:
            arg_expr=', '.join(n.lower() for n in names if n!='OBJECT')
            lines.append(f"  const code = object + '.{method}(' + [{', '.join(js_str(n.lower()) for n in names if n!='OBJECT')}].map(n=>eval(n)).join(', ') + ');\\n';" if False else f"  const code = object + '.{method}(' + [{', '.join(n.lower() for n in names if n!='OBJECT')}].join(', ') + ');\\n';")
            lines.append("  return [code.replace(/;\\n$/, ''), generator.ORDER_FUNCTION_CALL];" if output else "  return code;")
        lines.append("};\n")
    (out/'generators'/'arduino.js').write_text('\n'.join(lines),encoding='utf-8')
    ET.ElementTree(root).write(out/'auto_extension.xml',encoding='utf-8',xml_declaration=True)
    (out/'manifest.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2),encoding='utf-8')
    (out/'README.txt').write_text('This is an AUTO-GENERATED DRAFT Mixly 2.0 extension skeleton.\nDo not treat it as production-ready until block inputs, generator code, includes, declarations, setups, and target-board compatibility are verified against the exact Mixly installation.\n',encoding='utf-8')
    print(json.dumps({'blocks':len(defs),'out_dir':str(out),'status':'DRAFT_REQUIRES_VERIFICATION'},ensure_ascii=False))

if __name__=='__main__': main()
