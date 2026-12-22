"""Regression checks for the official nine-sheet reference workbook.

The workbook is read-only evidence; these tests assert the exact structure,
weights, SAW baselines and AHP metrics that the application must reproduce.
"""
import json,subprocess,sys,tempfile,unittest
from collections import Counter
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
import store,engine
class ReferenceWorkbook(unittest.TestCase):
    def test_full_verification(self):
        with tempfile.TemporaryDirectory() as td:
            report_path=Path(td)/'report.json'
            out=subprocess.run([sys.executable,str(ROOT/'tools'/'verify_reference_workbook.py'),'--json',str(report_path)],cwd=ROOT,capture_output=True,text=True,encoding='utf-8',errors='replace')
            self.assertEqual(out.returncode,0,out.stdout[-4000:]+out.stderr[-2000:])
            self.assertIn('PASS: full workbook verified',out.stdout)
            report=json.loads(report_path.read_text(encoding='utf-8'))
        self.assertEqual(report['registered'],150);self.assertEqual(report['master_count'],150);self.assertEqual(report['duplicates'],0)
        self.assertEqual(report['competency_counts'],{k:30 for k in ['PLC','TPTU','FTGR','VDGR','TOTO']})
        self.assertEqual(report['sheets'],['Dynamic_Data','Dynamic_AHP','Dynamic_SAW','Mentah_TSM','Mentah_TPTU','Mentah_Vidiografi','Mentah_Fotografi','Mentah_PLC','Dynamic_WP'])
        self.assertEqual(report['ahp_weights'],[.2,.12,.04,.04,.04,.56]);self.assertTrue(report['ahp_metrics']['limit_ok'])
        self.assertEqual(report['saw_top']['PLC']['reg'],'028-PLC-10-2026')
        # A known defect of the reference WP sheet is reported, not hidden.
        self.assertEqual(report['wp_weighted_cells_using_wrong_column'],30)
    def test_registration_integrity(self):
        self.assertEqual(len(store.RAW),150);self.assertEqual(Counter(p['kode_kompetensi'] for p in store.RAW),Counter({k:30 for k in ['PLC','TPTU','FTGR','VDGR','TOTO']}))
        regs=[p['nomor_registrasi'] for p in store.RAW];self.assertEqual(len(set(regs)),150)
        for p in store.RAW: self.assertTrue(p['nomor_registrasi'].endswith('-10-2026'),p['nomor_registrasi'])
    def test_baseline_top_scores(self):
        expected={'PLC':0.9549437229437231,'TPTU':0.9916417910447761,'FTGR':0.9258823529411766,'VDGR':0.9756521739130435,'TOTO':0.9600000000000001}
        for code,score in expected.items():
            rows=engine.saw([store.validate(p,True) for p in store.RAW if p['kode_kompetensi']==code],engine.TARGET_WEIGHTS)['rows']
            self.assertEqual(len(rows),30);self.assertEqual(rows[0]['rank'],1);self.assertAlmostEqual(rows[0]['score'],score,places=12)
if __name__=='__main__':unittest.main(verbosity=2)
