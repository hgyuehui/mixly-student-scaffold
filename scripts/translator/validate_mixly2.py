#!/usr/bin/env python3
import argparse,base64,json,re
from pathlib import Path
import xml.etree.ElementTree as ET

def local(t):return t.split('}',1)[-1]
def split_mix(text):
    m=re.search(r'(<xml\b.*?</xml>)\s*<config>(.*?)</config>\s*<code>(.*?)</code>\s*$',text,re.S)
    if m:return m.group(1),m.group(2),m.group(3).strip(),True
    m2=re.search(r'(<xml\b.*?</xml>)',text,re.S)
    return (m2.group(1) if m2 else '',None,None,False)

def main():
    ap=argparse.ArgumentParser(); ap.add_argument('--registry',required=True); ap.add_argument('--project',required=True); ap.add_argument('--board',required=True); ap.add_argument('--report'); ap.add_argument('--allow-weak-js',action='store_true'); ap.add_argument('--require-container',action='store_true'); args=ap.parse_args()
    reg=json.loads(Path(args.registry).read_text(encoding='utf-8')); blocks=reg['blocks']; issues=[]; warnings=[]
    text=Path(args.project).read_text(encoding='utf-8',errors='ignore'); xml_text,config,code64,is_container=split_mix(text)
    if args.require_container and not is_container: issues.append('Missing Mixly 2.0 <config>/<code> container sections')
    root=None
    try: root=ET.fromstring(xml_text)
    except Exception as e: issues.append(f'XML parse error: {e}')
    code_bytes=0
    if is_container:
        try:
            decoded=base64.b64decode(code64 or '',validate=True); code_bytes=len(decoded); decoded.decode('utf-8')
        except Exception as e: issues.append(f'Invalid base64/UTF-8 <code> payload: {e}')
        try: json.loads(config or '{}')
        except Exception: warnings.append('<config> is not valid JSON')
    if root is not None:
        if local(root.tag)!='xml': issues.append(f'Root tag must be xml, got {local(root.tag)}')
        version=root.attrib.get('version','')
        if not version.startswith('Mixly 2.0'): issues.append(f'Unexpected Mixly version attribute: {version!r}')
        if root.attrib.get('board')!=args.board: issues.append(f'Board attribute mismatch: {root.attrib.get("board")!r} != {args.board!r}')
        for b in root.iter():
            if local(b.tag) not in ('block','shadow'): continue
            typ=b.attrib.get('type'); meta=blocks.get(typ)
            if not meta: issues.append(f'Unknown block type: {typ}'); continue
            if args.board not in meta.get('boards',[]): issues.append(f'{typ}: not proven for board {args.board}')
            if meta.get('confidence',0)<=1 and not args.allow_weak_js: issues.append(f'{typ}: only weak JS evidence')
            fs=set(meta.get('fields',[])); vs=set(meta.get('values',[])); ss=set(meta.get('statements',[])); dynamic=bool(meta.get('mutations'))
            for c in list(b):
                tag,name=local(c.tag),c.attrib.get('name')
                if tag=='field' and name and name not in fs:(warnings if dynamic else issues).append(f'{typ}: unknown field {name}')
                elif tag=='value' and name and name not in vs:(warnings if dynamic else issues).append(f'{typ}: unknown value {name}')
                elif tag=='statement' and name and name not in ss:(warnings if dynamic else issues).append(f'{typ}: unknown statement {name}')
    report={'format':'mixly2-validation/v2','status':'PASS' if not issues else 'FAIL','board':args.board,'container':is_container,'embedded_code_bytes':code_bytes,'issues':issues,'warnings':warnings}
    txt=json.dumps(report,ensure_ascii=False,indent=2); print(txt)
    if args.report: Path(args.report).write_text(txt,encoding='utf-8')
    raise SystemExit(0 if not issues else 2)
if __name__=='__main__':main()
