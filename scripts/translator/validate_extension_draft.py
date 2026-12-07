#!/usr/bin/env python3
import argparse, json, subprocess
from pathlib import Path
from xml.etree import ElementTree as ET

def main():
    ap=argparse.ArgumentParser(); ap.add_argument('extension_dir'); ap.add_argument('--report',required=True); args=ap.parse_args()
    root=Path(args.extension_dir); issues=[]; warnings=[]
    required=['manifest.json','auto_extension.xml','blocks/auto_blocks.js','generators/arduino.js']
    for rel in required:
        if not (root/rel).exists(): issues.append({'code':'MISSING_FILE','file':rel})
    manifest={}
    if (root/'manifest.json').exists():
        try: manifest=json.loads((root/'manifest.json').read_text(encoding='utf-8'))
        except Exception as e: issues.append({'code':'MANIFEST_INVALID','detail':str(e)})
    if (root/'auto_extension.xml').exists():
        try:
            tree=ET.parse(root/'auto_extension.xml'); types=[b.attrib.get('type') for b in tree.findall('.//block')]
            if len(types)!=len(set(types)): issues.append({'code':'DUPLICATE_BLOCK_TYPE'})
        except Exception as e: issues.append({'code':'XML_INVALID','detail':str(e)})
    for rel in ['blocks/auto_blocks.js','generators/arduino.js']:
        p=root/rel
        if p.exists():
            r=subprocess.run(['node','--check',str(p)],capture_output=True,text=True)
            if r.returncode: issues.append({'code':'JS_SYNTAX_ERROR','file':rel,'detail':(r.stderr or r.stdout)[-2000:]})
    if manifest.get('status')=='DRAFT_REQUIRES_VERIFICATION':
        warnings.append({'code':'NOT_PRODUCTION_READY','detail':'Block input types, return-vs-statement shape, definitions_/setups_ behavior, board compatibility and exact Mixly loader format still require verification.'})
    status='PASS_DRAFT' if not issues else 'FAIL'
    payload={'format':'mixly-extension-validation/v1','status':status,'issues':issues,'warnings':warnings,'extension_dir':str(root)}
    Path(args.report).write_text(json.dumps(payload,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps({'status':status,'issues':len(issues),'warnings':len(warnings)},ensure_ascii=False))
    raise SystemExit(0 if not issues else 1)
if __name__=='__main__':main()
