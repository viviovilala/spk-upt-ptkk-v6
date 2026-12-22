from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse,parse_qs
import csv,io,json,secrets,sqlite3,os,sys,webbrowser
from pathlib import Path
from engine import *
from store import *
import review
import analytics
TOKEN=secrets.token_urlsafe(32)
RELEASE='6.0'
BUILD='6.0-restored-drill2'
EXPECTED_SOURCE_SHA='3f9544ab3c7e1636a4ec897a0907ae0b2c310205469be67b7c25f5fddee05786'
EXPECTED_BOOK_SHA='dd53f46b185e2dbe975c603791c5ab5f6e592016705b4fbefba07f1e4cc80013'
STATIC=ROOT/'static'

def cls(code):
    if code not in CLASSES:raise ValueError('Kompetensi tidak dikenal')
    return code

def evaluate(con,code,k=5,delta=20):
    code=cls(code);ps=participants(con,code);a=group_ahp(respondents(con)); saved=con.execute('SELECT payload FROM evaluation WHERE code=?',(code,)).fetchone()
    if saved and json.loads(saved[0]).get('digest')!=review.digest(ps,a): saved=None
    base={'class':CLASSES[code],'ahp':a,'count':len(ps),'flag_count':sum(flags(p) for p in ps),'evaluation':json.loads(saved[0]) if saved else None,'participants':[{**p,**derive(p)} for p in ps]}
    if not a['ready']:return {**base,'blocked':True,'reason':'CR matriks individu atau gabungan melebihi 0,10. Revisi AHP sebelum SAW.'}
    result=saw(ps,a['weights']);s=sensitivity(ps,a['weights'],k,delta)
    return {**base,'blocked':False,'result':result,'sensitivity':s,'status':('Pemeringkatan berdasarkan bobot acuan UPT' if a['reference_only'] else 'Pemeringkatan berdasarkan bobot hasil AHP')}

def csv_bytes(rows):
    f=io.StringIO(newline='');w=csv.writer(f)
    for row in rows:
        # Protect spreadsheet viewers against formula injection in free text.
        w.writerow([("'"+v if isinstance(v,str) and v.startswith(('=','+','-','@','\t','\r')) else v) for v in row])
    return ('\ufeff'+f.getvalue()).encode('utf-8')

def export(con,code,kind,k=5,delta=20):
    if kind not in ('data','calculation','template','comparison_template','batch','matrix','excel_inputs','excel_class'):raise ValueError('Jenis ekspor tidak dikenal')
    if kind=='template':return csv_bytes([IDENTITY+NUMERIC])
    if kind=='comparison_template':return csv_bytes([review.COMPARE_FIELDS])
    if kind=='matrix':
        a=group_ahp(respondents(con));return csv_bytes(a['matrix'])
    if kind=='excel_class':
        fields=['nomor_registrasi','nama_excel','sekolah_excel']+NUMERIC
        return csv_bytes([fields]+[[p[k] for k in fields] for p in participants(con,cls(code))])
    if kind=='excel_inputs':
        return csv_bytes([['kode_kompetensi','nomor_registrasi','nama_excel','sekolah_excel']+NUMERIC]+[[p[k] for k in ['kode_kompetensi','nomor_registrasi','nama_excel','sekolah_excel']+NUMERIC] for p in participants(con)])
    if kind=='batch':
        b=review.review_class(con,cls(code))['batch'];return csv_bytes([['Kriteria','Delta','Valid','Jumlah berubah','Juara tetap','Pergeseran maks','Rata-rata pergeseran','Juara','Total bobot']]+[[f"C{r['k']+1}",r['delta'],r['valid'],r.get('changed_count'),r.get('top_stable'),r.get('max_shift'),r.get('mean_shift'),'; '.join(r.get('top',[])),sum(r.get('weights',[])) if r['valid'] else None] for r in b])
    if kind=='data':
        ps=participants(con,cls(code) if code else None); fields=IDENTITY+NUMERIC+FLAGS+['catatan_validasi','sumber_tes','file_praktik','sheet_praktik','baris_excel','total_praktik_sql','status_total','kenaikan_nilai','total_skill','total_praktik_excel']
        return csv_bytes([fields+[f'C{i+1}' for i in range(6)]]+[[{**p,**derive(p)}.get(k) for k in fields]+derive(p)['criteria'] for p in ps])
    e=evaluate(con,code,k,delta);a=e['ahp'];names=[x[0] for x in CRITERIA]; rows=[['PERHITUNGAN AHP – SAW',CLASSES[code]['code_full']],['Status bobot',a['mode']],['Pairwise comparison'],['Kriteria']+names]
    rows += [[n]+r for n,r in zip(names,a['matrix'])]+[['TOTAL']+a['column_sums'],[],['Normalisasi bobot'],['Kriteria']+names+['Bobot prioritas']]+[[n]+r+[w] for n,r,w in zip(names,a['normalized'],a['weights'])]
    rows += [[],['Weighted sum vector'],['Kriteria']+names+['Weighted sum','Consistency vector']]+[[n]+r+[s,c] for n,r,s,c in zip(names,a['weighted'],a['weighted_sum'],a['consistency_vector'])]+[['Lambda max',a['lambda_max']],['CI',a['ci']],['RI',a['ri']],['CR',a['cr']],['Konsisten secara matematis',a['ready']],['Sumber CR','Rekonstruksi rasio — bukan penilaian asli' if a['reference_only'] else 'Matriks narasumber']]
    if e['blocked']:return csv_bytes(rows)
    rs=e['result']['rows'];rows += [[],['Status hasil',e['status']],['Matriks keputusan'],['Registrasi','Nama']+names]+[[r['nomor_registrasi'],r['nama_excel']]+r['x'] for r in rs]+[['MAX','']+e['result']['maxima']]
    for title,key in [('Matriks ternormalisasi','r'),('Matriks ternormalisasi terbobot','y')]:rows += [[],[title],['Registrasi']+names]+[[r['nomor_registrasi']]+r[key] for r in rs]
    rows += [[],['Perangkingan'],['Rank','Registrasi','Nama','Preferensi']]+[[r['rank'],r['nomor_registrasi'],r['nama_excel'],r['score']] for r in rs]
    rows += [[],[f'Sensitivitas (C{k+1}, {delta:+g}% relatif)'],['Bobot baru']+e['sensitivity']['weights'],['Registrasi','Rank awal','Rank baru','Skor baru']]+[[r['nomor_registrasi'],r['old_rank'],r['rank'],r['score']] for r in e['sensitivity']['rows']]
    rows += [[],['Evaluasi kesesuaian',json.dumps(e['evaluation'],ensure_ascii=False) if e['evaluation'] else 'Belum dinilai']];return csv_bytes(rows)

class Handler(BaseHTTPRequestHandler):
    def reply(self,body,status=200,mime='application/json; charset=utf-8',filename=None):
        if not isinstance(body,bytes):body=json.dumps(body,ensure_ascii=False,allow_nan=False).encode()
        self.send_response(status);self.send_header('Content-Type',mime);self.send_header('Content-Length',str(len(body)));self.send_header('Cache-Control','no-store');self.send_header('X-Content-Type-Options','nosniff');self.send_header('X-Frame-Options','DENY');self.send_header('Referrer-Policy','no-referrer');self.send_header('Content-Security-Policy',"default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'")
        if filename:self.send_header('Content-Disposition',f'attachment; filename="{filename}"')
        self.end_headers();self.wfile.write(body)
    def allowed(self):
        host=self.headers.get('Host','').split(':')[0];return host in ('127.0.0.1','localhost')
    def do_GET(self):
        if not self.allowed():return self.reply({'error':'Host lokal saja'},403)
        u=urlparse(self.path);q=parse_qs(u.query);get=lambda k,d='':q.get(k,[d])[0]
        try:
            if u.path=='/favicon.ico':return self.reply(b'',status=204,mime='image/x-icon')
            if u.path=='/api/workbook':return self.reply(Path(os.environ.get('SPK_WORKBOOK',str(ROOT/'data'/'Perhitungan_AHP_SAW_150.xlsx'))).read_bytes(),mime='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',filename='Perhitungan_AHP_SAW_150.xlsx')
            if u.path in ('/','/app.js','/style.css'):
                name={'/':'index.html','/app.js':'app.js','/style.css':'style.css'}[u.path];mime={'index.html':'text/html','app.js':'application/javascript','style.css':'text/css'}[name]+'; charset=utf-8';return self.reply((STATIC/name).read_bytes(),mime=mime)
            with connect() as con:
                con.execute('BEGIN')
                if u.path=='/api/version':return self.reply({'release':RELEASE,'build':BUILD,'calculation_version':review.VERSION,'reference_weights':TARGET_WEIGHTS})
                if u.path=='/api/workbook-status':
                    a=group_ahp(respondents(con));base={p['nomor_registrasi']:p for p in RAW};ps=participants(con);current=len(ps)==len(base) and all(p['nomor_registrasi'] in base and all(p[k]==float(base[p['nomor_registrasi']][k]) for k in NUMERIC) for p in ps) and a['reference_only']
                    book=Path(os.environ.get('SPK_WORKBOOK',str(ROOT/'data'/'Perhitungan_AHP_SAW_150.xlsx')));source_current=review.hashlib.sha256(SOURCE.read_bytes()).hexdigest()==EXPECTED_SOURCE_SHA;book_current=book.is_file() and review.hashlib.sha256(book.read_bytes()).hexdigest()==EXPECTED_BOOK_SHA
                    return self.reply({'baseline_match':current and source_current and book_current,'source_current':source_current,'workbook_current':book_current,'label':'Workbook snapshot bobot acuan; gunakan ekspor input/matriks untuk data atau AHP aktif yang berubah.'})
                if u.path=='/api/state':
                    ps=participants(con);a=group_ahp(respondents(con));return self.reply(dict(release=RELEASE,token=TOKEN,classes=CLASSES,criteria=CRITERIA,pairs=PAIRS,scale=SCALE,proposal=PROPOSAL,ahp=a,participants=[{**p,**derive(p)} for p in ps],summary=[{**c,'count':sum(p['kode_kompetensi']==k for p in ps),'flags':sum(p['kode_kompetensi']==k and flags(p) for p in ps)} for k,c in CLASSES.items()]))
                if u.path in ('/api/detail','/api/participant-compare'):
                    c=cls(get('code'));ps=participants(con,c);a=group_ahp(respondents(con))
                    if not a['ready']:raise ValueError('CR tidak konsisten. Revisi AHP.')
                    if u.path=='/api/detail':return self.reply(analytics.details(ps,a['weights'],get('reg')))
                    return self.reply(analytics.compare_people(ps,a['weights'],get('a'),get('b')))
                if u.path=='/api/result':return self.reply(evaluate(con,get('code'),int(get('k','5')),float(get('delta','20'))))
                if u.path=='/api/overview':
                    a=group_ahp(respondents(con));out=[]
                    for k,c in CLASSES.items():
                        ps=participants(con,k);r=saw(ps,a['weights'])['rows'] if a['ready'] else [];n=len(ps)
                        out.append({'code':k,'count':n,'flags':sum(flags(p) for p in ps),'avg_pre':sum(p['pre_test'] for p in ps)/n if n else None,'avg_post':sum(p['post_test'] for p in ps)/n if n else None,'avg_practice':sum(derive(p)['total_praktik_excel'] for p in ps)/n if n else None,'gain_counts':{'up':sum(p['post_test']>p['pre_test'] for p in ps),'same':sum(p['post_test']==p['pre_test'] for p in ps),'down':sum(p['post_test']<p['pre_test'] for p in ps)},'review_ready':review.review_class(con,k,False)['ready'],'top':[{'reg':p['nomor_registrasi'],'name':p['nama_excel'],'score':p['score']} for p in r if p['rank']==1],'top5':[{'reg':p['nomor_registrasi'],'name':p['nama_excel'],'score':p['score'],'rank':p['rank']} for p in r if p['rank']<=5]})
                    return self.reply(out)
                if u.path=='/api/review':return self.reply({'class_review':review.review_class(con,cls(get('code'))),'overview':[review.review_class(con,c,False) for c in CLASSES],'evidence':review.get_evidence(con),'source_hash':review.hashlib.sha256(SOURCE.read_bytes()).hexdigest(),'history':[dict(r) for r in con.execute('SELECT * FROM evaluation_history WHERE code=? ORDER BY id DESC LIMIT 30',(get('code'),))]})
                if u.path=='/api/snapshot':
                    code=cls(get('code')); payload={'version':review.VERSION,'created':now(),'review':review.review_class(con,code),'calculation':evaluate(con,code),'evidence':review.get_evidence(con)};return self.reply(payload,filename=f'SPK_snapshot_{code}.json')
                if u.path=='/api/audit':return self.reply([dict(r) for r in con.execute('SELECT * FROM audit ORDER BY id DESC LIMIT 500')])
                if u.path=='/api/export':
                    code=get('code');kind=get('kind','data');
                    if code:cls(code)
                    return self.reply(export(con,code,kind,int(get('k','5')),float(get('delta','20'))),mime='text/csv; charset=utf-8',filename=f'SPK_{kind}_{code or "SEMUA"}.csv')
            return self.reply({'error':'Tidak ditemukan'},404)
        except (ValueError,KeyError,TypeError,OverflowError) as e:return self.reply({'error':str(e)},400)
        except sqlite3.Error:return self.reply({'error':'Database tidak dapat dibaca. Coba kembali.'},503)
    def do_POST(self):
        if not self.allowed() or not secrets.compare_digest(self.headers.get('X-SPK-Token',''),TOKEN):return self.reply({'error':'Token tidak valid; muat ulang halaman.'},403)
        try:
            size=int(self.headers.get('Content-Length','0'))
            if not 0<size<=8_000_000:raise ValueError('Ukuran input tidak valid')
            data=json.loads(self.rfile.read(size));path=urlparse(self.path).path
            if not isinstance(data,dict):raise ValueError('Input JSON harus berupa objek')
            with connect() as con:
                con.execute('BEGIN IMMEDIATE')
                if path=='/api/whatif-value':
                    c=cls(data['code']);a=group_ahp(respondents(con))
                    if not a['ready']:raise ValueError('CR tidak konsisten. Revisi AHP.')
                    return self.reply(analytics.whatif(participants(con,c),a['weights'],data['reg'],data['field'],data['value'],CLASSES[c]['maxima']))
                if path=='/api/participant':
                    if not isinstance(data.get('participant'),dict):raise ValueError('Data peserta harus berupa objek')
                    save_participant(con,data['participant'],data.get('original'))
                elif path=='/api/delete':
                    reg=data['reg'];row=con.execute('SELECT code FROM participants WHERE reg=?',(reg,)).fetchone()
                    if not row:raise ValueError('Peserta tidak ditemukan')
                    con.execute('DELETE FROM participants WHERE reg=?',(reg,));con.execute('DELETE FROM evaluation WHERE code=?',(row['code'],));log(con,'HAPUS PESERTA',reg)
                elif path=='/api/import':n=import_csv(con,data['csv']);con.commit();return self.reply({'ok':True,'message':f'{n} peserta berhasil ditambahkan'})
                elif path=='/api/compare':
                    reports=review.compare(con,data['csv'],data['operator']);con.commit();return self.reply({'ok':True,'reports':reports,'message':'Hasil pembandingan tercatat.'})
                elif path=='/api/evidence':review.save_evidence(con,data)
                elif path=='/api/ahp-preview':return self.reply(ahp(pair_matrix(data['values'])))
                elif path=='/api/respondent':
                    name=str(data.get('name','')).strip();evidence=str(data.get('evidence','')).strip();approved=data.get('approved') is True;vals=data['values'];a=ahp(pair_matrix(vals))
                    if not name or len(name)>150:raise ValueError('Nama narasumber wajib diisi')
                    if approved and (not evidence or not a['consistent']):raise ValueError('Konfirmasi penilaian membutuhkan bukti dan CR konsisten.')
                    p=dict(name=name,evidence=evidence,approved=approved,values=vals);rid=data.get('id')
                    if any(r['name'].strip().casefold()==name.casefold() and r['id']!=rid for r in respondents(con)):raise ValueError('Nama narasumber sudah terdaftar.')
                    if rid:
                        cur=con.execute('UPDATE respondents SET name=?,payload=? WHERE id=?',(name,json.dumps(p,ensure_ascii=False),rid))
                        if not cur.rowcount:raise ValueError('Narasumber tidak ditemukan')
                    else:con.execute('INSERT INTO respondents(name,payload) VALUES(?,?)',(name,json.dumps(p,ensure_ascii=False)))
                    con.execute('DELETE FROM evaluation');log(con,'SIMPAN AHP',name)
                elif path=='/api/respondent/delete':con.execute('DELETE FROM respondents WHERE id=?',(data['id'],));con.execute('DELETE FROM evaluation');log(con,'HAPUS AHP',str(data['id']))
                elif path=='/api/evaluation':
                    code=cls(data['code']);e=evaluate(con,code)
                    if e['blocked'] or not e['count']:raise ValueError('Perhitungan belum tersedia.')
                    fields={k:str(data.get(k,'')).strip() for k in ['reviewer','decision','notes','evidence']}
                    if not all(fields.values()) or fields['decision'] not in ['Sesuai','Sebagian sesuai','Tidak sesuai']:raise ValueError('Lengkapi evaluasi, alasan dan bukti.')
                    fields['digest']=review.digest(participants(con,code),e['ahp']);fields['at']=now();fields['status_at_review']=e['status'];fields['snapshot']={'count':e['count'],'weights':e['ahp']['weights'],'cr':e['ahp']['cr'],'top':[{'reg':r['nomor_registrasi'],'score':r['score']} for r in e['result']['rows'] if r['rank']==1]};con.execute('INSERT INTO evaluation VALUES(?,?) ON CONFLICT(code) DO UPDATE SET payload=excluded.payload',(code,json.dumps(fields,ensure_ascii=False)));log(con,'EVALUASI KESESUAIAN',code)
                else:return self.reply({'error':'Tidak ditemukan'},404)
            return self.reply({'ok':True})
        except (ValueError,KeyError,TypeError,AttributeError,OverflowError,sqlite3.IntegrityError) as e:return self.reply({'error':str(e)},400)
        except sqlite3.Error:return self.reply({'error':'Database sedang sibuk. Coba kembali.'},503)
    def log_message(self,format,*args):sys.stderr.write('%s\n'%(format%args))

if __name__=='__main__':
    init();port=int(os.environ.get('SPK_PORT','8000'));server=ThreadingHTTPServer(('127.0.0.1',port),Handler);print(f'UPT PTKK SPK v{RELEASE}: http://127.0.0.1:{port}',flush=True)
    if '--open' in sys.argv:webbrowser.open(f'http://127.0.0.1:{port}')
    try:server.serve_forever()
    except KeyboardInterrupt:pass
    finally:server.server_close()
