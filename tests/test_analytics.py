import unittest,tempfile,threading,urllib.request,urllib.error,json,hashlib
from pathlib import Path
import app,store,engine
class AnalyticsTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp=tempfile.TemporaryDirectory();cls.original=store.DB;store.DB=Path(cls.tmp.name)/'temp.sqlite3';store.init();cls.server=app.ThreadingHTTPServer(('127.0.0.1',0),app.Handler);threading.Thread(target=cls.server.serve_forever,daemon=True).start();cls.url='http://127.0.0.1:'+str(cls.server.server_port)
    @classmethod
    def tearDownClass(cls):cls.server.shutdown();cls.server.server_close();store.DB=cls.original;cls.tmp.cleanup()
    def request(self,path,data=None,status=200):
        q=urllib.request.Request(self.url+path,json.dumps(data).encode() if data is not None else None,headers={'Content-Type':'application/json','X-SPK-Token':app.TOKEN})
        try:r=urllib.request.urlopen(q)
        except urllib.error.HTTPError as ex:r=ex
        with r:self.assertEqual(r.status,status);return json.loads(r.read())
    def test_drill(self):
        d=self.request('/api/detail?code=PLC&reg=028-PLC-10-2026');self.assertEqual(d['row']['rank'],1);self.assertEqual(d['count'],30);self.assertAlmostEqual(sum(d['row']['y']),d['row']['score']);self.assertEqual(d['participant']['kenaikan_nilai'],30)
        self.request('/api/detail?code=FTGR&reg=028-PLC-10-2026',status=400)
    def test_compare(self):
        d=self.request('/api/participant-compare?code=PLC&a=028-PLC-10-2026&b=001-PLC-10-2026');self.assertAlmostEqual(sum(d['delta_y']),d['delta_score'])
    def test_simulation_recomputes_maxima(self):
        before=store.DB.read_bytes();r=self.request('/api/whatif-value',{'code':'PLC','reg':'001-PLC-10-2026','field':'post_test','value':100});self.assertGreater(r['maxima_after'][0],r['maxima_before'][0]);self.assertEqual(len(r['rows']),30);self.assertEqual(r['up']+r['down']+r['same'],30);self.assertEqual(before,store.DB.read_bytes())
        self.request('/api/whatif-value',{'code':'PLC','reg':'001-PLC-10-2026','field':'skill_1','value':100},400);self.assertEqual(before,store.DB.read_bytes())
    def test_formula_status(self):
        self.assertTrue(self.request('/api/workbook-status')['baseline_match']);self.assertEqual(self.request('/api/version')['calculation_version'],'6.0-excel')
