"""Initialize a private dedicated PostgreSQL database exactly once.
Run locally, never from Vercel. Optional --backup exports current SQLite state.
"""
import argparse,getpass,os,sys,tempfile,sqlite3
from contextlib import closing
from pathlib import Path
root=Path(__file__).resolve().parents[1];sys.path.insert(0,str(root));sys.path.insert(0,str(root/'cloud'))
from runtime import SCHEMA

def main():
    parser=argparse.ArgumentParser();group=parser.add_mutually_exclusive_group();group.add_argument('--backup',action='store_true');group.add_argument('--check',action='store_true');args=parser.parse_args()
    import psycopg
    url=os.environ.get('DATABASE_URL') or getpass.getpass('URL PostgreSQL privat (input tersembunyi): ')
    url=url.strip()
    if not url.startswith(('postgresql://','postgres://')):raise SystemExit('URL PostgreSQL tidak valid.')
    with psycopg.connect(url,connect_timeout=15) as con:
        with con.cursor() as cur:
            if args.check:
                cur.execute('SELECT sqlite_state,revision FROM spk_v5_private_state WHERE id=1');row=cur.fetchone()
                if not row:raise SystemExit('Database belum diinisialisasi. Jalankan seed_cloud.py tanpa --check.')
                with tempfile.TemporaryDirectory() as td:
                    file=Path(td)/'check.sqlite3';file.write_bytes(bytes(row[0]))
                    with closing(sqlite3.connect(str(file))) as local:
                        integrity=local.execute('PRAGMA integrity_check').fetchone()[0]
                        counts=local.execute('SELECT code,COUNT(*) FROM participants GROUP BY code ORDER BY code').fetchall()
                    if integrity!='ok':raise SystemExit('Integritas SQLite tidak lolos pemeriksaan.')
                    print('Koneksi PostgreSQL: OK; integritas SQLite: OK; revisi:',row[1])
                    for code,count in counts:print(code,count)
                    print('Total peserta:',sum(count for _,count in counts))
                return
            if args.backup:
                cur.execute('SELECT sqlite_state FROM spk_v5_private_state WHERE id=1');row=cur.fetchone()
                if not row:raise SystemExit('Tidak ada data untuk dicadangkan.')
                from datetime import datetime,timezone
                out=root/'data'/('cloud-backup-'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')+'.sqlite3');out.write_bytes(bytes(row[0]));print('Backup privat:',out);return
            cur.execute(SCHEMA)
            cur.execute('SELECT 1 FROM spk_v5_private_state WHERE id=1')
            if cur.fetchone():print('Database sudah diinisialisasi; tidak ditimpa.');return
            import store
            with tempfile.TemporaryDirectory() as td:
                store.DB=Path(td)/'seed.sqlite3';store.init()
                with store.connect() as local: assert len(store.participants(local))==150
                cur.execute('INSERT INTO spk_v5_private_state(id,source_csv,workbook,sqlite_state) VALUES(1,%s,%s,%s) ON CONFLICT(id) DO NOTHING',(store.SOURCE.read_bytes(),(root/'data'/'Perhitungan_AHP_SAW_150.xlsx').read_bytes(),store.DB.read_bytes()))
    print('Inisialisasi selesai. Data sumber di database privat, bukan file deployment.')
if __name__=='__main__':
    try: main()
    except Exception as e:
        print('Gagal:',type(e).__name__,file=sys.stderr);raise SystemExit(1)
