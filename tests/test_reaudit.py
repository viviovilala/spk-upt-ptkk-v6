"""Independent rational arithmetic audit of the delivered source data and UI release."""
import csv, json, math, sys, unittest
from fractions import Fraction as F
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
import engine, store, app

class Reaudit(unittest.TestCase):
    def test_exact_baseline_and_sensitivity(self):
        with (ROOT/'data/master.csv').open(encoding='utf-8-sig',newline='') as f:
            source=list(csv.DictReader(f))
        w=list(map(F,['.20','.12','.04','.04','.04','.56']))
        self.assertEqual(sum(w),1)
        maxdiff=0.; total=0; scenarios=0
        for code in ['PLC','TPTU','FTGR','VDGR','TOTO']:
            raw=[p for p in source if p['kode_kompetensi']==code]
            self.assertEqual(len(raw),30)
            ps=[store.validate(p,source=True) for p in raw]
            # Independent raw-to-criterion conversion, no engine.derive or precomputed C fields.
            vals={}
            for p in raw:
                n=lambda k:F(p[k]); reg=p['nomor_registrasi']
                a=[n(k) for k in ['persiapan_kerja','langkah_kerja','keselamatan_kerja','tanggung_jawab','disiplin','kreativitas']]
                skills=[n(f'skill_{j}') for j in range(1,6)]
                vals[reg]=[max(F(0),n('post_test')-n('pre_test')),sum(a[:3])/3,a[3],a[4],a[5],sum(skills)/5]
            mx=[max(r[j] for r in vals.values()) for j in range(6)]
            normalized={reg:[x/m if m else F(0) for x,m in zip(v,mx)] for reg,v in vals.items()}
            def expected(weights):
                scores={reg:sum(x*y for x,y in zip(v,weights)) for reg,v in normalized.items()}
                keys={reg:round(v,12) for reg,v in scores.items()}
                return scores,{reg:1+sum(other>v for other in keys.values()) for reg,v in keys.items()}
            scores,ranks=expected(w)
            result=engine.saw(ps,list(map(float,w)))
            for r in result['rows']:
                reg=r['nomor_registrasi']; diff=abs(float(scores[reg])-r['score']);maxdiff=max(maxdiff,diff)
                self.assertLess(diff,1e-12);self.assertEqual(ranks[reg],r['rank'])
                for key,exact in [('x',vals[reg]),('r',normalized[reg]),('y',[a*b for a,b in zip(normalized[reg],w)])]:
                    for actual,ex in zip(r[key],exact):self.assertAlmostEqual(actual,float(ex),places=12)
                total+=1
            for k in range(6):
                for d in [-20,-10,10,20]:
                    nw=w[k]*(1+F(d,100)); weights=[nw if j==k else v*(1-nw)/(1-w[k]) for j,v in enumerate(w)]
                    self.assertEqual(sum(weights),1)
                    sc,rk=expected(weights); res=engine.sensitivity(ps,list(map(float,w)),k,d)
                    for r in res['rows']:
                        reg=r['nomor_registrasi'];self.assertAlmostEqual(r['score'],float(sc[reg]),places=12);self.assertEqual(r['rank'],rk[reg]);self.assertEqual(r['rank_change'],ranks[reg]-rk[reg])
                    scenarios+=1
        self.assertEqual(total,150);self.assertEqual(scenarios,120)
        print(f'INDEPENDENT FRACTION AUDIT: {total} baseline scores/ranks; {scenarios} scenarios x 30 rows; max absolute baseline difference {maxdiff:.17g}',flush=True)
    def test_release_and_neutral_labels(self):
        self.assertEqual(app.RELEASE,'6.0')
        a=engine.group_ahp([]); self.assertEqual(a['weights'],[.2,.12,.04,.04,.04,.56]);self.assertTrue(a['reference_only']);self.assertFalse(a['approved'])
        b=engine.group_ahp([{'values':['1']*15,'approved':False,'evidence':'','name':'TEST'}]);self.assertTrue(b['ready']);self.assertFalse(b['approved']);self.assertEqual(b['mode'],'Bobot hasil AHP narasumber')
        for name in ['static/app.js','engine.py','app.py','review.py']:
            content=(ROOT/name).read_text(encoding='utf-8').lower();self.assertNotIn('belum disahkan',content);self.assertNotIn('pengesahan hanya berdasarkan bukti',content)
        self.assertIn('Versi 6.0',(ROOT/'static/index.html').read_text(encoding='utf-8'))
    def test_reference_ahp_reconstruction(self):
        a=engine.group_ahp([])
        self.assertAlmostEqual(sum(a['weights']),1,places=14)
        self.assertAlmostEqual(a['lambda_max'],6,places=14);self.assertAlmostEqual(a['cr'],0,places=14)
        self.assertGreater(max(max(r) for r in a['matrix']),9)
        with self.assertRaises(ValueError):engine.pair_matrix(engine.PROPOSAL)
        # Independent, exact Saaty-consistent positive matrix within allowed scale.
        expected=[F(2,7)]+[F(1,7)]*5
        matrix=[[float(i/j) for j in expected] for i in expected]
        result=engine.ahp(matrix)
        for x,y in zip(result['weights'],expected):self.assertAlmostEqual(x,float(y),places=14)
        self.assertAlmostEqual(result['cr'],0,places=14)
