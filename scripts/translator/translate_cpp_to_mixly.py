#!/usr/bin/env python3
import argparse, subprocess, sys
from pathlib import Path

def run(cmd):
    print('+',' '.join(map(str,cmd)))
    subprocess.run(cmd,check=True)

def main():
    ap=argparse.ArgumentParser(description='End-to-end C++/INO -> Mixly XML pipeline')
    ap.add_argument('source'); ap.add_argument('--mixly-root',required=True); ap.add_argument('--board',required=True); ap.add_argument('--out-dir',required=True)
    args=ap.parse_args(); here=Path(__file__).resolve().parent; out=Path(args.out_dir); out.mkdir(parents=True,exist_ok=True)
    reg=out/'blocks.json'; sem=out/'semantic_plan.json'; plan=out/'workspace_plan.json'; crep=out/'compile_report.json'; xml=out/'workspace.xml'; vrep=out/'validation_report.json'
    run([sys.executable,here/'scan_mixly.py','--mixly-root',args.mixly_root,'--out',reg])
    run([sys.executable,here/'cpp_to_semantics.py',args.source,'--out',sem])
    run([sys.executable,here/'compile_workspace.py','--registry',reg,'--semantic-plan',sem,'--board',args.board,'--out',plan,'--report',crep])
    run([sys.executable,here/'export_workspace.py','--registry',reg,'--plan',plan,'--out',xml])
    run([sys.executable,here/'validate_workspace.py','--registry',reg,'--workspace',xml,'--board',args.board,'--report',vrep])
    print(f'PASS: {xml}')
if __name__=='__main__': main()
