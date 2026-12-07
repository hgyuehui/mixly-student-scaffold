#!/usr/bin/env python3
import argparse,json,re,collections
from pathlib import Path
import xml.etree.ElementTree as ET

def local(t): return t.split('}',1)[-1]
def xml_part(text):
    i=text.find('</xml>')
    if i<0: raise ValueError('missing </xml>')
    return text[:i+6]
def stats(path):
    root=ET.fromstring(xml_part(Path(path).read_text(encoding='utf-8',errors='ignore')))
    c=collections.Counter()
    for e in root.iter():
        if local(e.tag) in ('block','shadow') and e.attrib.get('type'): c[e.attrib['type']]+=1
    return {'version':root.attrib.get('version'),'board':root.attrib.get('board'),'blocks':dict(c),'block_total':sum(c.values())}
def main():
    ap=argparse.ArgumentParser(); ap.add_argument('source'); ap.add_argument('rebuilt'); ap.add_argument('--out',required=True); args=ap.parse_args()
    a=stats(args.source); b=stats(args.rebuilt); keys=sorted(set(a['blocks'])|set(b['blocks']))
    diff=[]
    for k in keys:
        x=a['blocks'].get(k,0); y=b['blocks'].get(k,0)
        if x!=y: diff.append({'type':k,'source':x,'rebuilt':y,'delta':y-x})
    rep={'format':'mixly2-roundtrip-diff/v1','source':a,'rebuilt':b,'same_board':a['board']==b['board'],'same_version':a['version']==b['version'],'block_count_differences':diff,
         'note':'Different block counts can be intentional when source code is reconstructed using factory fallback or different but semantically equivalent native blocks.'}
    Path(args.out).write_text(json.dumps(rep,ensure_ascii=False,indent=2),encoding='utf-8'); print(json.dumps({'same_board':rep['same_board'],'same_version':rep['same_version'],'diff_types':len(diff)},ensure_ascii=False))
if __name__=='__main__':main()
