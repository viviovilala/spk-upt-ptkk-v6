import csv,io,json,math,os,sys,tempfile,threading,unittest,urllib.request,urllib.error
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
TMP=tempfile.TemporaryDirectory()
import engine,store,app
class SystemTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.old_db=store.DB;store.DB=Path(TMP.name)/'test.sqlite3';store.init();cls.server=app.ThreadingHTTPServer(('127.0.0.1',0),app.Handler);cls.url='http://127.0.0.1:'+str(cls.server.server_port);cls.thread=threading.Thread(target=cls.server.serve_forever,daemon=True);cls.thread.start()
    @classmethod
    def tearDownClass(cls):cls.server.shutdown();cls.server.server_close();store.DB=cls.old_db;TMP.cleanup()
    def get(self,path):return json.loads(urllib.request.urlopen(self.url+path).read())
    def post(self,path,data,expected=200,token=True):
        req=urllib.request.Request(self.url+path,json.dumps(data).encode(),headers={'Content-Type':'application/json','X-SPK-Token':app.TOKEN if token else 'invalid'})
        try:r=urllib.request.urlopen(req);self.assertEqual(r.status,expected);return json.loads(r.read())
        except urllib.error.HTTPError as e:self.assertEqual(e.code,expected);return json.loads(e.read())
    def test_01_source_and_criteria(self):
        s=self.get('/api/state');self.assertEqual(len(s['participants']),150);self.assertEqual(len({p['nomor_registrasi'] for p in s['participants']}),150);self.assertEqual([c['count'] for c in s['summary']],[30]*5)
        original={p['nomor_registrasi']:p for p in store.RAW}
        for p in s['participants']:
            o=original[p['nomor_registrasi']]
            for k in engine.NUMERIC+['kenaikan_nilai','total_skill','total_praktik_excel']:self.assertAlmostEqual(p[k],float(o[k]),places=8)
            for i,k in enumerate(['X_C1','X_C2','X_C3','X_C4','X_C5','X_C6']):self.assertAlmostEqual(p['criteria'][i],float(o[k]),places=8)
            self.assertEqual(p['nama_excel'],o['nama_excel'].strip())
    def test_02_ahp_and_all_rankings(self):
        a=self.get('/api/state')['ahp'];self.assertAlmostEqual(a['cr'],0,places=14);self.assertEqual(a['weights'],[.2,.12,.04,.04,.04,.56]);self.assertTrue(a['reference_only']);self.assertAlmostEqual(sum(a['weights']),1);self.assertFalse(a['approved'])
        expected={'PLC':('028-PLC-10-2026',.9549437229437231),'TPTU':('022-TPTU-10-2026',.9916417910447761),'FTGR':('009-FTGR-10-2026',.9258823529411766),'VDGR':('016-VDGR-10-2026',.9756521739130435),'TOTO':('027-TOTO-10-2026',.9600000000000001)}
        # Cross-check independent direct expression with source's precomputed C1–C6.
        for code,(reg,score) in expected.items():
            r=self.get('/api/result?code='+code);rs=r['result']['rows'];self.assertEqual(len(rs),30);self.assertEqual(rs[0]['nomor_registrasi'],reg);self.assertAlmostEqual(rs[0]['score'],score,places=12)
            for p in rs:
                self.assertAlmostEqual(p['score'],sum(a['weights'][i]*p['x'][i]/r['result']['maxima'][i] for i in range(6)),places=12)
            self.assertTrue(all(rs[i]['score_key']>=rs[i+1]['score_key'] for i in range(29)))
    def test_03_sensitivity_120_scenarios(self):
        w=engine.group_ahp([])['weights']
        with store.connect() as con:
            for code in store.CLASSES:
                ps=store.participants(con,code)
                for k in range(6):
                    for d in [-20,-10,10,20]:
                        r=engine.sensitivity(ps,w,k,d);self.assertAlmostEqual(sum(r['weights']),1,places=12);self.assertAlmostEqual(r['weights'][k],w[k]*(1+d/100),places=12);self.assertEqual(len(r['rows']),30)
    def test_04_invalid_input_and_import(self):
        p=self.get('/api/state')['participants'][0];q={**p,'nomor_registrasi':'TEST-NEW'};q['pre_test']=101
        self.post('/api/participant',{'participant':q},400);self.post('/api/participant',{'participant':p},403,False)
        q['pre_test']=40;self.post('/api/participant',{'participant':q});self.assertEqual(len(self.get('/api/state')['participants']),151)
        q=next(p for p in self.get('/api/state')['participants'] if p['nomor_registrasi']=='TEST-NEW');q['post_test']=45;self.post('/api/participant',{'participant':q,'original':'TEST-NEW'});self.post('/api/delete',{'reg':'TEST-NEW'});self.assertEqual(len(self.get('/api/state')['participants']),150)
        buf=io.StringIO();wr=csv.DictWriter(buf,fieldnames=store.IDENTITY+engine.NUMERIC,extrasaction='ignore');wr.writeheader();wr.writerow({**p,'nomor_registrasi':'TEST-CSV'});wr.writerow(p);self.post('/api/import',{'csv':buf.getvalue()},400);self.assertEqual(len(self.get('/api/state')['participants']),150)
    def test_05_respondents_and_blocking(self):
        bad=['9','1/9','9','1/9','9','9','1/9','9','1/9','9','1/9','9','9','1/9','9'];self.assertGreater(engine.ahp(engine.pair_matrix(bad))['cr'],.1)
        self.post('/api/respondent',{'name':'TEST','values':bad,'approved':False,'evidence':''});self.assertTrue(self.get('/api/result?code=PLC')['blocked']);rid=self.get('/api/state')['ahp']['respondents'][0]['id'];self.post('/api/respondent/delete',{'id':rid});self.assertFalse(self.get('/api/result?code=PLC')['blocked'])
        for name in ['TEST A','TEST B']:self.post('/api/respondent',{'name':name,'values':['1']*15,'approved':False,'evidence':''})
        a=self.get('/api/state')['ahp'];self.assertTrue(a['ready']);self.assertTrue(all(abs(x-1/6)<1e-12 for x in a['weights']))
        for r in a['respondents']:self.post('/api/respondent/delete',{'id':r['id']})
    def test_06_evaluation_and_export(self):
        self.post('/api/evaluation',{'code':'PLC','reviewer':'TEST ONLY','decision':'Sebagian sesuai','notes':'Pengujian','evidence':'TEST'},200);self.assertEqual(self.get('/api/result?code=PLC')['evaluation']['reviewer'],'TEST ONLY')
        for code in store.CLASSES:
            raw=urllib.request.urlopen(self.url+'/api/export?kind=calculation&code='+code).read().decode('utf-8-sig');self.assertIn('Matriks ternormalisasi terbobot',raw);self.assertIn('Perangkingan',raw)
        raw=urllib.request.urlopen(self.url+'/api/export?kind=data').read().decode('utf-8-sig');self.assertEqual(len(list(csv.DictReader(io.StringIO(raw)))),150)
    def test_07_zero_and_ties(self):
        w=[1/6]*6;p={k:0.0 for k in engine.NUMERIC};p.update(post_test=0,pre_test=100,nomor_registrasi='A',nama_excel='A',sekolah_excel='A',status_identitas='TEST',verifikasi_pre='TEST',verifikasi_post='TEST');r=engine.saw([p,{**p,'nomor_registrasi':'B'}],w);self.assertEqual([x['rank'] for x in r['rows']],[1,1]);self.assertEqual([x['score'] for x in r['rows']],[0,0])
    def test_08_export_scenario_and_overview(self):
        overview=self.get('/api/overview');self.assertEqual(len(overview),5)
        for c in overview:
            e=self.get('/api/result?code='+c['code']);self.assertEqual(c['count'],e['count']);self.assertEqual(c['top'][0]['reg'],e['result']['rows'][0]['nomor_registrasi'])
        raw=urllib.request.urlopen(self.url+'/api/export?kind=calculation&code=PLC&k=0&delta=-10').read().decode('utf-8-sig')
        self.assertIn('Sensitivitas (C1, -10% relatif)',raw)
        expected=self.get('/api/result?code=PLC&k=0&delta=-10')['sensitivity']['weights']
        weights=next(row[1:] for row in csv.reader(io.StringIO(raw)) if row and row[0]=='Bobot baru')
        self.assertEqual([float(x) for x in weights],expected)
        self.assertEqual(next(csv.reader(io.StringIO(urllib.request.urlopen(self.url+'/api/export?kind=template').read().decode('utf-8-sig')))),store.IDENTITY+engine.NUMERIC)
        for path in ['/api/export?kind=invalid','/api/export?kind=template&code=INVALID']:
            with self.assertRaises(urllib.error.HTTPError) as err:urllib.request.urlopen(self.url+path)
            self.assertEqual(err.exception.code,400)
    def test_09_validation_provenance(self):
        p=next(p for p in self.get('/api/state')['participants'] if p['kode_kompetensi']=='TPTU')
        q={**p,'verifikasi_pre':'COCOK palsu'}
        self.post('/api/participant',{'participant':q,'original':p['nomor_registrasi']},400)
        self.post('/api/participant',{'participant':{**p,'verifikasi_pre':'TERKONFIRMASI oleh operator','catatan_validasi':''},'original':p['nomor_registrasi']},400)
        # Use temporary participant, preserving original source records.
        q={**p,'nomor_registrasi':'TEST-PRAKTIK'};self.post('/api/participant',{'participant':q})
        try:
            q=next(p for p in self.get('/api/state')['participants'] if p['nomor_registrasi']=='TEST-PRAKTIK')
            self.post('/api/participant',{'participant':{**q,'konfirmasi_praktik':'on','catatan_validasi':''},'original':q['nomor_registrasi']},400)
            self.post('/api/participant',{'participant':{**q,'konfirmasi_praktik':'on','catatan_validasi':'TEST'},'original':q['nomor_registrasi']})
            q=next(p for p in self.get('/api/state')['participants'] if p['nomor_registrasi']=='TEST-PRAKTIK');self.assertEqual(q['status_total'],'TERKONFIRMASI oleh operator')
            self.post('/api/participant',{'participant':{**q,'skill_1':0},'original':q['nomor_registrasi']})
            q=next(p for p in self.get('/api/state')['participants'] if p['nomor_registrasi']=='TEST-PRAKTIK');self.assertEqual(q['status_total'],'Praktik diubah operator');self.assertTrue(store.flags(q))
        finally:self.post('/api/delete',{'reg':'TEST-PRAKTIK'})
    def test_10_invalid_payload_and_csv(self):
        self.post('/api/participant',[],400)
        self.post('/api/participant',{'participant':[]},400)
        self.post('/api/import',{'csv':123},400)
        hdr=','.join(store.IDENTITY+engine.NUMERIC)
        self.post('/api/import',{'csv':hdr+',nama_excel\n'},400)
        self.post('/api/import',{'csv':hdr+'\nTEST,NAME\n'},400)
        self.assertEqual(len(self.get('/api/state')['participants']),150)
if __name__=='__main__':unittest.main(verbosity=2)
