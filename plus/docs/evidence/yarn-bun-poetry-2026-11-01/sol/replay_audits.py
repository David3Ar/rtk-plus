import base64
import hashlib
import json
from pathlib import Path
import sys

sys.path.insert(0, '~/.codex/skills/rtk/scripts')
from manager_evidence import Evidence
import package_routes

root = Path('/tmp/rtk-sol-managers-20261101')
proof = Evidence(root / 'audit-replay')
sources = [('/tmp/rtk-yarn-audit-20261101/audit-final.json', 'all_full_native_and_candidate_cases'),
           ('/tmp/rtk-bun-audit-20261101/audit.json', 'native_commands'),
           ('/tmp/rtk-poetry-audit-20261101/audit.json', 'native_invocations')]
proof.data['method'] = 'Only frozen Luna captures are replayed; no real package command is run again. Exact recorded outer argv checked before explicit executable replacement.'
proof.data['sources'] = {path: hashlib.sha256(Path(path).read_bytes()).hexdigest() for path, _ in sources}
for path, key in sources:
    for original in json.loads(Path(path).read_text())[key]:
        args = original.get('argv', original.get('command'))
        if Path(args[0]).name not in {'yarn', 'bun', 'poetry'}:
            continue
        row = dict(case=Path(path).parent.name + '-' + original.get('id', original.get('name')),
                   command=args, cwd=str(root), source=path, source_cwd=original['cwd'],
                   exit=original.get('status', original.get('returncode')),
                   native_route=not package_routes.eligible(args), streams={})
        for stream in ['stdout', 'stderr']:
            encoded = (original['streams'][stream]['base64'] if 'streams' in original else
                       original.get(stream + '_b64', original.get(stream + '_base64')))
            raw = base64.b64decode(encoded)
            row['streams'][stream] = dict(native=raw.decode('utf-8','replace'), native_b64=encoded,
                                          native_sha256=hashlib.sha256(raw).hexdigest())
        proof.data['cases'].append(row)
        proof.save()
        proof.replay(row)
proof.data['adapter_sha256'] = {name: hashlib.sha256((Path('~/.codex/skills/rtk/scripts')/name).read_bytes()).hexdigest()
    for name in ['package_routes.py','package_args.py','prefix_output.py','exact_routes.py','hook.py']}
proof.save()
