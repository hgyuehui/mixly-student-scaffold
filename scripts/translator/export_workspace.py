#!/usr/bin/env python3
import argparse,json
from pathlib import Path
import xml.etree.ElementTree as ET

def add_block(parent,node,blocks,board):
    typ=node['type']
    if typ not in blocks: raise ValueError(f'Unknown block type: {typ}')
    if board not in blocks[typ].get('boards',[]): raise ValueError(f'{typ} is not proven for board {board}')
    a={'type':typ}
    for k in ('id','x','y'):
        if k in node:a[k]=str(node[k])
    tag=node.get('_xml_tag','block')
    if tag not in ('block','shadow'): raise ValueError(f'Invalid XML node tag: {tag}')
    b=ET.SubElement(parent,tag,a)
    for m in node.get('mutation',[]): ET.SubElement(b,'mutation',{str(k):str(v) for k,v in m.items()})
    for n,v in node.get('fields',{}).items():
        e=ET.SubElement(b,'field',{'name':n}); e.text=str(v)
    for n,ch in node.get('values',{}).items():
        e=ET.SubElement(b,'value',{'name':n}); add_block(e,ch,blocks,board)
    for n,seq in node.get('statements',{}).items():
        s=ET.SubElement(b,'statement',{'name':n}); add_seq(s,seq,blocks,board)
    if node.get('next'):
        e=ET.SubElement(b,'next'); add_block(e,node['next'],blocks,board)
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
    ap=argparse.ArgumentParser(); ap.add_argument('--registry',required=True); ap.add_argument('--plan',required=True); ap.add_argument('--out',required=True); args=ap.parse_args()
    reg=json.loads(Path(args.registry).read_text(encoding='utf-8')); plan=json.loads(Path(args.plan).read_text(encoding='utf-8')); board=plan['board']
    root=ET.Element('xml',{'xmlns':'https://developers.google.com/blockly/xml'})
    for b in plan.get('top_blocks',[]):add_block(root,b,reg['blocks'],board)
    indent(root); Path(args.out).write_text(ET.tostring(root,encoding='unicode'),encoding='utf-8'); print(f'Wrote {args.out}')
if __name__=='__main__':main()
