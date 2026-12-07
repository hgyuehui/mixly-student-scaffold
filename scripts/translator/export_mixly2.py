#!/usr/bin/env python3
import argparse, base64, json, secrets
from pathlib import Path
import xml.etree.ElementTree as ET

def gen_id(): return secrets.token_urlsafe(12)[:20]

def add_block(parent,node,blocks,board):
    typ=node['type']
    if typ not in blocks: raise ValueError(f'Unknown block type: {typ}')
    if board not in blocks[typ].get('boards',[]): raise ValueError(f'{typ} is not proven for board {board}')
    tag=node.get('_xml_tag','block')
    if tag not in ('block','shadow'): raise ValueError(f'Invalid XML tag {tag}')
    attrs={'type':typ,'id':str(node.get('id') or gen_id())}
    for k in ('x','y'):
        if k in node: attrs[k]=str(node[k])
    b=ET.SubElement(parent,tag,attrs)
    for m in node.get('mutation',[]): ET.SubElement(b,'mutation',{str(k):str(v) for k,v in m.items()})
    cm=node.get('comment')
    if cm and cm.get('text'):
        ce=ET.SubElement(b,'comment',{'pinned':'false','h':str(cm.get('h',80)),'w':str(cm.get('w',220))}); ce.text=str(cm.get('text'))
    for n,v in node.get('fields',{}).items():
        e=ET.SubElement(b,'field',{'name':n}); e.text=str(v)
    for n,ch in node.get('values',{}).items():
        e=ET.SubElement(b,'value',{'name':n}); add_block(e,ch,blocks,board)
    for n,seq in node.get('statements',{}).items():
        s=ET.SubElement(b,'statement',{'name':n}); add_seq(s,seq,blocks,board)
    if node.get('next'):
        n=ET.SubElement(b,'next'); add_block(n,node['next'],blocks,board)
    return b

def add_seq(parent,seq,blocks,board):
    if not seq:return
    cur=add_block(parent,seq[0],blocks,board)
    for node in seq[1:]:
        n=ET.SubElement(cur,'next'); cur=add_block(n,node,blocks,board)

def indent(e,l=0):
    i='\n'+'  '*l
    if len(e):
        if not e.text or not e.text.strip():e.text=i+'  '
        for c in e: indent(c,l+1)
        if not c.tail or not c.tail.strip():c.tail=i
    if l and (not e.tail or not e.tail.strip()):e.tail=i

def main():
    ap=argparse.ArgumentParser(description='Export a Mixly 2.0 rc4 .mix container')
    ap.add_argument('--registry',required=True); ap.add_argument('--plan',required=True); ap.add_argument('--out',required=True)
    ap.add_argument('--version',default='Mixly 2.0 rc4'); ap.add_argument('--code-file'); ap.add_argument('--config',default='{}')
    args=ap.parse_args()
    reg=json.loads(Path(args.registry).read_text(encoding='utf-8')); plan=json.loads(Path(args.plan).read_text(encoding='utf-8'))
    board=plan['board']; version=plan.get('mixly_version') or args.version
    root=ET.Element('xml',{'version':version,'board':board})
    for b in plan.get('top_blocks',[]): add_block(root,b,reg['blocks'],board)
    indent(root); xml_text=ET.tostring(root,encoding='unicode')
    code=''
    if args.code_file: code=Path(args.code_file).read_text(encoding='utf-8',errors='ignore')
    code64=base64.b64encode(code.encode('utf-8')).decode('ascii') if code else ''
    # Real Mixly 2.0 rc4 projects are a three-part container: workspace XML + config + base64 code snapshot.
    project=xml_text + f'<config>{args.config}</config><code>{code64}</code>'
    out=Path(args.out); out.parent.mkdir(parents=True,exist_ok=True); out.write_text(project,encoding='utf-8')
    print(f'Wrote Mixly 2.0 container -> {out}')
if __name__=='__main__': main()
