"""Decision review, reproducible inputs and independent spreadsheet reconciliation."""
import hashlib, json, math, csv, io
from engine import *
from store import *

VERSION='6.0-excel'
TOL=1e-9
COMPARE_FIELDS=['kode_kompetensi','nomor_registrasi','score','rank','cr']+[f'w{i}' for i in range(1,7)]
EVIDENCE={
 'case':'B1–B3: kasus nyata, berbeda dari kelompok lain, sumber dan dasar pemilihan',
 'criteria':'B5: definisi, jenis dan skala kriteria disetujui instruktur',
 'source':'B6: data sumber dan pencocokan identitas dipertanggungjawabkan',
 'report':'F1–F6: laporan lengkap termasuk Excel dan screenshot',
 'interview':'F7: dokumentasi foto dan hasil wawancara',
 'submission':'F8: PDF dengan nama yang diminta dan unggah ILMU',
 'demo':'G: media presentasi terpisah dan kesiapan demonstrasi'}

def initialize(con):
    con.executescript('''CREATE TABLE IF NOT EXISTS evidence(item TEXT PRIMARY KEY,payload TEXT NOT NULL);
    CREATE TABLE IF NOT EXISTS comparison(code TEXT PRIMARY KEY,payload TEXT NOT NULL);
    CREATE TABLE IF NOT EXISTS evaluation_history(id INTEGER PRIMARY KEY AUTOINCREMENT,code TEXT NOT NULL, archived_at TEXT NOT NULL,payload TEXT NOT NULL);
    CREATE TRIGGER IF NOT EXISTS archive_evaluation_delete BEFORE DELETE ON evaluation BEGIN INSERT INTO evaluation_history(code,archived_at,payload) VALUES(OLD.code,datetime('now'),OLD.payload); END;
    CREATE TRIGGER IF NOT EXISTS archive_evaluation_update BEFORE UPDATE ON evaluation BEGIN INSERT INTO evaluation_history(code,archived_at,payload) VALUES(OLD.code,datetime('now'),OLD.payload); END;''')

def digest(ps,a):
    data={'version':VERSION,'participants':sorted(ps,key=lambda p:p['nomor_registrasi']),'matrix':a['matrix'],'weights':a['weights'],'reference_only':a['reference_only'],'respondents':a['respondents'],'criteria':CRITERIA}
    return hashlib.sha256(json.dumps(data,sort_keys=True,ensure_ascii=False,separators=(',',':'),allow_nan=False).encode()).hexdigest()

def get_evidence(con):
    saved={r['item']:json.loads(r['payload']) for r in con.execute('SELECT * FROM evidence')}
    return [{'id':k,'label':v,**saved.get(k,{'reference':'','operator':'','at':None})} for k,v in EVIDENCE.items()]

def save_evidence(con,data):
    key=data['item'];ref=str(data.get('reference','')).strip();operator=str(data.get('operator','')).strip()
    if key not in EVIDENCE:raise ValueError('Butir dokumen tidak dikenal')
    if bool(ref)!=bool(operator) or len(ref)>2000 or len(operator)>150:raise ValueError('Isi rujukan dan nama pemeriksa, atau kosongkan keduanya untuk membatalkan.')
    con.execute('INSERT INTO evidence VALUES(?,?) ON CONFLICT(item) DO UPDATE SET payload=excluded.payload',(key,json.dumps(dict(reference=ref,operator=operator,at=now()),ensure_ascii=False)));log(con,'CATAT BUKTI FP',key)

def batch(ps,w):
    out=[]
    if not ps:return out
    base=saw(ps,w)['rows'];best=base[0]['score'];runner=next((r['score'] for r in base if r['rank']!=1),None)
    for k in range(N):
        for delta in [-20,-10,10,20]:
            try:s=sensitivity(ps,w,k,delta)
            except ValueError as e:
                out.append(dict(k=k,delta=delta,valid=False,error=str(e)));continue
            out.append(dict(k=k,delta=delta,valid=True,weights=s['weights'],changed_count=s['changed_count'],top_stable=s['top_stable'],top5_stable={r['nomor_registrasi'] for r in base if r['rank']<=5}=={r['nomor_registrasi'] for r in s['rows'] if r['rank']<=5},max_shift=max(abs(r['rank_change']) for r in s['rows']),mean_shift=math.fsum(abs(r['rank_change']) for r in s['rows'])/len(ps),top=[r['nomor_registrasi'] for r in s['rows'] if r['rank']==1],base_margin=best-runner if runner is not None else None))
    return out

def review_class(con,code,full=True):
    ps=participants(con,code);a=group_ahp(respondents(con));key=digest(ps,a)
    rec=con.execute('SELECT payload FROM comparison WHERE code=?',(code,)).fetchone(); comp=json.loads(rec[0]) if rec else None
    ev=con.execute('SELECT payload FROM evaluation WHERE code=?',(code,)).fetchone();ev=json.loads(ev[0]) if ev else None
    checks=[dict(label='Minimal 30 alternatif',ok=len(ps)>=30),dict(label='CR penilaian asli individu dan gabungan konsisten',ok=a['ready'] and not a['reference_only']),dict(label='Bobot narasumber: bukti penilaian tercatat',ok=a['approved']),dict(label='Seluruh catatan validasi peserta ditangani',ok=not any(flags(p) for p in ps) and bool(ps)),dict(label='Pembandingan Excel cocok untuk kondisi aktif',ok=bool(comp and comp['digest']==key and comp['passed'])),dict(label='Evaluasi kesesuaian positif dengan bukti',ok=bool(ev and ev.get('digest')==key and ev.get('decision')=='Sesuai'))]
    evidence={x['id']:x for x in get_evidence(con)}
    for k,label in [('case','Sumber masalah dan keunikan kasus dicatat'),('criteria','Definisi, jenis dan skala kriteria dikonfirmasi'),('source','Dasar data sumber dicatat')]:
        checks.append(dict(label=label+' (rujukan operator)',ok=bool(evidence[k]['reference'] and evidence[k]['operator'])))
    result={'code':code,'count':len(ps),'digest':key,'checks':checks,'ready':all(x['ok'] for x in checks),'comparison':comp,'comparison_current':bool(comp and comp['digest']==key),'evaluation':ev,'evaluation_current':bool(ev and ev.get('digest')==key),'batch':[],'profile':[],'source_delta':{},'reference_comparison':None}
    source={p['nomor_registrasi']:p for p in RAW if p['kode_kompetensi']==code};live={p['nomor_registrasi']:p for p in ps}
    result['source_delta']={'added':len(live.keys()-source.keys()),'removed':len(source.keys()-live.keys()),'modified':sum(any(live[k][f]!=float(source[k][f]) for f in NUMERIC) or any(live[k][f]!=source[k][f].strip() for f in ['nama_excel','sekolah_excel']) for k in live.keys()&source.keys())}
    if full and a['ready'] and ps:
        r=saw(ps,a['weights']);rs=r['rows'];reference={x['nomor_registrasi']:x for x in saw(ps,TARGET_WEIGHTS)['rows']};result['reference_comparison']={'changed_count':sum(x['rank']!=reference[x['nomor_registrasi']]['rank'] for x in rs),'top_stable':{x['nomor_registrasi'] for x in rs if x['rank']==1}=={x['nomor_registrasi'] for x in reference.values() if x['rank']==1},'rows':[dict(reg=x['nomor_registrasi'],reference_rank=reference[x['nomor_registrasi']]['rank'],active_rank=x['rank'],reference_score=reference[x['nomor_registrasi']]['score'],active_score=x['score']) for x in rs]};result['batch']=batch(ps,a['weights']);result['profile']=[dict(code=f'C{j+1}',minimum=min(p['x'][j] for p in rs),maximum=max(p['x'][j] for p in rs),unique=len({round(p['x'][j],12) for p in rs}),weight=a['weights'][j],range_y=max(p['y'][j] for p in rs)-min(p['y'][j] for p in rs)) for j in range(N)]
    if full and ps:
        b=saw(ps,TARGET_WEIGHTS)['rows']; a_s=saw(ps,SCENARIO_A)['rows']; aa={r['nomor_registrasi']:r for r in a_s}
        result['policy_comparison']={'rows':[dict(reg=r['nomor_registrasi'],rank_a=aa[r['nomor_registrasi']]['rank'],rank_b=r['rank'],score_a=aa[r['nomor_registrasi']]['score'],score_b=r['score']) for r in b],'changed_count':sum(r['rank']!=aa[r['nomor_registrasi']]['rank'] for r in b),'top_stable':{r['nomor_registrasi'] for r in a_s if r['rank']==1}=={r['nomor_registrasi'] for r in b if r['rank']==1}}
    return result

def compare(con,text,operator):
    if not isinstance(text,str) or not isinstance(operator,str) or not operator.strip() or len(operator)>150:raise ValueError('Nama pemeriksa dan CSV Excel wajib diisi.')
    clean=text.lstrip('\ufeff');first=clean.splitlines()[0] if clean.splitlines() else '';delimiter=';' if first.count(';')>first.count(',') else ','
    rd=csv.DictReader(io.StringIO(clean),delimiter=delimiter);fields=rd.fieldnames or []
    def parse(v,lo,hi,label):
        if delimiter==';':v=v.replace(',','.')
        return number(v,lo,hi,label)
    if len(fields)!=len(set(fields)) or not set(COMPARE_FIELDS).issubset(fields):raise ValueError('Header CSV wajib: '+', '.join(COMPARE_FIELDS))
    a=group_ahp(respondents(con));
    if not a['ready']:raise ValueError('CR tidak konsisten; perbandingan diblokir.')
    groups={};seen=set()
    for row in rd:
        if None in row or any(v is None for v in row.values()):raise ValueError('Jumlah kolom CSV tidak sesuai.')
        code=row['kode_kompetensi'];reg=row['nomor_registrasi'];key=(code,reg)
        if code not in CLASSES or key in seen:raise ValueError('Kode tidak dikenal atau registrasi ganda.')
        seen.add(key);rank=parse(row['rank'],1,100000,'rank');
        if rank!=int(rank):raise ValueError('Rank harus bilangan bulat.')
        groups.setdefault(code,{})[reg]=[parse(row['score'],0,1+TOL,'score'),int(rank),parse(row['cr'],0,100,'CR')]+[parse(row[f'w{i}'],0,1,'bobot') for i in range(1,7)]
    if not groups:raise ValueError('Tidak ada baris pembanding.')
    result=[]
    for code,values in groups.items():
        ps=participants(con,code);expected={p['nomor_registrasi']:p for p in saw(ps,a['weights'])['rows']};missing=sorted(expected.keys()-values.keys());extra=sorted(values.keys()-expected.keys());errors=[];maxdiff=0.
        for reg in sorted(values.keys()&expected.keys()):
            v=values[reg];e=expected[reg];diff=abs(v[0]-e['score']);maxdiff=max(maxdiff,diff)
            if diff>TOL or v[1]!=e['rank'] or abs(v[2]-a['cr'])>TOL or any(abs(v[3+j]-a['weights'][j])>TOL for j in range(N)):errors.append(reg)
        report=dict(code=code,digest=digest(ps,a),operator=operator.strip(),at=now(),passed=bool(expected) and not(missing or extra or errors),expected=len(expected),received=len(values),missing=missing,extra=extra,mismatch=errors,max_abs_score_difference=maxdiff,tolerance=TOL)
        con.execute('INSERT INTO comparison VALUES(?,?) ON CONFLICT(code) DO UPDATE SET payload=excluded.payload',(code,json.dumps(report,ensure_ascii=False)));result.append(report)
    log(con,'BANDING EXCEL',json.dumps([{'code':x['code'],'passed':x['passed']} for x in result]));return result
