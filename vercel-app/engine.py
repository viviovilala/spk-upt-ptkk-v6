"""Pure, deterministic AHP and SAW. All numeric computations use full precision."""
import math
from fractions import Fraction
CR_LIMIT=0.10
N=6
RI=1.24
CRITERIA=[('C1','Peningkatan Hasil Belajar','MAX(0, post-test − pre-test)','0–100 (delta asli −100 sampai 100)'),('C2','Prosedur Kerja','Rata-rata persiapan, langkah, keselamatan','0–5'),('C3','Tanggung Jawab','Nilai asli','0–5'),('C4','Disiplin','Nilai asli','0–5'),('C5','Kreativitas','Nilai asli','0–5'),('C6','Kompetensi Keterampilan','Rata-rata 5 komponen skill (total / 5)','0–14 (total 0–70)')]
PAIRS=[(i,j) for i in range(N) for j in range(i+1,N)]
TARGET_WEIGHTS=[0.20,0.12,0.04,0.04,0.04,0.56]
SCENARIO_A=[0.20,0.06,0.06,0.06,0.06,0.56]
# Reference matrix is a mathematical reconstruction, not elicited Saaty judgments.
REFERENCE_MATRIX=[[wi/wj for wj in TARGET_WEIGHTS] for wi in TARGET_WEIGHTS]
PROPOSAL=[str(Fraction(str(TARGET_WEIGHTS[i]))/Fraction(str(TARGET_WEIGHTS[j]))) for i,j in PAIRS]
SCALE=['1/9','1/8','1/7','1/6','1/5','1/4','1/3','1/2','1','2','3','4','5','6','7','8','9']
ATTITUDE=['persiapan_kerja','langkah_kerja','keselamatan_kerja','tanggung_jawab','disiplin','kreativitas']
SKILLS=[f'skill_{i}' for i in range(1,6)]
NUMERIC=['pre_test','post_test']+ATTITUDE+SKILLS

def number(v,lo,hi,label):
    if isinstance(v,bool) or v is None or str(v).strip()=='': raise ValueError(f'{label}: wajib diisi')
    try: x=float(v)
    except (TypeError,ValueError): raise ValueError(f'{label}: bukan angka')
    if not math.isfinite(x) or not lo<=x<=hi: raise ValueError(f'{label}: harus {lo}–{hi}')
    return x

def pair_matrix(values):
    if not isinstance(values,list) or len(values)!=15: raise ValueError('Wajib 15 perbandingan.')
    a=[[1.0]*N for _ in range(N)]
    for (i,j),v in zip(PAIRS,values):
        try: v=str(v).strip(); x=float(Fraction(v))
        except (ValueError,ZeroDivisionError,OverflowError): raise ValueError('Skala AHP tidak sah.')
        if v not in SCALE: raise ValueError('Gunakan skala Saaty 1/9 sampai 9.')
        a[i][j]=x; a[j][i]=1/x
    return a

def ahp(a):
    sums=[math.fsum(row[j] for row in a) for j in range(N)]
    norm=[[a[i][j]/sums[j] for j in range(N)] for i in range(N)]
    w=[math.fsum(r)/N for r in norm]
    weighted=[[a[i][j]*w[j] for j in range(N)] for i in range(N)]
    ws=[math.fsum(r) for r in weighted]; cv=[ws[i]/w[i] for i in range(N)]
    lam=math.fsum(cv)/N; ci=max(0.0,(lam-N)/(N-1)); cr=ci/RI
    return dict(matrix=a,column_sums=sums,normalized=norm,weights=w,weighted=weighted,weighted_sum=ws,consistency_vector=cv,lambda_max=lam,ci=ci,ri=RI,cr=cr,consistent=cr<=CR_LIMIT+1e-12)

def group_ahp(respondents):
    if not respondents:
        result=ahp(REFERENCE_MATRIX); result.update(weights=TARGET_WEIGHTS.copy(),mode='Bobot acuan UPT — 20/12/4/4/4/56%',respondents=[],ready=True,approved=False,reference_only=True,target_weights=TARGET_WEIGHTS.copy());return result
    individual=[]; matrices=[]
    for r in respondents:
        a=pair_matrix(r['values']); result=ahp(a); matrices.append(a);individual.append({**r,'cr':result['cr'],'consistent':result['consistent']})
    m=[[math.exp(math.fsum(math.log(a[i][j]) for a in matrices)/len(matrices)) for j in range(N)] for i in range(N)]
    result=ahp(m);ready=result['consistent'] and all(x['consistent'] for x in individual)
    approved=ready and all(r['approved'] and r['evidence'].strip() for r in respondents)
    result.update(mode='Bobot hasil AHP narasumber',respondents=individual,ready=ready,approved=approved,reference_only=False,target_weights=TARGET_WEIGHTS.copy())
    return result

def derive(p):
    gain=p['post_test']-p['pre_test']; skill=math.fsum(p[x] for x in SKILLS); total=math.fsum(p[x] for x in ATTITUDE)+skill
    return dict(kenaikan_nilai=gain,total_skill=skill,total_praktik_excel=total,criteria=[max(0.0,gain),math.fsum(p[x] for x in ATTITUDE[:3])/3,p['tanggung_jawab'],p['disiplin'],p['kreativitas'],skill/5])

def saw(participants,w):
    if not participants: return dict(rows=[],maxima=[0]*N,constant=[])
    if len(w)!=N or any(not math.isfinite(v) or v<0 for v in w) or abs(math.fsum(w)-1)>1e-9: raise ValueError('Bobot harus nonnegatif dan total 1.')
    x=[derive(p)['criteria'] for p in participants]; maxima=[max(r[j] for r in x) for j in range(N)]
    const=[f'C{j+1}' for j in range(N) if max(r[j] for r in x)-min(r[j] for r in x)<1e-12]
    rows=[]
    for p,v in zip(participants,x):
        # If all values are zero, the criterion has no discrimination and contributes zero.
        norm=[v[j]/maxima[j] if maxima[j]>0 else 0 for j in range(N)];weighted=[w[j]*norm[j] for j in range(N)];score=math.fsum(weighted)
        rows.append(dict(nomor_registrasi=p['nomor_registrasi'],nama_excel=p['nama_excel'],sekolah_excel=p['sekolah_excel'],x=v,r=norm,y=weighted,score=score,score_key=round(score,12),status_identitas=p['status_identitas'],verifikasi_pre=p['verifikasi_pre'],verifikasi_post=p['verifikasi_post']))
    rows.sort(key=lambda p:(-p['score_key'],p['nomor_registrasi']))
    for i,p in enumerate(rows): p['rank']=i+1 if i==0 or p['score_key']!=rows[i-1]['score_key'] else rows[i-1]['rank']
    return dict(rows=rows,maxima=maxima,constant=const)

def redistribute(w,k,delta):
    if not isinstance(k,int) or not 0<=k<N: raise ValueError('Kriteria tidak valid')
    delta=number(delta,-90,100,'Perubahan bobot (%)')/100
    new=w[k]*(1+delta)
    if not 0<=new<1 or w[k]>=1: raise ValueError('Perubahan menghasilkan bobot di luar rentang.')
    out=[w[j]*(1-new)/(1-w[k]) if j!=k else new for j in range(N)]
    return out

def sensitivity(participants,w,k,delta):
    nw=redistribute(w,k,delta); base=saw(participants,w)['rows']; changed=saw(participants,nw)['rows']; old={r['nomor_registrasi']:r for r in base}
    rows=[{**r,'old_rank':old[r['nomor_registrasi']]['rank'],'old_score':old[r['nomor_registrasi']]['score'],'rank_change':old[r['nomor_registrasi']]['rank']-r['rank']} for r in changed]
    return dict(weights=nw,rows=rows,changed_count=sum(r['rank_change']!=0 for r in rows),top_stable={r['nomor_registrasi'] for r in base if r['rank']==1}=={r['nomor_registrasi'] for r in changed if r['rank']==1})
