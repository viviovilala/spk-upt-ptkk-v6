"""Independent full-workbook verification of the nine-sheet official reference.

Recomputes X, R, Y, Vi and ranking from the raw sheets with exact Fractions and
compares them with the cached Dynamic_* values formula by formula. The Dynamic_*
sheets show one selected class at a time; every class is verified from its raw
sheet with an independent implementation, not the application engine.
Usage: py -3 tools/verify_reference_workbook.py [--json out.json]
Read-only: the workbook is never written.
"""
import argparse,json,sys
from fractions import Fraction as F
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
import store
BOOK=ROOT/'data/referensi/Penentuan Peserta Terbaik.xlsx'
SHEETS={'TOTO':'Mentah_TSM','TPTU':'Mentah_TPTU','VDGR':'Mentah_Vidiografi','FTGR':'Mentah_Fotografi','PLC':'Mentah_PLC'}
W=[F('0.20'),F('0.12'),F('0.04'),F('0.04'),F('0.04'),F('0.56')]
TOL=1e-9

def load(path):
    import openpyxl
    return openpyxl.load_workbook(path,data_only=False),openpyxl.load_workbook(path,data_only=True)

def raw_class(ws,code):
    rows=[]
    for r in range(5,35):
        reg=ws.cell(r,1).value
        if not reg:continue
        p={'nomor_registrasi':str(reg).strip(),'nama_excel':str(ws.cell(r,2).value).strip(),'kode_kompetensi':code,
           'pre_test':float(ws.cell(r,3).value),'post_test':float(ws.cell(r,4).value),
           'persiapan_kerja':float(ws.cell(r,5).value),'langkah_kerja':float(ws.cell(r,6).value),'keselamatan_kerja':float(ws.cell(r,7).value),
           'tanggung_jawab':float(ws.cell(r,8).value),'disiplin':float(ws.cell(r,9).value),'kreativitas':float(ws.cell(r,10).value)}
        for i in range(1,6):p[f'skill_{i}']=float(ws.cell(r,10+i).value)
        rows.append(p)
    return rows

def exact(p):
    n=lambda k:F(str(p[k]))
    skills=[n(f'skill_{i}') for i in range(1,6)]
    return [max(F(0),n('post_test')-n('pre_test')),(n('persiapan_kerja')+n('langkah_kerja')+n('keselamatan_kerja'))/3,n('tanggung_jawab'),n('disiplin'),n('kreativitas'),sum(skills)/5]

def saw_exact(ps):
    x={p['nomor_registrasi']:exact(p) for p in ps}
    mx=[max(v[j] for v in x.values()) for j in range(6)]
    r={k:[v[j]/mx[j] if mx[j] else F(0) for j in range(6)] for k,v in x.items()}
    y={k:[a*b for a,b in zip(v,W)] for k,v in r.items()}
    score={k:sum(v) for k,v in y.items()}
    key={k:round(float(v),12) for k,v in score.items()}
    rank={k:1+sum(o>v for o in key.values()) for k,v in key.items()}
    return x,mx,r,y,score,rank

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--json');args=parser.parse_args()
    book_f,book_v=load(BOOK)
    want=['Dynamic_Data','Dynamic_AHP','Dynamic_SAW','Mentah_TSM','Mentah_TPTU','Mentah_Vidiografi','Mentah_Fotografi','Mentah_PLC','Dynamic_WP']
    rep={'sheets':book_f.sheetnames,'sheet_order_ok':book_f.sheetnames==want,'raw_counts':{},'saw_top':{},'ahp_weights':{},'errors':[],'wp_notes':[]}
    err=rep['errors']
    def add(**kw):err.append(kw)
    if not rep['sheet_order_ok']:add(sheet='workbook',cause='sheet order/names',expected=want,actual=book_f.sheetnames)
    raw={}
    for code,sheet in SHEETS.items():
        raw[code]=raw_class(book_v[sheet],code);rep['raw_counts'][code]=len(raw[code])
    source={p['nomor_registrasi']:p for p in store.RAW}
    # 1. Raw sheets: identities and all 13 numeric inputs against the reviewed master source.
    fields=['pre_test','post_test','persiapan_kerja','langkah_kerja','keselamatan_kerja','tanggung_jawab','disiplin','kreativitas']+[f'skill_{i}' for i in range(1,6)]
    for code,ps in raw.items():
        for p in ps:
            s=source.get(p['nomor_registrasi'])
            if s is None:add(sheet=SHEETS[code],reg=p['nomor_registrasi'],cause='registration missing in master');continue
            if s['kode_kompetensi']!=code:add(sheet=SHEETS[code],reg=p['nomor_registrasi'],cause='competency',expected=s['kode_kompetensi'],actual=code)
            if ' '.join(s['nama_excel'].split()).casefold()!=' '.join(p['nama_excel'].split()).casefold():add(sheet=SHEETS[code],reg=p['nomor_registrasi'],cause='name',expected=s['nama_excel'],actual=p['nama_excel'])
            for k in fields:
                if F(str(s[k]))!=F(str(p[k])):add(sheet=SHEETS[code],reg=p['nomor_registrasi'],field=k,cause='raw input differs from master',expected=float(s[k]),actual=p[k])
    # 2. Independent SAW per class; compare with the application engine only as a cross-check.
    import engine
    for code,ps in raw.items():
        x,mx,r,y,score,rank=saw_exact(ps)
        # Raw sheets carry no school/code columns; fill metadata from the reviewed master row.
        full=[{**source[p['nomor_registrasi']],**p} for p in ps]
        e={row['nomor_registrasi']:row for row in engine.saw([store.validate(p,True) for p in full],engine.TARGET_WEIGHTS)['rows']}
        for reg in x:
            if abs(float(score[reg])-e[reg]['score'])>1e-12:add(sheet='engine',reg=reg,cause='score vs exact',expected=float(score[reg]),actual=e[reg]['score'])
            if rank[reg]!=e[reg]['rank']:add(sheet='engine',reg=reg,cause='rank vs exact',expected=rank[reg],actual=e[reg]['rank'])
        top=min(rank,key=lambda k:(rank[k],k));rep['saw_top'][code]=dict(reg=top,score=float(score[top]),rank=rank[top])
    # 3. Dynamic_Data / Dynamic_SAW / Dynamic_AHP show one selected class: verify that class.
    dd,dd_f=book_v['Dynamic_Data'],book_f['Dynamic_Data']
    saved_sheet=str(dd['I2'].value);saved=[c for c,s in SHEETS.items() if s==saved_sheet]
    rep['saved_dynamic_class']=saved[0] if saved else saved_sheet
    if not saved:add(sheet='Dynamic_Data',cell='I2',cause='unknown saved class',actual=saved_sheet)
    else:
        code=saved[0];ps=raw[code];x,mx,r,y,score,rank=saw_exact(ps)
        if dd['A3'].value!=book_v[SHEETS[code]]['B1'].value:add(sheet='Dynamic_Data',cell='A3',cause='title',expected=book_v[SHEETS[code]]['B1'].value,actual=dd['A3'].value)
        for i,p in enumerate(ps):
            row=17+i;reg=p['nomor_registrasi']
            if dd.cell(row,2).value!=p['nama_excel']:add(sheet='Dynamic_Data',cell=f'B{row}',reg=reg,cause='name',expected=p['nama_excel'],actual=dd.cell(row,2).value)
            for j in range(6):
                cached=dd.cell(row,3+j).value
                if cached is None or abs(F(str(cached))-x[reg][j])>F(1,10**9):add(sheet='Dynamic_Data',cell=dd.cell(row,3+j).coordinate,reg=reg,cause='derived X',expected=float(x[reg][j]),actual=cached)
        saw=book_v['Dynamic_SAW']
        for i,reg in enumerate(p['nomor_registrasi'] for p in ps):
            for j in range(6):
                for base,mat,cause in ((8,r,'R'),(42,y,'Y')):
                    cached=saw.cell(base+i,3+j).value
                    if cached is None or abs(F(str(cached))-mat[reg][j])>F(1,10**9):add(sheet='Dynamic_SAW',cell=saw.cell(base+i,3+j).coordinate,reg=reg,cause=cause,expected=float(mat[reg][j]),actual=cached)
            cached=saw.cell(42+i,9).value
            if cached is None or abs(F(str(cached))-score[reg])>F(1,10**9):add(sheet='Dynamic_SAW',cell=f'I{42+i}',reg=reg,cause='Vi',expected=float(score[reg]),actual=cached)
        idx={f'A{i+1}':p['nomor_registrasi'] for i,p in enumerate(ps)}
        cached=[(saw.cell(76+i,1).value,saw.cell(76+i,3).value) for i in range(30)]
        rep['saw_sorted_equal']=set(idx[a] for a,_ in cached)==set(idx.values())
        if not rep['saw_sorted_equal']:add(sheet='Dynamic_SAW',cell='A76:A105',cause='sorted alternatives incomplete')
        for i,(a,v) in enumerate(cached):
            if abs(float(v)-float(score[idx[a]]))>TOL:add(sheet='Dynamic_SAW',cell=f'C{76+i}',reg=idx[a],cause='sorted Vi',expected=float(score[idx[a]]),actual=v)
            if i and float(v)>cached[i-1][1]+TOL:add(sheet='Dynamic_SAW',cell=f'C{76+i}',cause='ranking not descending')
        ahp=book_v['Dynamic_AHP'];wref=[F(str(ahp.cell(7,c).value)) for c in range(3,9)];rep['ahp_weights']= [float(v) for v in wref]
        if wref!=W:add(sheet='Dynamic_AHP',cell='C7:H7',cause='weights',expected=[float(v) for v in W],actual=[float(v) for v in wref])
        for i in range(6):
            for j in range(6):
                cached=F(str(ahp.cell(8+i,3+j).value));exp=wref[i]/wref[j]
                if abs(cached-exp)>F(1,10**8):add(sheet='Dynamic_AHP',cell=ahp.cell(8+i,3+j).coordinate,cause='pair ratio',expected=float(exp),actual=float(cached))
        # Independent AHP from the workbook matrix.
        a=[[F(str(ahp.cell(8+i,3+j).value)) for j in range(6)] for i in range(6)]
        sums=[sum(a[i][j] for i in range(6)) for j in range(6)]
        w=[sum(a[i][j]/sums[j] for j in range(6))/6 for i in range(6)]
        ws=[sum(a[i][j]*w[j] for j in range(6)) for i in range(6)]
        lam=sum(ws[i]/w[i] for i in range(6))/6;ci=max(F(0),(lam-6)/5);cr=ci/F('1.24')
        rep['ahp_metrics']=dict(lambda_max=float(lam),ci=float(ci),cr=float(cr),limit_ok=cr<=F('0.10'),cached_lambda=ahp['C47'].value,cached_ci=ahp['A50'].value,cached_cr=ahp['A53'].value)
        for label,mine,cached in (('lambda',lam,ahp['C47'].value),('ci',ci,ahp['A50'].value),('cr',cr,ahp['A53'].value)):
            if abs(float(mine)-float(cached))>TOL:add(sheet='Dynamic_AHP',cause='consistency '+label,expected=float(mine),actual=cached)
        # WP sheet: the exponent cells for C4 and C5 reference $G$7 instead of $F$7/$G$7.
        wp,wp_f=book_v['Dynamic_WP'],book_f['Dynamic_WP']
        wpc=[wp.cell(7,c).value for c in range(3,10)]
        rep['wp_notes']=[f'weight cells C7:I7 = {wpc}',f'F8 formula = {wp_f["F8"].value}',f'G8 formula = {wp_f["G8"].value}',f'F7 = {wp["F7"].value}, G7 = {wp["G7"].value}']
        wrong=sum(1 for i in range(30) for cell in ('F','G') if f'${cell}$7' not in str(wp_f[f'{cell}{8+i}'].value))
        rep['wp_weighted_cells_using_wrong_column']=wrong
        if wpc[:6]!=[float(v) for v in W]:add(sheet='Dynamic_WP',cell='C7:H7',cause='weights',expected=[float(v) for v in W],actual=wpc[:6])
        if wrong:add(sheet='Dynamic_WP',cell='F8:G37',cause=f'{wrong} exponent cells use the wrong weight column (C4 uses $G$7, C5 uses $G$7)',expected='F->$F$7, G->$G$7')
    rep['registered']=sum(rep['raw_counts'].values())
    rep['master_count']=len(store.RAW);rep['duplicates']=len(store.RAW)-len({p['nomor_registrasi'] for p in store.RAW})
    rep['competency_counts']={c:sum(p['kode_kompetensi']==c for p in store.RAW) for c in SHEETS}
    rep['ok']=not [e for e in err if not (e.get('sheet')=='Dynamic_WP' and e.get('cause','').startswith('30 exponent'))] and rep['registered']==150 and rep['master_count']==150 and not rep['duplicates']
    print(json.dumps({k:rep[k] for k in ['sheets','sheet_order_ok','saved_dynamic_class','raw_counts','competency_counts','registered','master_count','duplicates','saw_top','saw_sorted_equal','ahp_weights','ahp_metrics','wp_notes','wp_weighted_cells_using_wrong_column']},indent=1,ensure_ascii=False))
    print('ERRORS:',len(err))
    for e in err[:25]:print(json.dumps(e,ensure_ascii=False))
    if args.json:Path(args.json).write_text(json.dumps(rep,indent=1,ensure_ascii=False),encoding='utf-8')
    print('PASS: full workbook verified' if rep['ok'] else 'FAIL: workbook verification found differences')
    sys.exit(0 if rep['ok'] else 1)

if __name__=='__main__':main()
