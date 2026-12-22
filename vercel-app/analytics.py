"""Read-only explainable decision support. All calculations reuse engine.py."""
import math
from engine import NUMERIC, ATTITUDE, SKILLS, CRITERIA, derive, saw, sensitivity, number

def details(ps,w,reg):
    p=next((p for p in ps if p['nomor_registrasi']==reg),None)
    if p is None: raise ValueError('Peserta tidak ditemukan pada kompetensi aktif.')
    result=saw(ps,w); row=next(r for r in result['rows'] if r['nomor_registrasi']==reg)
    leaders=[r for r in result['rows'] if r['rank']==1]
    comparison=leaders[0] if row['rank']!=1 else next((r for r in result['rows'] if r['rank']>1),None)
    return {'participant':{**p,**derive(p)},'row':row,'maxima':result['maxima'],'weights':w,'constant':result['constant'],'count':len(ps),'comparison':comparison,'contribution_max':max(range(6),key=lambda i:row['y'][i])}

def compare_people(ps,w,a,b):
    result=saw(ps,w);by={r['nomor_registrasi']:r for r in result['rows']}
    if a not in by or b not in by:raise ValueError('Pilih dua peserta pada kompetensi yang sama.')
    x,y=by[a],by[b]
    return {'a':x,'b':y,'delta_y':[i-j for i,j in zip(x['y'],y['y'])],'delta_score':x['score']-y['score'],'constant':result['constant']}

def changes(base,changed,w):
    old={r['nomor_registrasi']:r for r in base['rows']}
    rows=[{**r,'old_rank':old[r['nomor_registrasi']]['rank'],'old_score':old[r['nomor_registrasi']]['score'],'rank_change':old[r['nomor_registrasi']]['rank']-r['rank'],'score_change':r['score']-old[r['nomor_registrasi']]['score']} for r in changed['rows']]
    top=lambda rs,n:{r['nomor_registrasi'] for r in rs if r['rank']<=n}
    return {'rows':rows,'weights':w,'maxima_before':base['maxima'],'maxima_after':changed['maxima'],'up':sum(r['rank_change']>0 for r in rows),'down':sum(r['rank_change']<0 for r in rows),'same':sum(r['rank_change']==0 for r in rows),'max_shift':max((abs(r['rank_change']) for r in rows),default=0),'top_stable':top(base['rows'],1)==top(rows,1),'top5_stable':top(base['rows'],5)==top(rows,5),'top_before':sorted(top(base['rows'],1)),'top_after':sorted(top(rows,1))}

def whatif(ps,w,reg,field,value,maxima):
    if field not in NUMERIC:raise ValueError('Komponen penilaian tidak sah.')
    p=next((p for p in ps if p['nomor_registrasi']==reg),None)
    if p is None:raise ValueError('Peserta tidak ditemukan pada kompetensi aktif.')
    hi=100 if field in ('pre_test','post_test') else 5 if field in ATTITUDE else maxima[SKILLS.index(field)]
    value=number(value,0,hi,field)
    modified=[{**r,field:value} if r['nomor_registrasi']==reg else r.copy() for r in ps]
    return {**changes(saw(ps,w),saw(modified,w),w),'reg':reg,'field':field,'before':p[field],'after':value,'simulation':True}
