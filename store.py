"""SQLite persistence; source CSV is immutable. No external database needed."""
import csv, json, sqlite3, io, os, datetime
from pathlib import Path
from engine import *
ROOT=Path(__file__).resolve().parent
SOURCE=Path(os.environ.get('SPK_SOURCE',str(ROOT/'data'/'master.csv')))
DB=Path(os.environ.get('SPK_DB',str(ROOT/'data'/'spk.sqlite3')))
IDENTITY=['nomor_registrasi','nama_excel','sekolah_excel','kode_kompetensi']
FLAGS=['status_identitas','verifikasi_pre','verifikasi_post']
TEXT=IDENTITY+FLAGS+['catatan_validasi','sumber_tes','file_praktik','sheet_praktik','baris_excel']

def source_data():
    with SOURCE.open(encoding='utf-8-sig',newline='') as f: return list(csv.DictReader(f))
RAW=source_data()
CLASSES={}
for p in RAW:
    c=p['kode_kompetensi']; CLASSES[c]={'code':c,'code_full':p['kode_kompetensi_pelatihan'],'name':p['nama_kompetensi'],'name_excel':p['nama_kompetensi_excel'],'location':p['lokasi_pelatihan'],'labels':[p[f'label_skill_{i}'] for i in range(1,6)],'maxima':[float(p[f'maks_skill_{i}']) for i in range(1,6)]}
CLASSES={k:CLASSES[k] for k in ['PLC','TPTU','FTGR','VDGR','TOTO']}

class ClosingConnection(sqlite3.Connection):
    def __exit__(self,*args):
        try:return super().__exit__(*args)
        finally:self.close()

def connect():
    DB.parent.mkdir(parents=True,exist_ok=True); con=sqlite3.connect(DB,timeout=10,factory=ClosingConnection);con.row_factory=sqlite3.Row;con.execute('PRAGMA foreign_keys=ON');return con

def now():return datetime.datetime.now(datetime.timezone.utc).isoformat(timespec='seconds')

def init():
    with connect() as con:
        con.executescript('''CREATE TABLE IF NOT EXISTS participants(reg TEXT PRIMARY KEY, code TEXT NOT NULL, payload TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS respondents(id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL, payload TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS evaluation(code TEXT PRIMARY KEY, payload TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS audit(id INTEGER PRIMARY KEY AUTOINCREMENT, at TEXT NOT NULL, event TEXT NOT NULL, detail TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS metadata(key TEXT PRIMARY KEY,value TEXT NOT NULL);''')
        if not con.execute("SELECT 1 FROM metadata WHERE key='seeded'").fetchone():
            for p in RAW:
                q=validate(p,source=True); con.execute('INSERT INTO participants VALUES(?,?,?)',(q['nomor_registrasi'],q['kode_kompetensi'],json.dumps(q,ensure_ascii=False)))
            con.execute("INSERT INTO metadata VALUES('seeded','1')");log(con,'IMPORT AWAL',f'{len(RAW)} peserta dari master CSV UPT')
        from review import initialize
        initialize(con)

def log(con,event,detail):con.execute('INSERT INTO audit(at,event,detail) VALUES(?,?,?)',(now(),event,detail))

def validate(p,source=False):
    c=str(p.get('kode_kompetensi','')).strip();
    if c not in CLASSES: raise ValueError('Kode kompetensi tidak dikenal')
    q={k:str(p.get(k,'') or '').strip() for k in TEXT}
    for k in IDENTITY:
        if not q[k] or len(q[k])>240: raise ValueError(f'{k} wajib diisi (maks 240 karakter)')
    if len(q['nomor_registrasi'])>80: raise ValueError('Nomor registrasi terlalu panjang')
    for k in NUMERIC:
        hi=100 if k in ['pre_test','post_test'] else (5 if k in ATTITUDE else CLASSES[c]['maxima'][SKILLS.index(k)])
        q[k]=number(p.get(k),0,hi,k)
    if source:
        derived=derive(q)
        for key in ['kenaikan_nilai','total_skill','total_praktik_excel']:
            if abs(float(p[key])-derived[key])>1e-7: raise ValueError(f'Sumber tidak konsisten: {q["nomor_registrasi"]} {key}')
        q['total_praktik_sql']=float(p['total_praktik_sql']); q['status_total']=p['status_total']
    else:
        for k in FLAGS:
            if not q[k]:q[k]='BELUM DIVERIFIKASI'
        q['total_praktik_sql']=None;q['status_total']='Data input manual'
    return q

def participants(con,c=None):
    rows=con.execute('SELECT payload FROM participants'+(' WHERE code=?' if c else '')+' ORDER BY reg',(c,) if c else ()).fetchall()
    return [json.loads(r[0]) for r in rows]

def respondents(con):return [{**json.loads(r['payload']),'id':r['id']} for r in con.execute('SELECT * FROM respondents ORDER BY id')]

def flags(p):
    return not all(p[k].startswith(('COCOK','TERKONFIRMASI')) for k in FLAGS) or p.get('status_total') not in ('SAMA','PEMBULATAN SQL (sesuai)','TERKONFIRMASI oleh operator')

def save_participant(con,p,original=None):
    q=validate(p);reg=q['nomor_registrasi']
    if original:
        row=con.execute('SELECT payload FROM participants WHERE reg=?',(original,)).fetchone()
        if not row:raise ValueError('Peserta tidak ditemukan')
        old=json.loads(row[0]);
        for k in FLAGS+['catatan_validasi']:
            if k not in p:q[k]=old[k]
        if reg!=original or q['kode_kompetensi']!=old['kode_kompetensi']:raise ValueError('Nomor registrasi dan kompetensi data lama tidak boleh diubah.')
        for k in ['sumber_tes','file_praktik','sheet_praktik','baris_excel','total_praktik_sql','status_total']:q[k]=old.get(k)
        if any(q[k]!=old[k] for k in ['nama_excel','sekolah_excel']):q['status_identitas']='BELUM DIVERIFIKASI — identitas diubah'
        for key,flag in [('pre_test','verifikasi_pre'),('post_test','verifikasi_post')]:
            if q[key]!=old[key]:q[flag]='BELUM DIVERIFIKASI — nilai diubah'
        if any(q[k]!=old[k] for k in ATTITUDE+SKILLS):q['status_total']='Praktik diubah operator'
        for k in FLAGS:
            if q[k]!=old[k] and q[k] not in ('TERKONFIRMASI oleh operator','BELUM DIVERIFIKASI') and not q[k].startswith('BELUM DIVERIFIKASI — '):
                raise ValueError('Status sumber tidak boleh ditetapkan ulang secara manual.')
        if p.get('konfirmasi_praktik') in (True,'on'):
            if any(q[k]!=old[k] for k in ATTITUDE+SKILLS):raise ValueError('Simpan perubahan praktik terlebih dahulu sebelum konfirmasi.')
            q['status_total']='TERKONFIRMASI oleh operator'
        if (any(q[k]!=old[k] and q[k].startswith('TERKONFIRMASI') for k in FLAGS) or (q['status_total']!=old['status_total'] and q['status_total'].startswith('TERKONFIRMASI'))) and not q['catatan_validasi']:raise ValueError('Catatan bukti konfirmasi wajib diisi.')
        if q['catatan_validasi']!=old.get('catatan_validasi','') and not q['catatan_validasi'] and any(q[k].startswith('TERKONFIRMASI') for k in FLAGS+['status_total']):raise ValueError('Bukti konfirmasi tidak boleh dikosongkan.')
        con.execute('UPDATE participants SET payload=? WHERE reg=?',(json.dumps(q,ensure_ascii=False),reg));log(con,'UBAH PESERTA',json.dumps({'registrasi':reg,'perubahan':{k:{'sebelum':old.get(k),'sesudah':q.get(k)} for k in q if q.get(k)!=old.get(k)}},ensure_ascii=False))
    else:
        q.update({k:'BELUM DIVERIFIKASI — input manual' for k in FLAGS});con.execute('INSERT INTO participants VALUES(?,?,?)',(reg,q['kode_kompetensi'],json.dumps(q,ensure_ascii=False)));log(con,'TAMBAH PESERTA',reg)
    con.execute('DELETE FROM evaluation WHERE code=?',(q['kode_kompetensi'],))

def import_csv(con,content):
    if not isinstance(content,str):raise ValueError('CSV harus berupa teks')
    reader=csv.DictReader(io.StringIO(content.lstrip('\ufeff'))); required=set(IDENTITY+NUMERIC)
    if len(set(reader.fieldnames or []))!=len(reader.fieldnames or []):raise ValueError('Header CSV duplikat')
    if not required.issubset(reader.fieldnames or []):raise ValueError('Header CSV kurang: '+', '.join(sorted(required-set(reader.fieldnames or []))))
    rows=list(reader)
    if not rows or len(rows)>10000:raise ValueError('CSV harus berisi 1–10000 baris')
    seen=set(); validated=[]
    for i,p in enumerate(rows,2):
        if None in p or any(v is None for v in p.values()):raise ValueError(f'Baris {i}: jumlah kolom tidak sesuai header')
        try:q=validate(p)
        except ValueError as e:raise ValueError(f'Baris {i}: {e}')
        reg=q['nomor_registrasi']
        if reg in seen or con.execute('SELECT 1 FROM participants WHERE reg=?',(reg,)).fetchone():raise ValueError(f'Baris {i}: registrasi duplikat {reg}; impor dibatalkan')
        seen.add(reg); q.update({k:'BELUM DIVERIFIKASI — impor baru' for k in FLAGS});validated.append(q)
    for q in validated:con.execute('INSERT INTO participants VALUES(?,?,?)',(q['nomor_registrasi'],q['kode_kompetensi'],json.dumps(q,ensure_ascii=False)))
    con.execute('DELETE FROM evaluation');log(con,'IMPOR CSV',str(len(validated))+' peserta');return len(validated)
