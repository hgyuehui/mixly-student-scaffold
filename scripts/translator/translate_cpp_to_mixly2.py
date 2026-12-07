#!/usr/bin/env python3
import argparse, subprocess, sys
from pathlib import Path

def run(cmd): print('+',' '.join(map(str,cmd))); subprocess.run(list(map(str,cmd)),check=True)

def main():
    ap=argparse.ArgumentParser(description='End-to-end C++/INO -> Mixly 2.0 .mix pipeline')
    ap.add_argument('source'); ap.add_argument('--mixly-root',required=True); ap.add_argument('--board',required=True); ap.add_argument('--out-dir',required=True)
    ap.add_argument('--mixly-version',default='Mixly 2.0 rc4'); ap.add_argument('--reference-mix',help='Real Mixly 2.0 project used as golden block/container evidence')
    args=ap.parse_args(); here=Path(__file__).resolve().parent; out=Path(args.out_dir); out.mkdir(parents=True,exist_ok=True)
    rawreg=out/'blocks.scanned.json'; reg=out/'blocks.json'; gen=out/'generators.json'; rev=out/'reverse_generator_index.json'; sem=out/'semantic_plan.json'; plan=out/'workspace_plan.json'; crep=out/'compile_report.json'; cov=out/'coverage_report.json'; api=out/'library_api_report.json'; ext=out/'auto_extension_draft'; erep=out/'extension_validation_report.json'; mix=out/(Path(args.source).stem+'.mix'); vrep=out/'validation_report.json'
    run([sys.executable,here/'scan_mixly.py','--mixly-root',args.mixly_root,'--out',rawreg])
    if args.reference_mix:
        gold=out/'reference_mix'
        run([sys.executable,here/'inspect_mixly2_project.py',args.reference_mix,'--out-dir',gold])
        run([sys.executable,here/'augment_registry_from_reference.py','--registry',rawreg,'--reference',gold/'reference_registry.json','--out',reg])
    else:
        reg.write_text(rawreg.read_text(encoding='utf-8'),encoding='utf-8')
    run([sys.executable,here/'scan_generators.py','--mixly-root',args.mixly_root,'--out',gen])
    run([sys.executable,here/'build_reverse_index.py','--generators',gen,'--out',rev])
    run([sys.executable,here/'cpp_to_semantics.py',args.source,'--out',sem])
    run([sys.executable,here/'coverage_report.py','--semantic-plan',sem,'--registry',reg,'--reverse-index',rev,'--out',cov])
    run([sys.executable,here/'analyze_library_api.py',args.source,'--coverage-report',cov,'--out',api])
    run([sys.executable,here/'generate_mixly_extension.py','--api-report',api,'--out-dir',ext,'--only-unsupported'])
    run([sys.executable,here/'validate_extension_draft.py',ext,'--report',erep])
    run([sys.executable,here/'compile_workspace.py','--registry',reg,'--semantic-plan',sem,'--board',args.board,'--mixly-version',args.mixly_version,'--out',plan,'--report',crep])
    run([sys.executable,here/'export_mixly2.py','--registry',reg,'--plan',plan,'--version',args.mixly_version,'--code-file',args.source,'--out',mix])
    run([sys.executable,here/'validate_mixly2.py','--registry',reg,'--project',mix,'--board',args.board,'--require-container','--report',vrep])
    print(f'PASS: {mix}')
if __name__=='__main__': main()
