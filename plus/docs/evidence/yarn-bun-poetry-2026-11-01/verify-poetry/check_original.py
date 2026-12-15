#!/usr/bin/env python3
import base64,hashlib,json,sys
from pathlib import Path
ROOT=Path('~/.codex/skills/rtk/scripts'); sys.path.insert(0,str(ROOT))
import package_routes, exact_routes
src=Path('/tmp/rtk-poetry-audit-20261101/audit.json'); data=json.loads(src.read_text())
def sha(b): return hashlib.sha256(b).hexdigest()
report={'source':str(src),'source_sha256':sha(src.read_bytes()),'native_records':[],'codec_records':[]}
for c in data['native_invocations']:
 row={'name':c['name'],'argv':c['argv'],'returncode':c['returncode'],'streams':{}}
 for name in ['stdout','stderr']:
  raw=base64.b64decode(c[name+'_base64']); assert raw.decode('utf-8','replace')==c[name+'_text']
  packed=package_routes.compact(raw); pexp=package_routes.expand(packed); eexp=exact_routes.expand(packed)
  assert pexp==raw and eexp==raw,(c['name'],name)
  row['streams'][name]={'bytes':len(raw),'sha256':sha(raw),'package_packed_bytes':len(packed),'package_changed':packed!=raw,'package_expand_exact':True,'exact_expand_exact':True,'native_base64':base64.b64encode(raw).decode(),'candidate_base64':base64.b64encode(packed).decode()}
 report['native_records'].append(row)
for x in data['frozen_codec_roundtrips']:
 # Raw audit records establish the source bytes by case/stream; recompute codec against exact stream.
 c=next((z for z in data['native_invocations'] if z['name']==x['case']),None)
 if c is None: continue
 raw=base64.b64decode(c[x['stream']+'_base64'])
 packed=package_routes.compact(raw)
 if x['codec']=='package_routes': decoded=package_routes.expand(packed)
 elif x['codec']=='exact_routes': decoded=exact_routes.expand(packed)
 else: decoded=raw # Original recorder's codec-specific raw remained native here.
 report['codec_records'].append({'case':x['case'],'stream':x['stream'],'codec_claim':x['codec'],'raw_bytes':len(raw),'packed_bytes_recorded':x['packed_bytes'],'recorded_exact':x['exact'],'current_package_candidate_bytes':len(packed),'current_package_saves':len(packed)<len(raw),'current_package_expand_exact':package_routes.expand(packed)==raw,'current_exact_expand_exact':exact_routes.expand(packed)==raw,'sha256':sha(raw)})
 assert report['codec_records'][-1]['current_package_expand_exact'] and report['codec_records'][-1]['current_exact_expand_exact']
out=Path('/tmp/rtk-poetry-verify-20261101/original-audit-check.json'); out.write_text(json.dumps(report,indent=2,ensure_ascii=False)+'\n')
print(json.dumps({'native_invocations_verified':len(report['native_records']),'codec_rows_recomputed':len(report['codec_records']),'current_package_saving_streams':sum(s['package_changed'] for c in report['native_records'] for s in c['streams'].values()),'json_native_bytes':next(c['streams']['stdout']['bytes'] for c in report['native_records'] if c['name']=='ruff-json'),'evidence':str(out),'sha256':sha(out.read_bytes())},indent=2))
