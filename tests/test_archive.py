import tempfile,unittest
from pathlib import Path
from rdc_archive import RecordArchive, catalog, visible_snapshot, record_id
from rdc_inventory import route_key
A="a@example.test";B="b@example.test";C="c@example.test"
I="11111111-1111-4111-8111-111111111111";J="22222222-2222-4222-8222-222222222222";K="33333333-3333-4333-8333-333333333333"
def fixture():
    local=[{"email":A,"device_id":I,"is_active":True},{"email":B,"device_id":J,"is_active":False,"status":"authorized","token_state":"expired"}]
    rows=[{"email":A,"devices":[local[0]],"bound":[local[0]],"is_current":True},{"email":B,"devices":[local[1]],"bound":[local[1]]},{"email":C,"devices":[],"bound":[]}]
    def r(e,i,active,status):return {"email":e,"device_id":i,"key":route_key(e,i),"is_current_local":active,"status":status,"name":"Same host"}
    inv=[{"id":"current","name":"Same host","routes":[r(A,I,True,"online")],"is_current_local":True,"status":"online"},{"id":"group","name":"Same host","routes":[r(B,J,False,"offline"),r(C,K,False,"online")],"is_current_local":False,"status":"online"}]
    ws=[{"label":"GPT A","latest":[A,B],"historical":[C],"checked_at":"2026-12-31"}]
    return rows,local,inv,ws

class ArchiveTest(unittest.TestCase):
    def test_batch_current_guard_and_atomicity(self):
        rows,local,inv,ws=fixture();known=catalog(rows,inv,ws,A,I)
        with tempfile.TemporaryDirectory() as d:
            a=RecordArchive(Path(d)/"archive.json")
            with self.assertRaises(ValueError):a.archive([record_id("account",B),record_id("account",A)],known)
            with self.assertRaises(ValueError):a.archive([record_id("device",route_key(A,I))],known)
            self.assertFalse(a.snapshot())
            with self.assertRaises(ValueError):a.archive(["forged id"],known)
            self.assertFalse(a.snapshot())
    def test_archive_restore_and_no_history_promotion(self):
        rows,local,inv,ws=fixture();known=catalog(rows,inv,ws,A,I)
        with tempfile.TemporaryDirectory() as d:
            a=RecordArchive(Path(d)/"archive.json")
            ids=[record_id("device",route_key(B,J)),record_id("relation",B,"GPT A")]
            a.archive(ids,known)
            loaded=RecordArchive(a.path)
            ar,dl,iv,ww=visible_snapshot(rows,local,inv,ws,loaded.snapshot(),A,I)
            self.assertEqual([x["email"] for x in ar],[A,B,C])
            self.assertEqual([x["email"] for x in dl],[A])
            self.assertEqual(iv[1]["routes"][0]["email"],C)
            self.assertEqual(ww[0]["latest"],[A]);self.assertEqual(ww[0]["historical"],[C])
            self.assertEqual(rows[1]["devices"][0]["device_id"],J) # display only
            loaded.restore(ids)
            self.assertEqual(visible_snapshot(rows,local,inv,ws,loaded.snapshot(),A,I),(rows,local,inv,ws))
    def test_hidden_parent_and_current_reappears(self):
        rows,local,inv,ws=fixture()
        with tempfile.TemporaryDirectory() as d:
            a=RecordArchive(Path(d)/"archive.json")
            a.archive([record_id("account",B),record_id("workspace","GPT A")],catalog(rows,inv,ws,A,I))
            ar,dl,iv,ww=visible_snapshot(rows,local,inv,ws,a.snapshot(),A,I)
            self.assertEqual([x["email"] for x in ar],[A,C]);self.assertEqual(ww,[])
            self.assertEqual([r["email"] for x in iv for r in x["routes"]],[A,C])
            # The currently active account is never hidden even if changed externally.
            ar,dl,iv,ww=visible_snapshot(rows,local,inv,ws,a.snapshot(),B,J)
            self.assertIn(B,[x["email"] for x in ar]);self.assertIn(J,[x["device_id"] for x in dl])
            a.reinstate([record_id("account",B),record_id("workspace","GPT A")])
            self.assertFalse(a.snapshot())
