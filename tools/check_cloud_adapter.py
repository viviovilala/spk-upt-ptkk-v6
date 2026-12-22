"""Offline adapter smoke test: no PostgreSQL connection, no actual credentials."""
import json,os,subprocess,sys,tempfile
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
import store
from tools.upgrade_cloud import migrate_state,OLD,NEW,BOOK,records
with tempfile.TemporaryDirectory(prefix='spk-cloud-test-') as td:
    store.DB=Path(td)/'base.sqlite3';store.init();old=records(OLD.read_bytes())
    with store.connect() as con:
        for p in store.participants(con):
            for field in store.NUMERIC:p[field]=float(old[p['nomor_registrasi']][field])
            con.execute('UPDATE participants SET payload=? WHERE reg=?',(json.dumps(p),p['nomor_registrasi']))
    original=store.DB.read_bytes();state,*_=migrate_state(OLD.read_bytes(),original);p=Path(td);(p/'old.sqlite3').write_bytes(original);(p/'new.sqlite3').write_bytes(state)
    program=r'''
import json,sys
from pathlib import Path
from runtime import dispatch
p=Path(sys.argv[1]);data=Path(sys.argv[2]);old=(data/'master_v511_original.csv').read_bytes();new=(data/'master.csv').read_bytes();book=(data/'Perhitungan_AHP_SAW_150.xlsx').read_bytes();a=(p/'old.sqlite3').read_bytes();b=(p/'new.sqlite3').read_bytes();token='test-token'
def req(method,path,source,state,body=None):
    raw=json.dumps(body).encode() if body else b''
    response,after=dispatch(method,path,{'X-SPK-Token':token,'Content-Length':str(len(raw))},raw,source,book,state,token)
    assert response[1]==200,(path,response[1]);return json.loads(response[0]),after
r,_=req('GET','/api/workbook-status',old,a);assert not r['source_current']
r,_=req('GET','/api/state',new,b);assert len(r['participants'])==150 and r['release']=='6.0'
r,_=req('GET','/api/workbook-status',new,b);assert r['baseline_match']
r,_=req('GET','/api/detail?code=PLC&reg=028-PLC-10-2026',new,b);assert r['row']['rank']==1
r,after=req('POST','/api/whatif-value',new,b,{'code':'PLC','reg':'001-PLC-10-2026','field':'post_test','value':100});assert len(r['rows'])==30 and after==b
print('PASS cloud adapter: isolated imports, source refresh, workbook fingerprint, 150 records, detail, read-only what-if')
'''
    subprocess.run([sys.executable,'-c',program,str(p),str(ROOT/'data')],cwd=ROOT/'vercel-app',check=True)
