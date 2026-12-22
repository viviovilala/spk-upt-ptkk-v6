"""Copy ONLY application files to a separate Vercel deployment directory."""
import shutil, base64, zlib
from pathlib import Path
root=Path(__file__).resolve().parents[1]; dest=root/'vercel-app';dest.mkdir(exist_ok=True)
files={'app.py':'core_http.py','engine.py':'engine.py','analytics.py':'analytics.py','store.py':'store.py','review.py':'review.py','cloud/app.py':'app.py','cloud/runtime.py':'runtime.py','cloud/vercel.json':'vercel.json','cloud/requirements.txt':'requirements.txt','static/index.html':'static/index.html','static/app.js':'static/app.js','static/style.css':'static/style.css'}
for src,tgt in files.items():
    target=dest/tgt;target.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(root/src,target)
# Embed only reviewed interface assets in a Python module. This survives builds
# that omit the static directory, while routes remain protected by Basic Auth.
assets={name:base64.b64encode(zlib.compress((root/'static'/name).read_bytes(),9)).decode('ascii') for name in ('index.html','app.js','style.css')}
(dest/'web_assets.py').write_text('# Generated UI assets; no participant data.\nASSETS = '+repr(assets)+'\n',encoding='utf-8')
# Ignore everything except the reviewed allowlist (also protects subsequent CLI uploads).
(dest/'.vercelignore').write_text('*\n!app.py\n!core_http.py\n!engine.py\n!analytics.py\n!store.py\n!review.py\n!runtime.py\n!web_assets.py\n!requirements.txt\n!vercel.json\n!static/\n!static/index.html\n!static/app.js\n!static/style.css\n',encoding='utf-8')
(dest/'.gitignore').write_text('.vercel/\n.env*\n__pycache__/\n*.sqlite*\n*.csv\n*.xlsx\n',encoding='utf-8')
print('Folder deploy:',dest)
print('PASS: hanya kode aplikasi; CSV, workbook, database, audit dan kredensial tidak disalin.')
