import tempfile, unittest
from pathlib import Path
from types import SimpleNamespace
from rdc_inventory import build_inventory, DeviceGroups, workspaces, route_key
from rdc_connections import ConnectionRecords
from rdc_quota import parse_device_inventory, parse_device_status
A="a@example.test";B="b@example.test"
I="11111111-1111-4111-8111-111111111111";J="22222222-2222-4222-8222-222222222222";K="33333333-3333-4333-8333-333333333333"

def q(email,devices,stale=False,pct=80):
    return {"official_ok":True,"account_email":email,"remaining_percent":pct,"stale":stale,
            "device_status_fetched_at":"2026-12-31T20:00:00Z","device_inventory":devices}
def row(name,status):return {"name":name,"status":status,"last_seen":"2m ago","app_version":"0.3.9"}

class InventoryTest(unittest.TestCase):
    def test_explicit_empty_device_list_is_not_unknown(self):
        result=SimpleNamespace(isError=False,content=[SimpleNamespace(type="text",text="No Desktop Commander devices are connected yet.\n\nTo add a device:")])
        self.assertEqual(parse_device_inventory(result),{})
        result.content[0].text="Desktop Commander devices\n\nUnexpected response"
        self.assertIsNone(parse_device_inventory(result))
    def test_official_parser_identity_whitelist(self):
        raw=SimpleNamespace(isError=False,content=[SimpleNamespace(type="text",text=f"Desktop Commander devices\n\n1. Host One\n   Status: Online\n   ID: {I}\n   Last seen: 2m ago\n   App version: 0.3.9\n   token: secret\n\n2. Host Two\n   Status: Offline\n   ID: {J}\n\nManage devices: https://example.test")])
        a=parse_device_inventory(raw)
        self.assertEqual(a[I],row("Host One","online"))
        self.assertEqual(parse_device_status(raw),{I:"online",J:"offline"})
        self.assertNotIn("token",str(a))
        raw.content[0].text+=f"\n3. duplicate\n   Status: Online\n   ID: {I}"
        self.assertIsNone(parse_device_inventory(raw))

    def test_account_scoped_and_no_name_merge(self):
        accounts=[{"email":A,"quota":q(A,{I:row("Same host","online")},pct=18)},
                  {"email":B,"quota":q(B,{J:row("Same host","online")},pct=80)}]
        local=[{"email":A,"device_id":I,"name":"Same host","status":"authorized","token_state":"valid"}]
        inventory=build_inventory(accounts,local,{"email":A,"device_id":I})
        self.assertEqual(len(inventory),2)
        self.assertTrue(inventory[0]["is_current_local"])
        self.assertEqual(inventory[0]["routes"][0]["quota_percent"],18)
        self.assertEqual(inventory[1]["routes"][0]["quota_percent"],80)
        self.assertFalse(inventory[1]["routes"][0]["local_credential"])

    def test_unknown_not_offline_and_quota_mismatch(self):
        local=[{"email":A,"device_id":I,"name":"Local profile","status":"authorized","token_state":"valid"},{"email":"","device_id":K,"name":"Unassigned"}]
        data=build_inventory([{"email":A,"quota":q(B,{J:row("Wrong","online")})}],local,{})
        self.assertEqual(len(data),2);self.assertTrue(all(d["status"]=="unknown" for d in data))
        self.assertTrue(all(r["quota_percent"] is None for d in data for r in d["routes"]))
        stale=build_inventory([{"email":A,"quota":q(A,{I:row("Old","offline")},stale=True)}],local,{})
        stale_route=next(r for d in stale for r in d["routes"] if r["email"]==A)
        self.assertEqual(stale_route["status"],"unknown")
        self.assertEqual(stale_route["quota_state"],"historical")

    def test_only_current_route_uses_unified_runtime_state(self):
        accounts=[{"email":A,"quota":q(A,{I:row("Same host","online"),J:row("Same host","online")})}]
        current={"email":A,"device_id":I,"managed":False,"running":False,"state":"stopped"}
        rows={r["device_id"]:r for d in build_inventory(accounts,[],current) for r in d["routes"]}
        self.assertEqual(rows[I]["status"],"offline")
        self.assertEqual(rows[J]["status"],"online")
        current.update(managed=True,running=True,state="reconnecting")
        rows={r["device_id"]:r for d in build_inventory(accounts,[],current) for r in d["routes"]}
        self.assertEqual(rows[I]["status"],"unknown")
        self.assertEqual(rows[J]["status"],"online")

    def test_same_rdc_account_keeps_online_and_offline_devices(self):
        devices={I:row("Desktop PC","online"),J:{"name":"Laptop","status":"offline","last_seen":"2 days ago","app_version":""}}
        quota=q(A,devices)
        inventory=build_inventory([{"email":A,"quota":quota}],[],{})
        self.assertEqual(len(inventory),2)
        routes={r["device_id"]:r for d in inventory for r in d["routes"]}
        self.assertEqual(routes[I]["status"],"online");self.assertEqual(routes[J]["status"],"offline")
        self.assertEqual(routes[J]["last_seen"],"2 days ago")
        self.assertEqual(routes[J]["app_version"],"")
        quota["device_inventory_stale"]=True
        inventory=build_inventory([{"email":A,"quota":quota}],[],{})
        self.assertEqual(len(inventory),2)
        self.assertTrue(all(d["status"]=="unknown" and d["status_pending"] for d in inventory))
        self.assertTrue(all(r["quota_state"]=="fresh" for d in inventory for r in d["routes"]))
        self.assertEqual(build_inventory([{"email":A,"quota":q(A,{})}],[],{}),[])

    def test_confirmed_group_only_and_unmerge(self):
        with tempfile.TemporaryDirectory() as d:
            g=DeviceGroups(Path(d)/"device-groups.json")
            keys=[route_key(A,I),route_key(B,J)]
            with self.assertRaises(ValueError):g.merge(keys,"One computer",set(keys),False)
            with self.assertRaises(ValueError):g.merge(keys+["bad"],"One computer",set(keys),True)
            gid=g.merge(keys,"One actual computer",set(keys),True)
            rows=build_inventory([{"email":A,"quota":q(A,{I:row("X","offline")})},{"email":B,"quota":q(B,{J:row("Y","online")})}],[],{},g.snapshot())
            self.assertEqual(len(rows),1)
            self.assertEqual(rows[0]["status"],"online");self.assertEqual(len(rows[0]["routes"]),2)
            self.assertEqual(DeviceGroups(g.path).snapshot(),g.snapshot())
            g.ungroup(gid);self.assertFalse(g.snapshot())

    def test_group_overlap_requires_explicit_full_group(self):
        with tempfile.TemporaryDirectory() as d:
            g=DeviceGroups(Path(d)/"groups.json")
            keys=[route_key(A,I),route_key(B,J),route_key(B,K)]
            g.merge(keys[:2],"Old",set(keys),True)
            with self.assertRaises(ValueError):g.merge(keys[1:],"New",set(keys),True)

    def test_multi_workspace_latest_and_history(self):
        with tempfile.TemporaryDirectory() as d:
            c=ConnectionRecords(Path(d)/"g.json")
            c.import_confirmed([A,B],"GPT personal",True)
            c.import_confirmed([B],"GPT work",True)
            c.import_confirmed([A],"GPT personal",True)
            report=workspaces([{"email":A,"gpt_connection":c.snapshot(A)},{"email":B,"gpt_connection":c.snapshot(B)}])
            personal=next(x for x in report if x["label"]=="GPT personal")
            self.assertEqual(personal["latest"],[A]);self.assertEqual(personal["historical"],[B])
            self.assertEqual(next(x for x in report if x["label"]=="GPT work")["latest"],[B])
            # A manual unscoped note cannot invalidate either independent imported relationship.
            c.set(B,"not_connected","old manual note")
            report=workspaces([{"email":A,"gpt_connection":c.snapshot(A)},{"email":B,"gpt_connection":c.snapshot(B)}])
            self.assertEqual(next(x for x in report if x["label"]=="GPT work")["latest"],[B])
            # Unscoped manual note is not a specific workspace.
            self.assertEqual(workspaces([{"email":A,"gpt_connection":{"state":"verified_manual","label":"note"}}]),[])
