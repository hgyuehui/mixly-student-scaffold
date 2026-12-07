#!/usr/bin/env python3
import argparse, json, subprocess, sys
from pathlib import Path

def run(cmd): subprocess.run(list(map(str,cmd)),check=True)
def main():
    ap=argparse.ArgumentParser(description='Golden round-trip test for a real Mixly 2.0 project')
    ap.add_argument('project'); ap.add_argument('--registry',required=True); ap.add_argument('--out-dir',required=True); args=ap.parse_args()
    here=Path(__file__).resolve().parent; out=Path(args.out_dir); out.mkdir(parents=True,exist_ok=True)
    inspect=out/'inspect'; run([sys.executable,here/'inspect_mixly2_project.py',args.project,'--out-dir',inspect])
    profile=json.loads((inspect/'project_profile.json').read_text()); code=inspect/'embedded_code.ino'; sem=out/'semantic_plan.json'; plan=out/'workspace_plan.json'; crep=out/'compile_report.json'; rebuilt=out/'rebuilt.mix'; vrep=out/'validation_report.json'
    run([sys.executable,here/'cpp_to_semantics.py',code,'--out',sem])
    run([sys.executable,here/'compile_workspace.py','--registry',args.registry,'--semantic-plan',sem,'--board',profile['board'],'--mixly-version',profile['version'],'--out',plan,'--report',crep])
    run([sys.executable,here/'export_mixly2.py','--registry',args.registry,'--plan',plan,'--version',profile['version'],'--code-file',code,'--config',profile.get('config_raw','{}'),'--out',rebuilt])
    run([sys.executable,here/'validate_mixly2.py','--registry',args.registry,'--project',rebuilt,'--board',profile['board'],'--require-container','--report',vrep])
    report={'format':'mixly2-roundtrip/v1','source_project':args.project,'rebuilt_project':str(rebuilt),'board':profile['board'],'version':profile['version'],'note':'Structural/semantic reconstruction; block IDs and layout coordinates are not expected to match.'}
    (out/'roundtrip_report.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8'); print(json.dumps(report,ensure_ascii=False,indent=2))
if __name__=='__main__':main()
