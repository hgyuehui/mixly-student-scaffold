from pathlib import Path
import subprocess,sys,tempfile,json
S=Path(__file__).resolve().parents[1]/'scripts'
T=Path(__file__).resolve().parent
def run(script,*args,expected=0):
    r=subprocess.run([sys.executable,'-X','utf8',S/script,*args],capture_output=True,encoding='utf8')
    if r.returncode!=expected:raise RuntimeError(r.stdout+r.stderr)
    return r.stdout
with tempfile.TemporaryDirectory() as tmp:
    d=Path(tmp);b=d/'base';u=d/'user';b.mkdir();u.mkdir()
    (b/'base.js').write_text("Blockly.Blocks['controls_if'] = {};\nBlockly.Arduino['controls_if'] = function(){};")
    (u/'ext.js').write_text("Blockly.Blocks['slow'] = {};\nBlockly.Arduino['slow'] = function(){return 'motor.ease(90)';};")
    m=d/'sample.mix'
    def check(body,status=0,board='Uno',lib=True):
        m.write_text('<xml board="Uno">'+body+'</xml>')
        return json.loads(run('catalog.py','--board',board,'--base',b,*(['--lib',u] if lib else []),'--mix',m,expected=status))
    good='<block type="slow" id="a"/>'
    check(good);check(good,1,lib=False);check(good,1,'ESP32');check(good*2,1)
    check('<block type="controls_if"><value name="IF2"/></block>',1)
    check('<block type="slow"><field name="TYPO"/></block>',2)
    (b/'other.js').write_text("Blockly.Blocks.slow = {};")
    check(good,2)
    def tr(name,*args):run('translator/'+name+'.py',*args)
    reg=T/'registry_avr_min.json';sem=d/'sem.json';plan=d/'plan.json';v=d/'val.json'
    tr('cpp_to_semantics',T/'blink.ino','--out',sem)
    tr('compile_workspace','--registry',reg,'--semantic-plan',sem,'--board','Arduino AVR','--mixly-version','Mixly 2.0 rc4','--out',plan,'--report',d/'report.json')
    tr('export_mixly2','--registry',reg,'--plan',plan,'--out',m)
    tr('validate_mixly2','--registry',reg,'--project',m,'--board','Arduino AVR','--report',v)
    assert json.loads(v.read_text(encoding='utf8'))['status']=='PASS' and 'base_setup' in m.read_text(encoding='utf8')
    print('7 catalog cases and 1 offline translation fixture passed')
