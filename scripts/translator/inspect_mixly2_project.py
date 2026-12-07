#!/usr/bin/env python3
import argparse, base64, json, re
from pathlib import Path
import xml.etree.ElementTree as ET

def local(tag): return tag.split('}',1)[-1]

def split_mix(text):
    m=re.search(r'(<xml\b.*?</xml>)\s*<config>(.*?)</config>\s*<code>(.*?)</code>\s*$', text, re.S)
    if not m:
        # tolerate XML-only projects
        m2=re.search(r'(<xml\b.*?</xml>)', text, re.S)
        if not m2: raise ValueError('No Mixly <xml> workspace found')
        return m2.group(1), '{}', ''
    return m.group(1), m.group(2), m.group(3).strip()

def add_sig(rec,b,board):
    typ=b.attrib.get('type')
    if not typ:return
    r=rec.setdefault(typ,{'type':typ,'boards':[board],'fields':set(),'field_defaults':{},'values':set(),'statements':set(),'shadows':{},'mutations':[],'evidence':['reference_mix_project'],'confidence':5,'semantic_hints':[],'sources':[]})
    for c in list(b):
        tag=local(c.tag); name=c.attrib.get('name')
        if tag=='field' and name:
            r['fields'].add(name)
            if c.text is not None:r['field_defaults'].setdefault(name,c.text)
        elif tag=='value' and name:
            r['values'].add(name)
            for d in list(c):
                if local(d.tag) in ('block','shadow') and d.attrib.get('type'):
                    r['shadows'][name]=d.attrib['type']
        elif tag=='statement' and name:r['statements'].add(name)
        elif tag=='mutation':r['mutations'].append(dict(c.attrib))

def infer_hints(typ):
    low=typ.lower(); hints=[]
    pairs={
      'factory_include':'include','factory_declare':'declaration','factory_block_return':'raw_value','factory_block_with_textarea':'raw_statement',
      'arduino_dfplayer_mini_volume':'dfplayer_volume','arduino_dfplayer_mini_outputdevice':'dfplayer_outputdevice',
      'arduino_dfplayer_playfolder':'dfplayer_playfolder','arduino_dfplayer_mini_begin':'dfplayer_begin',
      'serial_begin':'serial','serial_print':'serial','controls_if':'if','controls_whileuntil':'while','controls_delay':'delay','math_number':'number','text':'text'
    }
    for k,v in pairs.items():
        if k in low:hints.append(v)
    return hints

def main():
    ap=argparse.ArgumentParser(description='Inspect a real Mixly 2.0 .mix project and extract a golden reference registry.')
    ap.add_argument('project'); ap.add_argument('--out-dir',required=True)
    args=ap.parse_args(); p=Path(args.project); out=Path(args.out_dir); out.mkdir(parents=True,exist_ok=True)
    text=p.read_text(encoding='utf-8',errors='ignore'); xml_text,config_text,code_b64=split_mix(text)
    root=ET.fromstring(xml_text); board=root.attrib.get('board',''); version=root.attrib.get('version','')
    code=''
    code_error=None
    if code_b64:
        try: code=base64.b64decode(code_b64).decode('utf-8')
        except Exception as e: code_error=str(e)
    rec={}
    for b in root.iter():
        if local(b.tag) in ('block','shadow'): add_sig(rec,b,board)
    norm={}
    for typ,r in sorted(rec.items()):
        r['fields']=sorted(r['fields']); r['values']=sorted(r['values']); r['statements']=sorted(r['statements']); r['semantic_hints']=infer_hints(typ)
        norm[typ]=r
    profile={
      'format':'mixly2-project-profile/v1','source':str(p),'version':version,'board':board,
      'container':{'has_xml':True,'has_config':config_text is not None,'has_code':bool(code_b64),'code_encoding':'base64' if code_b64 else None},
      'block_count':len(norm),'block_types':sorted(norm),'config_raw':config_text,'code_decode_error':code_error
    }
    registry={'format':'mixly-reference-registry/v1','boards':{board:{'reference_project':str(p),'version':version}},'blocks':norm,'block_count':len(norm)}
    (out/'project_profile.json').write_text(json.dumps(profile,ensure_ascii=False,indent=2),encoding='utf-8')
    (out/'reference_registry.json').write_text(json.dumps(registry,ensure_ascii=False,indent=2),encoding='utf-8')
    (out/'workspace.xml').write_text(xml_text,encoding='utf-8')
    (out/'embedded_code.ino').write_text(code,encoding='utf-8')
    (out/'config.json.txt').write_text(config_text,encoding='utf-8')
    print(json.dumps({'version':version,'board':board,'block_count':len(norm),'embedded_code_bytes':len(code.encode())},ensure_ascii=False,indent=2))
if __name__=='__main__':main()
