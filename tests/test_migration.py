import unittest,tempfile,sqlite3,json
from pathlib import Path
from contextlib import closing
import store
from tools.upgrade_cloud import migrate_state,OLD,NEW,records
class MigrationTest(unittest.TestCase):
    def state(self,conflict=False):
        original=store.DB
        with tempfile.TemporaryDirectory() as td:
            store.DB=Path(td)/'test.sqlite3'
            try:
                store.init();old=records(OLD.read_bytes())
                with store.connect() as con:
                    for p in store.participants(con):
                        for f in store.NUMERIC:p[f]=float(old[p['nomor_registrasi']][f])
                        if conflict and p['nomor_registrasi']=='001-PLC-10-2026':p['pre_test']=1
                        con.execute('UPDATE participants SET payload=? WHERE reg=?',(json.dumps(p),p['nomor_registrasi']))
                    con.execute('INSERT INTO evaluation VALUES(?,?)',('PLC','{"reviewer":"TEST"}'))
                return store.DB.read_bytes()
            finally:store.DB=original
    def test_migrate_only_expected_cells_and_archive(self):
        state,c,n,a=migrate_state(OLD.read_bytes(),self.state());self.assertEqual((c,n,a),(11,12,0));self.assertEqual(migrate_state(NEW.read_bytes(),state)[1:3],(0,0))
        with tempfile.TemporaryDirectory() as td:
            p=Path(td)/'db';p.write_bytes(state)
            with closing(sqlite3.connect(p)) as con:self.assertEqual(con.execute('SELECT COUNT(*) FROM evaluation_history').fetchone()[0],1);self.assertEqual(con.execute('SELECT COUNT(*) FROM participants').fetchone()[0],150)
    def test_conflicting_operator_changes_block_migration(self):
        with self.assertRaises(ValueError):migrate_state(OLD.read_bytes(),self.state(True))
