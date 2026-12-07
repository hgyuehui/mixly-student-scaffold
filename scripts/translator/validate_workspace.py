#!/usr/bin/env python3
import argparse,json
from pathlib import Path
import xml.etree.ElementTree as ET

def local(t):return t.split('}',1)[-1]
def main():
    ap=argparse.ArgumentParser(); ap.add_argument('--registry',required=True); ap.add_argument('--workspace',required=True); ap.add_argument('--board',required=True); ap.add_argument('--report'); ap.add_argument('--allow-weak-js',action='store_true'); args=ap.parse_args()
    reg=json.loads(Path(args.registry).read_text(encoding='utf-8')); blocks=reg['blocks']; issues=[]; warnings=[]
    try:root=ET.parse(args.workspace).getroot()
    except Exception as e:
        issues.append(f'XML parse error: {e}');root=None
    if root is not None:
      for b in root.iter():
        if local(b.tag)!='block':continue
        typ=b.attrib.get('type'); meta=blocks.get(typ)
        if not meta:issues.append(f'Unknown block type: {typ}');continue
        if args.board not in meta.get('boards',[]):issues.append(f'{typ}: not proven for board {args.board}')
        if meta.get('confidence',0)<=1 and not args.allow_weak_js:issues.append(f'{typ}: only weak JS evidence')
        fs=set(meta.get('fields',[])); vs=set(meta.get('values',[])); ss=set(meta.get('statements',[])); dynamic=bool(meta.get('mutations'))
        for c in list(b):
          tag=local(c.tag); name=c.attrib.get('name')
          if tag=='field' and name and name not in fs:(warnings if dynamic else issues).append(f'{typ}: unknown field {name}')
          elif tag=='value' and name and name not in vs:(warnings if dynamic else issues).append(f'{typ}: unknown value {name}')
          elif tag=='statement' and name and name not in ss:(warnings if dynamic else issues).append(f'{typ}: unknown statement {name}')
    report={'status':'PASS' if not issues else 'FAIL','board':args.board,'issues':issues,'warnings':warnings}
    txt=json.dumps(report,ensure_ascii=False,indent=2); print(txt)
    if args.report:Path(args.report).write_text(txt,encoding='utf-8')
    raise SystemExit(0 if not issues else 2)
if __name__=='__main__':main()
