"""Read-only structural checks; does not compile or prove hardware behavior."""
import argparse
import json
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

TEXT_CODE = {'factory_declare2', 'factory_block', 'factory_block_return',
             'factory_block_with_textarea', 'factory_block_return_with_textarea'}

def audit(path):
    source = path.read_text(encoding='utf-8-sig')
    end = source.find('</xml>')
    if end < 0:
        raise ValueError('No closing xml element')
    root = ET.fromstring(source[:end + 6])
    for node in root.iter():
        node.tag = node.tag.split('}')[-1]
    blocks = list(root.iter('block'))
    definitions = []
    calls = []
    for block in blocks:
        kind = block.get('type', '')
        if kind in ('procedures_defnoreturn', 'procedures_defreturn'):
            definitions.append(block.findtext("field[@name='NAME']", ''))
        if kind in ('procedures_callnoreturn', 'procedures_callreturn'):
            mutation = block.find('mutation')
            calls.append(mutation.get('name', '') if mutation is not None else '')
    errors = []
    opaque = sorted({b.get('type') for b in blocks if b.get('type') in TEXT_CODE})
    missing = sorted(set(calls) - set(definitions))
    duplicates = sorted({n for n in definitions if definitions.count(n) > 1})
    if opaque: errors.append({'text_code_blocks': opaque})
    if missing: errors.append({'undefined_functions': missing})
    if duplicates: errors.append({'duplicate_functions': duplicates})
    return {'file': str(path), 'blocks': len(blocks), 'functions': definitions,
            'collapsed_definitions': [b.findtext("field[@name='NAME']") for b in blocks
                if b.get('type') in ('procedures_defnoreturn','procedures_defreturn') and b.get('collapsed') == 'true'],
            'primitive_method_calls': sum(b.get('type', '').startswith('factory_callMethod') for b in blocks),
            'errors': errors}

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('paths', nargs='+', type=Path, help='.mix files or directories scanned recursively')
    args = parser.parse_args()
    files = sorted({f for p in args.paths for f in (p.rglob('*.mix') if p.is_dir() else [p])})
    if not files: parser.error('No .mix files found')
    results = []
    for f in files:
        try: results.append(audit(f))
        except (OSError, ValueError, ET.ParseError) as exc:
            results.append({'file': str(f), 'errors': [str(exc)]})
    print(json.dumps(results, ensure_ascii=False, indent=2))
    return 1 if any(r['errors'] for r in results) else 0

if __name__ == '__main__':
    sys.exit(main())
