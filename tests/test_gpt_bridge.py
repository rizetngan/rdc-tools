import io,json,tempfile,unittest,struct,time
from pathlib import Path
from rdc_gpt_bridge import BridgeSession,receive,read_frame,write_frame,TTL,MAX_MESSAGE,GPT_URL,GPT_LIST_URL
from rdc_bridge_identity import ALLOWED_ORIGIN

class BridgeTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.root=Path(self.tmp.name)
        self.session=BridgeSession(self.root)
    def tearDown(self):
        self.session.cancel()
        self.tmp.cleanup()
    def probe(self):
        return receive({"kind":"probe"},ALLOWED_ORIGIN,self.root)
    def submit(self,n,emails):
        return receive({"kind":"submit","nonce":n,"emails":emails},ALLOWED_ORIGIN,self.root)
    def test_requires_active_and_exact_origin(self):
        self.assertFalse(self.probe()["ok"])
        self.session.open("r1")
        self.assertFalse(receive({"kind":"probe"},"https://chatgpt.com",self.root)["ok"])
        self.assertFalse(receive({"kind":"probe"},"chrome-extension://different/",self.root)["ok"])
        self.assertTrue(self.probe()["ok"])
    def test_roundtrip_only_metadata_and_one_use(self):
        self.session.open("r1")
        n=self.probe()["nonce"]
        self.assertTrue(self.session.poll("r1")["pending"])
        self.assertTrue(self.submit(n,["A@example.test","b@example.test","a@example.test"])["ok"])
        self.assertFalse(self.submit(n,["c@example.test"])["ok"])
        result=self.session.poll("r1")
        self.assertEqual(result["text"],"RDC-CONNECTIONS-V1\na@example.test\nb@example.test")
        self.assertEqual(result["count"],2)
        self.assertFalse(self.probe()["ok"])
        self.assertFalse(self.session.poll("r1")["ok"])
        self.assertEqual(list(self.root.iterdir()),[])
    def test_bad_payload_wrong_nonce_expired_and_extra_fields(self):
        self.session.open("r1")
        n=self.probe()["nonce"]
        for emails in [["Bearer token"],["a@example.test\nb@example.test"],["bad"],[1],["a@example.test"]*101]:
            self.assertFalse(self.submit(n,emails)["ok"])
        self.assertFalse(self.submit("bad",["a@example.test"])["ok"])
        self.assertFalse(receive({"kind":"submit","nonce":n,"emails":["a@example.test"],"token":"secret"},ALLOWED_ORIGIN,self.root)["ok"])
        (self.root/"active.json").write_text(json.dumps({"nonce":n,"expires":time.time()-1}),encoding="utf-8")
        self.assertFalse(self.submit(n,["a@example.test"])["ok"])
    def test_late_cancel_does_not_cancel_new_session(self):
        self.session.cancel("r0")
        with self.assertRaises(ValueError):self.session.open("r0")
        self.session.open("r1")
        self.session.open("r2")
        n=self.probe()["nonce"]
        self.session.cancel("r1")
        self.assertEqual(self.probe()["nonce"],n)
        self.assertFalse(self.session.poll("r1")["ok"])
        self.assertTrue(self.submit(n,["a@example.test"])["ok"])
        self.assertTrue(self.session.poll("r2")["ok"])
    def test_direct_and_fallback_are_flow_scoped(self):
        self.session.open("a")
        direct=self.session.url("a","detail")
        fallback=self.session.url("a","list")
        self.assertEqual(direct.split("#")[0],GPT_URL)
        self.assertEqual(fallback.split("#")[0],GPT_LIST_URL)
        flow=direct.split("=")[-1]
        self.assertEqual(flow,fallback.split("=")[-1])
        self.assertNotEqual(flow,self.probe()["nonce"])
        self.assertFalse(self.session.poll("a")["helper_seen"])
        self.assertFalse(receive({"kind":"probe","flow":"wrong"},ALLOWED_ORIGIN,self.root)["ok"])
        self.assertTrue(receive({"kind":"probe","flow":flow},ALLOWED_ORIGIN,self.root)["ok"])
        self.assertTrue(self.session.poll("a")["helper_seen"])
        self.session.cancel("a")
        self.assertEqual(list(self.root.iterdir()),[])
        self.session.open("b")
        self.assertFalse(receive({"kind":"probe","flow":flow},ALLOWED_ORIGIN,self.root)["ok"])
        with self.assertRaises(ValueError):self.session.url("a","detail")
        with self.assertRaises(ValueError):self.session.url("b","invalid")
    def test_protocol_roundtrip_and_size_limits(self):
        buf=io.BytesIO();write_frame(buf,{"kind":"probe"});buf.seek(0)
        self.assertEqual(read_frame(buf),{"kind":"probe"})
        for b in [b"",struct.pack("=I",MAX_MESSAGE+1),struct.pack("=I",2)+b"x",struct.pack("=I",2)+b"xx"]:
            with self.assertRaises(ValueError):read_frame(io.BytesIO(b))
