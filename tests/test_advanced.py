import unittest,tempfile,threading,os,sys,json,io,csv,urllib.request,urllib.error,zipfile,xml.etree.ElementTree as ET
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import app,store,review,engine

class AdvancedTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp=tempfile.TemporaryDirectory();cls.old=store.DB;store.DB=Path(cls.tmp.name)/'advanced.sqlite3';store.init();cls.server=app.ThreadingHTTPServer(('127.0.0.1',0),app.Handler);cls.url='http://127.0.0.1:'+str(cls.server.server_port);threading.Thread(target=cls.server.serve_forever,daemon=True).start()
    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown();cls.server.server_close();store.DB=cls.old;cls.tmp.cleanup()
    def get(self,path):return json.loads(urllib.request.urlopen(self.url+path).read())
    def post(self,path,data,status=200):
        q=urllib.request.Request(self.url+path,json.dumps(data).encode(),headers={'Content-Type':'application/json','X-SPK-Token':app.TOKEN})
        try:r=urllib.request.urlopen(q)
        except urllib.error.HTTPError as e:r=e
        self.assertEqual(r.status,status);return json.loads(r.read())
    def workbook_rows(self):
        # Inspect the actual cached results in the delivered OOXML file, not backend scores.
        ns={'m':'http://schemas.openxmlformats.org/spreadsheetml/2006/main'}
        with zipfile.ZipFile(store.ROOT/'data'/'Perhitungan_AHP_SAW_150.xlsx') as z:
            root=ET.fromstring(z.read('xl/worksheets/sheet3.xml'));strings=[]
            if 'xl/sharedStrings.xml' in z.namelist():strings=[''.join(x.itertext()) for x in ET.fromstring(z.read('xl/sharedStrings.xml'))]
            rows=[]
            for row in root.findall('.//m:sheetData/m:row',ns):
                vals=[]
                for c in row.findall('m:c',ns):
                    v=c.find('m:v',ns);t=c.get('t');val=v.text if v is not None else ''
                    if t=='s':val=strings[int(val)]
                    elif t=='inlineStr':val=''.join(c.find('m:is',ns).itertext())
                    vals.append(val)
                rows.append(vals)
            return rows
    def csvtext(self,rows):
        out=io.StringIO();csv.writer(out).writerows(rows);return out.getvalue()
    def test_01_workbook_actual_cache(self):
        rows=self.workbook_rows();self.assertEqual(rows[0],review.COMPARE_FIELDS);self.assertEqual(len(rows),151)
        result=self.post('/api/compare',{'operator':'PENGUJIAN OTOMATIS','csv':self.csvtext(rows)})
        self.assertEqual(len(result['reports']),5);self.assertTrue(all(r['passed'] and r['expected']==30 for r in result['reports']),result)
        e=self.get('/api/review?code=PLC')['class_review'];self.assertTrue(e['comparison_current']);self.assertFalse(e['ready'])
        self.assertEqual(len(e['batch']),24);self.assertEqual(len(e['profile']),6)
    def test_02_mismatch_and_missing(self):
        rows=self.workbook_rows();subset=[rows[0]]+[r for r in rows[1:] if r[0]=='PLC'];subset[1][2]='0.2';subset.pop()
        result=self.post('/api/compare',{'operator':'TEST','csv':self.csvtext(subset)})['reports'][0];self.assertFalse(result['passed']);self.assertEqual(len(result['missing']),1);self.assertEqual(len(result['mismatch']),1)
        self.post('/api/compare',{'operator':'TEST','csv':self.csvtext(subset+[subset[1]])},400)
    def test_03_fingerprint_archiving(self):
        self.post('/api/compare',{'operator':'TEST','csv':self.csvtext(self.workbook_rows())});self.post('/api/evaluation',dict(code='PLC',reviewer='TEST',decision='Sesuai',notes='Pengujian',evidence='TEST'))
        r=self.get('/api/review?code=PLC');self.assertTrue(r['class_review']['evaluation_current']);self.assertTrue(r['class_review']['comparison_current']);old=r['class_review']['digest']
        p=next(x for x in self.get('/api/state')['participants'] if x['kode_kompetensi']=='PLC');p['post_test']=1 if p['post_test']!=1 else 2;self.post('/api/participant',dict(participant=p,original=p['nomor_registrasi']))
        r=self.get('/api/review?code=PLC');self.assertNotEqual(old,r['class_review']['digest']);self.assertFalse(r['class_review']['comparison_current']);self.assertIsNone(r['class_review']['evaluation']);self.assertGreaterEqual(len(r['history']),1);self.assertEqual(r['class_review']['source_delta']['modified'],1)
    def test_04_evidence_and_snapshot(self):
        self.post('/api/evidence',dict(item='case',reference='TEST',operator=''),400);self.post('/api/evidence',dict(item='case',reference='TEST',operator='TEST'))
        r=self.get('/api/review?code=PLC');self.assertEqual(r['evidence'][0]['reference'],'TEST');self.assertEqual(len(r['source_hash']),64);snap=self.get('/api/snapshot?code=PLC');self.assertEqual(snap['review']['digest'],r['class_review']['digest']);self.assertEqual(snap['version'],'6.0-excel')
        self.post('/api/evidence',dict(item='case',reference='',operator=''));self.assertFalse(self.get('/api/review?code=PLC')['evidence'][0]['reference'])
    def test_05_all_scenarios_and_exports(self):
        for code in store.CLASSES:
            r=self.get('/api/review?code='+code)['class_review'];self.assertEqual(len(r['batch']),24)
            for b in r['batch']:
                self.assertTrue(b['valid']);self.assertAlmostEqual(sum(b['weights']),1,places=12);self.assertGreaterEqual(b['max_shift'],0)
            data=urllib.request.urlopen(self.url+'/api/export?kind=batch&code='+code).read().decode('utf-8-sig');self.assertEqual(len(list(csv.reader(io.StringIO(data)))),25)
        self.assertEqual(urllib.request.urlopen(self.url+'/api/workbook').read()[:2],b'PK')
    def test_06_duplicate_respondents_and_readiness(self):
        self.post('/api/respondent',dict(name='TEST',values=['1']*15,evidence='',approved=False));self.post('/api/respondent',dict(name='test',values=['1']*15,evidence='',approved=False),400)
        a=self.get('/api/state')['ahp'];self.assertEqual(len(a['respondents']),1);self.assertFalse(self.get('/api/review?code=PLC')['class_review']['ready'])
        self.post('/api/respondent/delete',dict(id=a['respondents'][0]['id']))
    def test_07_locale_csv_and_preview(self):
        vals=self.workbook_rows();buf=io.StringIO();w=csv.writer(buf,delimiter=';');w.writerow(vals[0]);w.writerows([[*r[:2],*[v.replace('.',',') for v in r[2:]]] for r in vals[1:] if r[0]=='FTGR']);self.assertTrue(self.post('/api/compare',{'operator':'TEST','csv':buf.getvalue()})['reports'][0]['passed'])
        before=self.get('/api/state')['ahp'];r=self.post('/api/ahp-preview',{'values':['1']*15});self.assertTrue(r['consistent']);self.assertAlmostEqual(r['cr'],0);self.assertEqual(before,self.get('/api/state')['ahp'])
        self.post('/api/ahp-preview',{'values':['1']*14},400)

    def test_08_reference_is_not_ahp_evidence(self):
        a=self.get('/api/state')['ahp'];self.assertTrue(a['reference_only']);self.assertEqual(a['weights'],[.2,.12,.04,.04,.04,.56]);self.assertFalse(a['approved'])
        check=self.get('/api/review?code=PLC')['class_review']['checks'];self.assertFalse(next(x for x in check if x['label'].startswith('CR penilaian asli'))['ok'])
        self.assertFalse(next(x for x in check if x['label'].startswith('Bobot narasumber'))['ok'])
        self.post('/api/ahp-preview',{'values':engine.PROPOSAL},400)
        self.post('/api/respondent',dict(name='TEST PENILAIAN ASLI',values=['1']*15,evidence='',approved=False))
        a=self.get('/api/state')['ahp'];self.assertFalse(a['reference_only']);self.assertTrue(all(abs(x-1/6)<1e-12 for x in a['weights']))
        r=self.get('/api/review?code=PLC')['class_review'];self.assertTrue(next(x for x in r['checks'] if x['label'].startswith('CR penilaian asli'))['ok']);self.assertFalse(r['ready']);self.assertEqual(len(r['reference_comparison']['rows']),30);self.assertGreater(r['reference_comparison']['changed_count'],0)
        self.post('/api/respondent/delete',dict(id=a['respondents'][0]['id']))
