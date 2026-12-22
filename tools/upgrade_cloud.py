"""Explicit, transactional V5.1.1 -> V6 source/workbook migration.
No database reseed. Refuses conflicting edits. Private backups are local only.
"""
import argparse,csv,datetime,getpass,hashlib,io,json,os,sqlite3,sys,tempfile,zipfile
from pathlib import Path
from contextlib import closing
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from engine import NUMERIC,derive
OLD=ROOT/'data/master_v511_original.csv';NEW=ROOT/'data/master.csv';BOOK=ROOT/'data/Perhitungan_AHP_SAW_150.xlsx'

def records(blob):return {r['nomor_registrasi']:r for r in csv.DictReader(io.StringIO(blob.decode('utf-8-sig')))}

def migrate_state(source,state):
    old,new=OLD.read_bytes(),NEW.read_bytes()
    if source not in (old,new):raise ValueError('Master cloud berbeda dari versi yang dikenali; migrasi dihentikan.')
    before,after=records(old),records(new);assert set(before)==set(after)
    fields={k:[f for f in NUMERIC if float(before[k][f])!=float(after[k][f])] for k in before}
    with tempfile.TemporaryDirectory(prefix='spk-v6-migrate-') as td:
        path=Path(td)/'state.sqlite3';path.write_bytes(state)
        with closing(sqlite3.connect(path)) as con:
            if con.execute('PRAGMA integrity_check').fetchone()[0]!='ok':raise ValueError('Integritas state lama gagal.')
            live={r[0]:json.loads(r[2]) for r in con.execute('SELECT reg,code,payload FROM participants')}
            if set(live)!=set(after):raise ValueError('Registrasi aktif berbeda dari 150 data Excel; tidak ada data yang ditimpa.')
            conflicts=sum(any(float(p[f]) not in ({float(before[k][f]),float(after[k][f])} if f in fields[k] else {float(after[k][f])}) for f in NUMERIC) or p['kode_kompetensi']!=after[k]['kode_kompetensi'] for k,p in live.items())
            if conflicts:raise ValueError(f'{conflicts} peserta memiliki perubahan nilai/kompetensi di luar revisi Excel. Migrasi dibatalkan agar edit operator tidak hilang.')
            changed=0;cells=0
            with con:
                for k,p in live.items():
                    diff={f:float(after[k][f]) for f in fields[k] if p[f]!=float(after[k][f])}
                    if diff:
                        p.update(diff);p['status_total']=after[k]['status_total'];con.execute('UPDATE participants SET payload=? WHERE reg=?',(json.dumps(p,ensure_ascii=False),k));changed+=1;cells+=len(diff)
                # All historical evaluations remain available via existing archive trigger.
                if source==old:
                    con.execute('DELETE FROM evaluation')
                    con.execute('INSERT INTO audit(at,event,detail) VALUES(?,?,?)',(datetime.datetime.now(datetime.timezone.utc).isoformat(),'MIGRASI EXCEL V6',f'{changed} peserta, {cells} sel direkonsiliasi; formula V6, evaluasi lama diarsipkan.'))
            assert con.execute('PRAGMA integrity_check').fetchone()[0]=='ok'
            counts=dict(con.execute('SELECT code,COUNT(*) FROM participants GROUP BY code'))
            assert counts=={k:30 for k in ['PLC','TPTU','FTGR','VDGR','TOTO']}
            respondents=con.execute('SELECT COUNT(*) FROM respondents').fetchone()[0]
            for p in (json.loads(r[0]) for r in con.execute('SELECT payload FROM participants')):
                assert all(float(p[f])==float(after[p['nomor_registrasi']][f]) for f in NUMERIC)
        return path.read_bytes(),changed,cells,respondents

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--apply',action='store_true');args=parser.parse_args()
    import psycopg
    url=(os.environ.get('DATABASE_URL') or getpass.getpass('URL PostgreSQL privat (input tersembunyi): ')).strip()
    if not url.startswith(('postgresql://','postgres://')):raise ValueError('URL PostgreSQL tidak valid.')
    with psycopg.connect(url,connect_timeout=15) as con:
        with con.cursor() as cur:
            cur.execute("SET LOCAL lock_timeout = '10s'")
            cur.execute('SELECT source_csv,workbook,sqlite_state,revision FROM spk_v5_private_state WHERE id=1 FOR UPDATE');row=cur.fetchone()
            if not row:raise ValueError('State cloud tidak ditemukan. Jangan reseed secara otomatis.')
            src,book,state=map(bytes,row[:3]);next_state,n,c,a=migrate_state(src,state)
            print(f'Validasi OK: 150 peserta, 5 kelas. Perlu ubah {c} sel pada {n} peserta. Narasumber aktif: {a}. Revisi lama: {row[3]}.')
            if a:print('Catatan: bobot AHP aktif dipertahankan; skor bisa berbeda dari snapshot bobot acuan.')
            if not args.apply:print('DRY RUN: tidak ada perubahan. Jalankan ulang --apply setelah memeriksa hasil.');return
            new_src=NEW.read_bytes();new_book=BOOK.read_bytes()
            if src==new_src and book==new_book and not c:print('Cloud sudah sinkron. Tidak diubah.');return
            backup=ROOT/'private-backup';backup.mkdir(exist_ok=True);out=backup/('before-v6-'+datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')+'.zip')
            with zipfile.ZipFile(out,'w',zipfile.ZIP_DEFLATED) as z:
                for name,data in [('source.csv',src),('workbook.xlsx',book),('state.sqlite3',state)]:z.writestr(name,data)
                z.writestr('revision.txt',str(row[3]))
            cur.execute('UPDATE spk_v5_private_state SET source_csv=%s,workbook=%s,sqlite_state=%s,revision=revision+1,updated_at=now() WHERE id=1',(new_src,new_book,next_state))
        con.commit()
    print('MIGRASI V6 BERHASIL. Backup privat:',out)
if __name__=='__main__':
    try:main()
    except ValueError as e:print('Dibatalkan:',e,file=sys.stderr);sys.exit(1)
    except Exception as e:print('Gagal:',type(e).__name__,file=sys.stderr);sys.exit(1)
