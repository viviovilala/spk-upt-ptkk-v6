"""Cloud config and packaging regression tests (no real secrets)."""
import base64, zlib, sys, unittest, importlib.util, subprocess
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location('cloud_config_runtime',ROOT/'cloud/runtime.py');runtime=importlib.util.module_from_spec(spec);spec.loader.exec_module(runtime)
class CloudConfig(unittest.TestCase):
    def setUp(self):self.env={'SPK_ACCESS_USER':'test_user','SPK_ACCESS_PASSWORD':'test-only-16chars!','DATABASE_URL':'postgresql://demo:demo@example.invalid/spk?sslmode=require'}
    def test_config_valid(self):self.assertEqual(runtime.configuration(self.env)[3],[])
    def test_config_missing(self):self.assertEqual(runtime.configuration({})[3],['CFG_USER_MISSING','CFG_PASSWORD_MISSING','CFG_DATABASE_MISSING'])
    def test_config_bad_password(self):
        self.env['SPK_ACCESS_PASSWORD']='short';self.assertIn('CFG_PASSWORD_SHORT',runtime.configuration(self.env)[3]);self.env['SPK_ACCESS_PASSWORD']='a'*16+'\n';self.assertIn('CFG_PASSWORD_INVALID',runtime.configuration(self.env)[3])
    def test_config_bad_username_and_url(self):
        self.env['SPK_ACCESS_USER']='foo:bar';self.env['DATABASE_URL']='invalid';self.assertEqual(runtime.configuration(self.env)[3],['CFG_USER_INVALID','CFG_DATABASE_FORMAT'])
    def test_auth(self):
        user,pwd,url,errors=runtime.configuration(self.env)
        header='Basic '+base64.b64encode((user+':'+pwd).encode()).decode();self.assertTrue(runtime.authorized(header,user,pwd));self.assertFalse(runtime.authorized('Basic wrong',user,pwd));self.assertFalse(runtime.authorized('',user,pwd))
    def test_embedded_assets(self):
        spec=importlib.util.spec_from_file_location('web_assets_test',ROOT/'vercel-app/web_assets.py');m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
        for name,encoded in m.ASSETS.items():self.assertEqual(zlib.decompress(base64.b64decode(encoded)),(ROOT/'static'/name).read_bytes())
        self.assertEqual(set(m.ASSETS),{'index.html','app.js','style.css'});self.assertIn('!web_assets.py',(ROOT/'vercel-app/.vercelignore').read_text(encoding='utf-8'))
    def test_error_mapping(self):
        class E(Exception):sqlstate='42P01'
        self.assertEqual(runtime.database_error_code(E()),'DB_NOT_INITIALIZED');self.assertEqual(runtime.database_error_code(Exception()),'DB_UNAVAILABLE')
