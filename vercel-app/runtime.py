"""Private, persistent Vercel adapter. PostgreSQL stores a serialized SQLite
state in one row. A row lock prevents lost writes between function instances.
Appropriate for a small FP demo, not a scalable multi-tenant database.
"""
import base64, hashlib, hmac, io, json, os, tempfile, threading
from urllib.parse import urlsplit
from pathlib import Path

LOCK = threading.RLock()
BASELINE_HASH = None
ROOT = Path(__file__).resolve().parent
SECURITY = {
    'Cache-Control':'private, no-store', 'X-Content-Type-Options':'nosniff',
    'X-Frame-Options':'DENY', 'Referrer-Policy':'no-referrer',
    'Content-Security-Policy':"default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'",
    'X-Robots-Tag':'noindex, nofollow, noarchive', 'Vary':'Authorization',
}
SCHEMA = '''CREATE TABLE IF NOT EXISTS spk_v5_private_state (
 id INTEGER PRIMARY KEY CHECK (id=1), source_csv BYTEA NOT NULL,
 workbook BYTEA NOT NULL, sqlite_state BYTEA NOT NULL,
 revision BIGINT NOT NULL DEFAULT 0, updated_at TIMESTAMPTZ NOT NULL DEFAULT now())'''

# Only names and error codes are returned, never secret values or lengths.
def configuration(env):
    user=env.get('SPK_ACCESS_USER','')
    password=env.get('SPK_ACCESS_PASSWORD','')
    url=env.get('DATABASE_URL','').strip()
    errors=[]
    if not user.strip(): errors.append('CFG_USER_MISSING')
    elif ':' in user or user != user.strip() or any(ord(c)<32 or ord(c)==127 for c in user):
        errors.append('CFG_USER_INVALID')
    if not password.strip(): errors.append('CFG_PASSWORD_MISSING')
    elif len(password)<16: errors.append('CFG_PASSWORD_SHORT')
    elif any(ord(c)<32 or ord(c)==127 for c in password): errors.append('CFG_PASSWORD_INVALID')
    if not url: errors.append('CFG_DATABASE_MISSING')
    else:
        try:
            u=urlsplit(url)
            if u.scheme not in ('postgresql','postgres') or not u.hostname or not u.path.strip('/'):
                errors.append('CFG_DATABASE_FORMAT')
        except ValueError: errors.append('CFG_DATABASE_FORMAT')
    return user,password,url,errors

def database_error_code(exc):
    state=getattr(exc,'sqlstate',None)
    return {'42P01':'DB_NOT_INITIALIZED','42501':'DB_PERMISSION','28P01':'DB_AUTH','28000':'DB_AUTH','3D000':'DB_NOT_FOUND','55P03':'DB_BUSY'}.get(state,'DB_UNAVAILABLE')

def authorized(header, user, password):
    if not user or ':' in user or not password or len(password)<16: return False
    try:
        scheme, token = header.split(' ',1)
        if scheme.lower()!='basic': return False
        value=base64.b64decode(token,validate=True)
        return hmac.compare_digest(value,(user+':'+password).encode('utf-8'))
    except (ValueError,TypeError): return False

def csrf_token(user,password):
    return hmac.new(password.encode(),('SPK-V5-CSRF:'+user).encode(),hashlib.sha256).hexdigest()

def json_response(data,status=200):
    return json.dumps(data,ensure_ascii=False,allow_nan=False).encode(),status,{'Content-Type':'application/json; charset=utf-8',**SECURITY}

def dispatch(method,path,headers,body,source,workbook,state,token):
    """Run the same local HTTP business logic without starting a listening server.
    Returns response + state bytes. All temporary files are deleted per request.
    """
    global BASELINE_HASH
    with LOCK, tempfile.TemporaryDirectory(prefix='spk-v5-') as td:
        p=Path(td); src=p/'master.csv'; book=p/'workbook.xlsx'; db=p/'spk.sqlite3'
        src.write_bytes(source); book.write_bytes(workbook); db.write_bytes(state)
        sha=hashlib.sha256(source).hexdigest()
        overrides={'SPK_SOURCE':str(src),'SPK_WORKBOOK':str(book),'SPK_DB':str(db)}
        old={k:os.environ.get(k) for k in overrides}; os.environ.update(overrides)
        try:
            import core_http as core
            import store, review
            store.DB=db; store.SOURCE=src; core.SOURCE=src; review.SOURCE=src
            if BASELINE_HASH!=sha:
                # Reload the reviewed source rows after a controlled cloud migration.
                # Rubric/class metadata remains fixed across V5.1.1 and V6.
                refreshed=store.source_data()
                if set(p['kode_kompetensi'] for p in refreshed)!=set(store.CLASSES):raise RuntimeError('Unexpected source class set')
                store.RAW[:]=refreshed
            BASELINE_HASH=sha
            core.TOKEN=token
            class Capture(core.Handler):
                def allowed(self): return True  # Outer Flask adapter authenticates every request.
                def reply(self,payload,status=200,mime='application/json; charset=utf-8',filename=None):
                    if not isinstance(payload,bytes):payload=json.dumps(payload,ensure_ascii=False,allow_nan=False).encode()
                    h={'Content-Type':mime,**SECURITY}
                    if filename:h['Content-Disposition']=f'attachment; filename="{filename}"'
                    self.captured=(payload,status,h)
            handler=object.__new__(Capture);handler.path=path;handler.headers=headers;handler.rfile=io.BytesIO(body)
            if method=='GET': handler.do_GET()
            elif method=='POST': handler.do_POST()
            else: return json_response({'error':'Metode tidak diizinkan'},405),state
            response=handler.captured
            return response,db.read_bytes() if method=='POST' and 200<=response[1]<300 else state
        finally:
            for k,v in old.items():
                if v is None:os.environ.pop(k,None)
                else:os.environ[k]=v

def database_request(method,path,headers,body,token,database_url):
    import psycopg
    # Connection and transaction are scoped to a request. A dedicated database
    # role and SSL-enabled connection string must be configured by the owner.
    with psycopg.connect(database_url,connect_timeout=10) as con:
        with con.cursor() as cur:
            cur.execute("SET LOCAL lock_timeout = '10s'")
            cur.execute('SELECT source_csv, workbook, sqlite_state FROM spk_v5_private_state WHERE id=1'+(' FOR UPDATE' if method=='POST' else ''))
            row=cur.fetchone()
            if not row:return json_response({'error':'Database belum diinisialisasi oleh administrator.','code':'DB_NOT_INITIALIZED'},503)
            response,new_state=dispatch(method,path,headers,body,*(bytes(x) for x in row),token)
            if method=='POST' and 200<=response[1]<300 and new_state!=bytes(row[2]):
                cur.execute('UPDATE spk_v5_private_state SET sqlite_state=%s,revision=revision+1,updated_at=now() WHERE id=1',(new_state,))
            return response
