from pathlib import Path
from playwright.sync_api import sync_playwright
import json
root=Path(__file__).resolve().parent
src=root.parent/"web/index.html"
out=root/"preview.html"
bridge=r'''<script>
(() => {
const account="demo@example.com", id1="11111111-1111-4111-8111-111111111111", id2="22222222-2222-4222-8222-222222222222";
const devices=[{email:account,device_id:id1,name:"Windows 工作电脑（演示）",is_active:true,is_online:true,status:"authorized",token_state:"valid",token_text:"演示档案"},{email:"mac-demo@example.com",device_id:id2,name:"MacBook（演示）",is_active:false,is_online:false,status:"authorized",token_state:"valid",token_text:"演示档案"}];
window.pywebview={api:{
 get_config:async()=>({config:{autostart_agent:true,desired_running:false}}),
 set_keepalive:async()=>({ok:true}),
 get_overview:async()=>({runtime:{running:true,state:"external",external:true,managed:false,email:account,device_id:id1,proxy_ok:true,updated_at:"演示数据",data_dir:"独立测试数据"},device:{name:devices[0].name,device_id:id1},quota:{official_ok:true,account_email:account,remaining_percent:68,plan:"Free",resets_at:"2027-01-01 08:00",fetched_at:"演示数据",stale:false,reason:"界面预览：演示额度，不是真实账户用量。"},usage:{by_day:{x:3,y:9}}}),
 get_devices:async()=>({devices}),
 get_accounts:async()=>({accounts:[{email:account,devices:[devices[0]],bound:[devices[0]]},{email:"mac-demo@example.com",devices:[devices[1]],bound:[devices[1]]},{email:"new-demo@example.com",devices:[],bound:[]}]}),
 get_logs:async()=>({file:"demo.log",lines:["[DEMO] 外部维护连接受保护。\n","[DEMO] 额度查询不影响连接。\n"]}),
 refresh_quota:async()=>({ok:true,mode:"pending"}),open_quota_login:async()=>({ok:true,mode:"login"})
}};
window.dispatchEvent(new Event("pywebviewready"));
})();
</script>'''
out.write_text(src.read_text().replace("</body>",bridge+"</body>"),encoding="utf-8")
with sync_playwright() as p:
 b=p.chromium.launch(headless=True,args=["--no-sandbox","--disable-dev-shm-usage"])
 for name,theme,w,h in [("RDC-Tools-Light","light",1180,820),("RDC-Tools-Dark","dark",1180,820),("RDC-Tools-Narrow","light",880,820)]:
  page=b.new_page(viewport={"width":w,"height":h},device_scale_factor=1.5,color_scheme=theme)
  err=[];page.on("pageerror",lambda e:err.append(str(e)))
  page.goto(out.as_uri());page.wait_for_function("document.querySelector('#qPct')?.textContent.includes('68%')")
  page.screenshot(path=root/(name+".png"),full_page=True)
  print(name, page.locator("#qPct").inner_text(), "horizontalOverflow",page.evaluate("document.documentElement.scrollWidth > innerWidth"),"errors",err,flush=True)
  if theme=="light" and w==1180:
   page.locator("#addAuth").click()
   page.locator("#authModal").wait_for(state="visible")
   page.screenshot(path=root/"RDC-Tools-Authorization.png",full_page=True)
  page.close()
 b.close()
