import unittest
import rdc_mac_native as m

FLOW="abcdefghijklmnopqrstuvwx"
def node(role, children=(), **attrs):
    return {"AXRole":role,"AXChildren":list(children),**attrs}

class NativeTreeDriver(m.AXDriver):
    def __init__(self):
        self.pid=101;self.app=object();self.enhanced=None;self.enhanced_app=None
        self.addr=node("AXTextField",AXDescription="Address and search bar",AXValue=m.marker_url(m.ACCOUNT_PATH,FLOW))
        self.tab=node("AXRadioButton",AXValue=1,AXRoleDescription="tab")
        self.doc=node("AXWebArea",[
            node("AXHeading",[node("AXStaticText",AXValue="Account")]),
            node("AXStaticText",AXValue="Email"),
            node("AXTextField",AXValue="never-read@example.test"),
            node("AXStaticText",AXValue="gpt@example.test"),
            node("AXStaticText",AXValue="hidden@example.test",AXHidden=True),
            node("AXWebArea",[node("AXStaticText",AXValue="other-tab@example.test")]),
        ],AXURL=m.marker_url(m.ACCOUNT_PATH,FLOW))
        self.window=node("AXWindow",[node("AXTabGroup",[self.tab],AXSelectedChildren=[self.tab]),node("AXToolbar",[self.addr]),self.doc])
        self.root=node("AXApplication",AXFocusedWindow=self.window)
        self.ax=self
        self.calls=[]
    def front(self):return self.pid
    def check(self):pass
    def eq(self,a,b):return a is b
    def get(self,obj,attr):
        self.calls.append((id(obj),attr))
        return obj.get(attr)
    def AXUIElementCreateApplication(self,pid):return self.root

class MacNativeTreeTests(unittest.TestCase):
    def test_prove_selected_tab_before_reading_document(self):
        d=NativeTreeDriver()
        t=d.target(m.ACCOUNT_PATH,FLOW)
        self.assertIsNotNone(t)
        self.assertNotIn((id(d.doc),"AXChildren"),d.calls)
        labels=d.labels(t,m.ACCOUNT_PATH,FLOW)
        self.assertIsNotNone(labels)
        self.assertEqual(m.parse_identity(labels)["email"],"gpt@example.test")
        self.assertNotIn((id(d.doc["AXChildren"][2]),"AXValue"),d.calls)
        self.assertNotIn((id(d.doc["AXChildren"][4]),"AXValue"),d.calls)
    def test_foreign_address_never_reads_content(self):
        d=NativeTreeDriver();d.addr["AXValue"]="https://elsewhere.invalid/settings/account"
        self.assertIsNone(d.target(m.ACCOUNT_PATH,FLOW))
        self.assertNotIn((id(d.doc),"AXChildren"),d.calls)
    def test_stale_document_after_navigation_rejected(self):
        d=NativeTreeDriver();t=d.target(m.ACCOUNT_PATH,FLOW)
        d.addr["AXValue"]=m.marker_url(m.DETAIL_PATH,FLOW)
        self.assertIsNone(d.target(m.DETAIL_PATH,FLOW,t))
        self.assertNotIn((id(d.doc),"AXChildren"),d.calls)
    def test_switch_tab_or_window_aborts(self):
        d=NativeTreeDriver();t=d.target(m.ACCOUNT_PATH,FLOW)
        other=node("AXRadioButton",AXValue=1,AXRoleDescription="tab")
        d.tab["AXValue"]=0
        d.window["AXChildren"][0]["AXChildren"]=[d.tab,other]
        d.window["AXChildren"][0]["AXSelectedChildren"]=[other]
        with self.assertRaisesRegex(m.ReadError,"changed"):
            d.target(m.ACCOUNT_PATH,FLOW,t)
    def test_doc_url_without_marker_requires_same_path_and_marked_address(self):
        d=NativeTreeDriver();d.doc["AXURL"]="https://chatgpt.com"+m.ACCOUNT_PATH
        self.assertIsNotNone(d.target(m.ACCOUNT_PATH,FLOW))
        d.addr["AXValue"]="https://chatgpt.com"+m.ACCOUNT_PATH
        self.assertIsNone(d.target(m.ACCOUNT_PATH,FLOW))

    def test_omnibox_popup_is_not_a_tab_document(self):
        d=NativeTreeDriver()
        popup=node("AXWebArea", [node("AXStaticText",AXValue="popup@example.test")],AXURL="chrome://omnibox-popup.top-chrome/")
        d.window["AXChildren"].append(popup)
        target=d.target(m.ACCOUNT_PATH,FLOW)
        self.assertIsNotNone(target)
        self.assertIsNotNone(d.labels(target,m.ACCOUNT_PATH,FLOW))
        self.assertNotIn((id(popup),"AXChildren"),d.calls)
        d.window["AXChildren"].append(node("AXWebArea",AXURL="https://elsewhere.invalid"))
        self.assertIsNone(d.target(m.ACCOUNT_PATH,FLOW))
