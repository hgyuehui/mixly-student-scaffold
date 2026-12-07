#!/usr/bin/env python3
import argparse, json, re, hashlib
from pathlib import Path
from collections import defaultdict
import xml.etree.ElementTree as ET

def strip_json_comments(text):
    text = re.sub(r'/\*.*?\*/', '', text, flags=re.S)
    text = re.sub(r'(^|\s)//.*?$', r'\1', text, flags=re.M)
    return text

def local(tag): return tag.split('}', 1)[-1]

def sha256(path):
    h=hashlib.sha256()
    with open(path,'rb') as f:
        for chunk in iter(lambda:f.read(1<<20), b''): h.update(chunk)
    return h.hexdigest()

def parse_xml_forgiving(path):
    txt=path.read_text(encoding='utf-8', errors='ignore')
    try: return ET.fromstring(txt)
    except ET.ParseError:
        return ET.fromstring('<mixly_scan_root>'+txt+'</mixly_scan_root>')

def ensure(rec, typ):
    if typ not in rec:
        rec[typ]={
            'type':typ,'boards':set(),'categories':set(),'fields':set(),'field_defaults':{},'values':set(),'statements':set(),
            'mutations':set(),'shadows':{},'attributes':set(),'sources':[], 'evidence':set(), 'semantic_hints':set()
        }
    return rec[typ]

def add_block_signature(rec, b, board, category, source, evidence):
    typ=b.attrib.get('type')
    if not typ: return
    r=ensure(rec, typ); r['boards'].add(board); r['evidence'].add(evidence)
    if category: r['categories'].add(category)
    r['sources'].append({'path':str(source),'kind':evidence})
    r['attributes'].add(json.dumps(dict(b.attrib), sort_keys=True, ensure_ascii=False))
    for c in list(b):
        tag=local(c.tag); name=c.attrib.get('name')
        if tag=='field' and name:
            r['fields'].add(name)
            if c.text is not None: r['field_defaults'].setdefault(name, c.text)
        elif tag=='value' and name:
            r['values'].add(name)
            for d in list(c):
                if local(d.tag) in ('shadow','block') and d.attrib.get('type'):
                    r['shadows'][name]=d.attrib['type']
                    dr=ensure(rec,d.attrib['type']); dr['boards'].add(board); dr['evidence'].add('nested_toolbox_default')
                    dr['sources'].append({'path':str(source),'kind':'nested_toolbox_default'})
        elif tag=='statement' and name: r['statements'].add(name)
        elif tag=='mutation': r['mutations'].add(json.dumps(dict(c.attrib), sort_keys=True, ensure_ascii=False))

def scan_toolbox(path, board, rec):
    root=parse_xml_forgiving(path)
    def walk(node, category=None, inside=False):
        tag=local(node.tag); cat=category
        if tag=='category': cat=node.attrib.get('name') or node.attrib.get('id') or category
        if tag=='block' and node.attrib.get('type'):
            add_block_signature(rec,node,board,cat,path,'toolbox_top_level' if not inside else 'nested_toolbox_default')
            inside=True
        for c in list(node): walk(c,cat,inside)
    walk(root)

def scan_js(root, rec, boards):
    pats=[
      re.compile(r"Blocks\s*\[\s*['\"]([^'\"]+)['\"]\s*\]"),
      re.compile(r"Blockly\.Blocks\.([A-Za-z0-9_]+)"),
      re.compile(r"(?:forBlock|blockToCode)\s*\[\s*['\"]([^'\"]+)['\"]\s*\]"),
      re.compile(r"['\"]type['\"]\s*:\s*['\"]([A-Za-z0-9_:\-.]+)['\"]")
    ]
    exts={'.js','.mjs','.cjs','.ts'}
    for p in root.rglob('*'):
        if not p.is_file() or p.suffix.lower() not in exts: continue
        if p.stat().st_size > 12_000_000: continue
        try: txt=p.read_text(encoding='utf-8', errors='ignore')
        except Exception: continue
        hits=set()
        for pat in pats: hits.update(pat.findall(txt))
        for typ in hits:
            if len(typ)>120: continue
            r=ensure(rec,typ); r['evidence'].add('js_definition_or_generator_string')
            r['sources'].append({'path':str(p),'kind':'js_definition_or_generator_string'})


def scan_unscoped_extensions(root, rec, board_index_paths):
    """Inventory XML blocks outside board index toolboxes without claiming board compatibility."""
    seen=set(Path(x).resolve() for x in board_index_paths)
    for p in root.rglob('*.xml'):
        rp=p.resolve()
        if rp in seen or p.stat().st_size > 5_000_000:
            continue
        try: xr=parse_xml_forgiving(p)
        except Exception: continue
        def walk(node, category=None):
            tag=local(node.tag); cat=category
            if tag=='category': cat=node.attrib.get('name') or node.attrib.get('id') or category
            if tag=='block' and node.attrib.get('type'):
                typ=node.attrib['type']; r=ensure(rec,typ); r['evidence'].add('extension_toolbox_unscoped')
                if cat: r['categories'].add(cat)
                r['sources'].append({'path':str(p),'kind':'extension_toolbox_unscoped'})
            for c in list(node): walk(c,cat)
        walk(xr)

def add_semantic_hints(rec):
    hint_map={
      'digital_write':['digitalwrite','digital_write','gpio_write'],
      'digital_read':['digitalread','digital_read','gpio_read'],
      'analog_read':['analogread','analog_read'],
      'analog_write':['analogwrite','analog_write','pwm'],
      'delay':['delay'], 'millis':['millis'], 'if':['controls_if'], 'while':['whileuntil','while'],
      'for':['controls_for','foreach'], 'compare':['logic_compare'], 'boolean':['logic_boolean'],
      'number':['math_number'], 'variable_get':['variables_get'], 'variable_set':['variables_set'],
      'serial':['serial','print']
    }
    for typ,r in rec.items():
        low=typ.lower()
        for semantic,keys in hint_map.items():
            if any(k in low for k in keys): r['semantic_hints'].add(semantic)

def normalize(rec):
    out={}
    rank={'toolbox_top_level':4,'nested_toolbox_default':3,'extension_toolbox_unscoped':2,'js_definition_or_generator_string':1}
    for typ,r in sorted(rec.items()):
        evidence=sorted(r['evidence'])
        confidence=max((rank.get(e,0) for e in evidence), default=0)
        out[typ]={
          'type':typ,'boards':sorted(r['boards']),'categories':sorted(x for x in r['categories'] if x),
          'fields':sorted(r['fields']),'field_defaults':dict(sorted(r['field_defaults'].items())),'values':sorted(r['values']),'statements':sorted(r['statements']),
          'mutations':[json.loads(x) for x in sorted(r['mutations'])], 'shadows':r['shadows'],
          'attributes':[json.loads(x) for x in sorted(r['attributes'])],
          'semantic_hints':sorted(r['semantic_hints']), 'evidence':evidence, 'confidence':confidence,
          'sources':r['sources'][:30]
        }
    return out

def main():
    ap=argparse.ArgumentParser(); ap.add_argument('--mixly-root',required=True); ap.add_argument('--out',required=True)
    args=ap.parse_args(); root=Path(args.mixly_root).expanduser().resolve()
    bf=root/'boards.json'
    if not bf.exists(): raise SystemExit(f'boards.json not found: {bf}')
    boards=json.loads(strip_json_comments(bf.read_text(encoding='utf-8',errors='ignore')))
    rec={}; meta={}; missing=[]; board_index_paths=[]
    for b in boards:
        name=b.get('boardType'); idx=b.get('boardIndex')
        if not name: continue
        meta[name]={k:b.get(k) for k in ('language','boardIndex','boardModule','boardDescription') if k in b}
        if idx:
            p=(root/idx).resolve(); meta[name]['index_exists']=p.exists()
            if p.exists():
                board_index_paths.append(str(p)); scan_toolbox(p,name,rec)
            else: missing.append(str(p))
    scan_unscoped_extensions(root,rec,board_index_paths); scan_js(root,rec,list(meta)); add_semantic_hints(rec)
    blocks=normalize(rec)
    payload={
      'format':'mixly-native-block-registry/v2','mixly_root':str(root),'boards':meta,
      'block_count':len(blocks),'blocks':blocks,'missing_scan_roots':missing,
      'source_hashes':{'boards.json':sha256(bf)},
      'coverage_note':'Board index toolbox evidence is board-specific. Extension XML outside board indexes is inventoried but unscoped and is not automatically treated as board-compatible. JS-only evidence is weak.'
    }
    op=Path(args.out); op.parent.mkdir(parents=True,exist_ok=True); op.write_text(json.dumps(payload,ensure_ascii=False,indent=2),encoding='utf-8')
    print(f'Wrote {len(blocks)} block records -> {op}')

if __name__=='__main__': main()
