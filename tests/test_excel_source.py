"""Check uploaded Excel source, not just previous CSV or output caches."""
import unittest,csv,zipfile,xml.etree.ElementTree as E,math
from pathlib import Path
from decimal import Decimal
import store,engine
ROOT=Path(__file__).resolve().parents[1]
class ExcelSourceTest(unittest.TestCase):
    def test_exact_source_and_plc_saved_scores(self):
        n={'m':'http://schemas.openxmlformats.org/spreadsheetml/2006/main'}
        with zipfile.ZipFile(ROOT/'data/referensi/Penentuan Peserta Terbaik.xlsx') as z:
            ss=[''.join(x.itertext()) for x in E.fromstring(z.read('xl/sharedStrings.xml')).findall('m:si',n)]
            def sheet(i):
                rows={}
                for r in E.fromstring(z.read(f'xl/worksheets/sheet{i}.xml')).findall('m:sheetData/m:row',n):
                    d={}
                    for c in r:
                        v=c.findtext('m:v',None,n)
                        if v is not None and c.get('t')=='s':v=ss[int(v)]
                        d[''.join(x for x in c.get('r') if x.isalpha())]=v
                    rows[int(r.get('r'))]=d
                return rows
            raw={p['nomor_registrasi']:p for p in store.RAW};count=0;plc=[]
            for i,code in [(4,'TOTO'),(5,'TPTU'),(6,'VDGR'),(7,'FTGR'),(8,'PLC')]:
                for r in sheet(i).values():
                    if (r.get('A') or '').endswith('-10-2026'):
                        p=raw[r['A']];self.assertEqual(p['kode_kompetensi'],code)
                        self.assertEqual(p['nama_excel'].strip().casefold(),r['B'].strip().casefold())
                        for k,col in zip(engine.NUMERIC,'CDEFGHIJKLMNO'):self.assertEqual(Decimal(p[k]),Decimal(r[col]));count+=1
                        if code=='PLC':plc.append(r['A'])
            self.assertEqual(count,1950);self.assertEqual(len(raw),150);self.assertEqual(len(set(plc)),30)
            w=sheet(1);self.assertEqual([float(w[i]['D']) for i in range(7,13)],engine.TARGET_WEIGHTS)
            result={r['nomor_registrasi']:r for r in engine.saw([store.validate(raw[k],True) for k in plc],engine.TARGET_WEIGHTS)['rows']}
            source_saw=sheet(3)
            for i,k in enumerate(plc):
                r=result[k]
                for col,j in zip('CDEFGH',range(6)):
                    self.assertAlmostEqual(float(w[i+17][col]),r['x'][j],places=9)
                    self.assertAlmostEqual(float(source_saw[i+8][col]),r['r'][j],places=9)
                    self.assertAlmostEqual(float(source_saw[i+42][col]),r['y'][j],places=9)
                self.assertAlmostEqual(float(source_saw[i+42]['I']),r['score'],places=9)
            # Sorted cached scores and mapping by alternative index; tie order can differ.
            seen=set();prior=math.inf
            for i in range(76,106):
                k=plc[int(source_saw[i]['A'][1:])-1];self.assertNotIn(k,seen);seen.add(k)
                score=float(source_saw[i]['C']);self.assertLessEqual(score,prior+1e-9);prior=score
                self.assertAlmostEqual(score,result[k]['score'],places=9)
            self.assertEqual(seen,set(plc))
            a=sheet(2);ref=engine.group_ahp([])
            for i in range(6):
                self.assertAlmostEqual(float(a[19+i]['I']),ref['weights'][i],places=9)
                for j,col in enumerate('CDEFGH'):
                    self.assertAlmostEqual(float(a[8+i][col]),ref['matrix'][i][j],places=8)
                    self.assertAlmostEqual(float(a[19+i][col]),ref['normalized'][i][j],places=9)
            print('EXCEL SOURCE: 150 identities, 1950 numeric inputs exact; 30 PLC cached X/R/Y/Vi and sorted alternatives match to displayed precision; AHP ratio matrix and weights match.')

    def test_comparison_workbook_all_classes(self):
        n={'m':'http://schemas.openxmlformats.org/spreadsheetml/2006/main'}
        with zipfile.ZipFile(ROOT/'data/Perhitungan_AHP_SAW_150.xlsx') as z:
            shared=[''.join(x.itertext()) for x in E.fromstring(z.read('xl/sharedStrings.xml')).findall('m:si',n)]
            def sheet(i):
                root=E.fromstring(z.read(f'xl/worksheets/sheet{i}.xml'))
                self.assertFalse([c for c in root.findall('.//m:c',n) if c.get('t')=='e'])
                return {c.get('r'):c for c in root.findall('.//m:c',n)}
            def val(s,key):return float(s[key].findtext('m:v',None,n))
            count=0
            for i,code in enumerate(['PLC','TPTU','FTGR','VDGR','TOTO'],4):
                s=sheet(i);raw=[p for p in store.RAW if p['kode_kompetensi']==code];ps=[store.validate(p,True) for p in raw];result=engine.saw(ps,engine.TARGET_WEIGHTS);by={r['nomor_registrasi']:r for r in result['rows']}
                # The workbook's inline registration cells identify rows; never compare by name.
                for k in range(5,35):
                    cell=s[f'A{k}'];reg=shared[int(cell.findtext('m:v',None,n))] if cell.get('t')=='s' else ''.join(cell.find('m:is',n).itertext()) if cell.get('t')=='inlineStr' else cell.findtext('m:v',None,n);r=by[reg]
                    for key,cols in [('x',['T','U','V','W','X','Y']),('r',['Z','AA','AB','AC','AD','AE']),('y',['AF','AG','AH','AI','AJ','AK'])]:
                        for col,x in zip(cols,r[key]):
                            self.assertIsNotNone(s[f'{col}{k}'].find('m:f',n));self.assertAlmostEqual(val(s,f'{col}{k}'),x,places=12)
                    self.assertAlmostEqual(val(s,f'AL{k}'),r['score'],places=12);self.assertEqual(val(s,f'AN{k}'),r['rank']);count+=1
            self.assertEqual(count,150)
