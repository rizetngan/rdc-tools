"""Render RC9's actual front-end against an anonymous fixture, not a mock design.
This browser test is supplemental to native WebView and real OAuth acceptance.
"""
from pathlib import Path
import os
from playwright.sync_api import sync_playwright
ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/"preview-output";OUT.mkdir(exist_ok=True)
SOURCE=ROOT/"web/index.html"
BRIDGE=r'''
(() => {
const a="demo@example.com", b="mac-demo@example.com", c="new-demo@example.com";
const i="11111111-1111-4111-8111-111111111111",j="22222222-2222-4222-8222-222222222222";
const devices=[{email:a,device_id:i,name:"Windows 工作电脑（演示）",is_active:true,is_online:false,status:"authorized",token_state:"valid",token_text:"演示档案"},{email:b,device_id:j,name:"MacBook（演示）",is_active:false,is_online:false,status:"authorized",token_state:"valid",token_text:"演示档案"}];
const q=(email,remaining,stale=false)=>({official_ok:true,account_email:email,remaining_percent:remaining,plan:"",resets_at:"每月1日 08:00 (UTC+8)",fetched_at:"演示数据",stale,demo:true,reason:"演示额度，不是真实账户用量。"});
let theme="system";window.frameThemes=[];
window.updatePrepares=0;window.startupMinimized=true;window.startupSaves=[];window.guideMutations=0;window.guideQuotaMode="demo";window.fixtureExternal=true;window.switches=[];window.records={};window.registered=[];window.bridgeActive=false;window.bridgePolls=0;window.fixtureGroup=null;window.removed=[];window.refreshedScope=null;
const rec=(kind,key,label,protectedRecord=false,workspace="")=>({id:JSON.stringify([kind,key,workspace]),kind,key,label,protected:protectedRecord,workspace});
const availableRecords=[rec("account",a,a,true),rec("account",b,b),rec("account",c,c),rec("device",a+"|"+i,"Windows / "+a,true),rec("device",b+"|"+j,"MacBook / "+b),rec("workspace","GPT 演示工作区","GPT 演示工作区"),rec("relation",b,"GPT 演示工作区 / "+b,false,"GPT 演示工作区")];
window.pywebview={api:{
 get_config:async()=>({config:{theme,autostart_agent:true,desired_running:false,startup_minimized:window.startupMinimized},version:"2.0.0-rc.15"}),
 set_theme:async(mode)=>{theme=mode;return {ok:true}},
 sync_window_theme:async(mode)=>{window.frameThemes.push(mode);return {ok:true,supported:true,applied:true}},
 set_keepalive:async()=>{window.guideMutations++;return {ok:true}},
 set_startup_minimized:async(enabled)=>{window.startupMinimized=enabled;window.startupSaves.push(enabled);return {ok:true}},
 get_overview:async()=>({runtime:{running:true,state:window.fixtureExternal?"external":"ready",external:window.fixtureExternal,managed:!window.fixtureExternal,email:a,device_id:i,proxy_ok:true,updated_at:"演示数据",data_dir:"独立测试数据"},device:{name:devices[0].name,device_id:i},quota:window.guideQuotaMode==="stale"?{...q(a,68,true),demo:false}:window.guideQuotaMode==="auth"?{account_email:a,auth_required:true}:q(a,68),usage:{by_day:{x:3,y:9}}}),
 get_devices:async()=>({devices:devices.filter(d=>!window.removed.includes(rec("device",d.email+"|"+d.device_id,"").id)&&!window.removed.includes(rec("account",d.email,"").id))}),
 get_record_catalog:async()=>({ok:true,records:availableRecords.filter(r=>!window.removed.includes(r.id)),removed:availableRecords.filter(r=>window.removed.includes(r.id))}),
 archive_records:async(ids)=>{if(ids.some(id=>!availableRecords.some(r=>r.id===id&&!r.protected)))return {ok:false,error:"protected"};window.removed.push(...ids);return {ok:true}},
 restore_records:async(ids)=>{window.removed=window.removed.filter(id=>!ids.includes(id));return {ok:true}},
 get_inventory:async()=>{
   const k="33333333-3333-4333-8333-333333333333",l="44444444-4444-4444-8444-444444444444";
   const route=(email,id,name,status,pct,quota_state,local=false,current=false)=>({key:email+"|"+id,email,device_id:id,name,status,quota_percent:pct,quota_state,local_credential:local,is_current_local:current,status_fetched_at:"2026-12-31T11:00:00Z",status_pending:status==="unknown"&&quota_state==="historical",last_seen:status==="unknown"?"2 days ago":"5s ago",record_source:"official_list"});
   const rows=[{id:"route:"+a+"|"+i,name:"Windows 工作电脑（演示）",status:"online",is_current_local:true,routes:[route(a,i,"Windows","online",68,"fresh",true,true)]},
   {id:"route:"+b+"|"+j,name:"MacBook（演示）",status:"unknown",status_pending:true,is_current_local:false,routes:[route(b,j,"MacBook","unknown",19,"historical",true)]},
   {id:"route:"+a+"|"+k,name:"MacBook（演示）",status:"online",is_current_local:false,routes:[route(a,k,"MacBook","online",68,"fresh")]},
   {id:"route:"+c+"|"+l,name:"办公备用设备（演示）",status:"unknown",is_current_local:false,routes:[route(c,l,"办公备用设备","unknown",null,"unknown")]}];
   if(window.fixtureGroup){const g=window.fixtureGroup,rs=rows.filter(d=>d.routes.some(r=>g.keys.includes(r.key))).flatMap(d=>d.routes);const remaining=rows.filter(d=>!d.routes.some(r=>g.keys.includes(r.key)));remaining.push({id:"group:demo",name:g.label,status:rs.some(r=>r.status==="online")?"online":"unknown",is_current_local:rs.some(r=>r.is_current_local),confirmed_group:true,routes:rs});rows.splice(0,rows.length,...remaining)}
   const ws=[{label:"GPT 演示工作区",identity:{email:"gpt-one@example.test",workspace:"GPT 演示工作区",confirmed:true,source:"browser_visible"},display:"gpt-one@example.test / GPT 演示工作区",latest:[a,b],historical:[c],checked_at:"2026-12-31T10:00:00Z"},{label:"第二 GPT（演示）",identity:{email:"gpt-two@example.test",confirmed:true,source:"browser_visible"},display:"gpt-two@example.test",latest:[c],historical:[],checked_at:"2026-12-31T10:00:00Z"},{label:"旧版手填记录",identity:{},latest:[a,b],historical:[],checked_at:"2026-12-30T09:00:00Z"}];
   for(const [email,rec] of Object.entries(window.records))for(const it of rec.imports||[]){let x=ws.find(w=>w.label===it.label);if(!x){x={label:it.label,identity:{email:"gpt-new@example.test",workspace:"GPT 个人工作区（演示）",confirmed:true,source:"browser_visible"},latest:[],historical:[],checked_at:it.checked_at};ws.push(x)}x.latest.push(email)}
   return {ok:true,inventory:rows.map(d=>({...d,routes:d.routes.filter(r=>!window.removed.includes(rec("device",r.key,"").id)&&!window.removed.includes(rec("account",r.email,"").id))})).filter(d=>d.routes.length),workspaces:ws.filter(w=>!window.removed.includes(rec("workspace",w.label,"").id)).map(w=>({...w,latest:w.latest.filter(e=>!window.removed.includes(rec("relation",e,"",false,w.label).id)&&!window.removed.includes(rec("account",e,"").id))}))}
 },
 group_inventory:async(keys,label,confirmed)=>{if(!confirmed||keys.length<2)return {ok:false,error:"请确认"};window.fixtureGroup={keys,label};return {ok:true,group_id:"group:demo"}},
 ungroup_inventory:async()=>{window.fixtureGroup=null;return {ok:true}},
 open_gpt_page:async()=>({ok:true}),
 check_for_update:async()=>({state:'available',latest:'2.0.0-rc.99',can_install:true}),
 update_progress:async()=>({state:'downloading',received:1,total:2}),
 prepare_app_update:async(version,confirmed)=>{window.updatePrepares++;return {ok:false,error:'模拟校验失败，旧版未改动'}},
 apply_app_update:async()=>{throw Error('failed preparation must never apply')},
 open_update_page:async()=>({ok:true}),

 native_import_available:async()=>({ok:true,available:true,browsers:[{id:"chrome",name:"Chrome",native:true},{id:"msedge",name:"Edge",native:true},{id:"ego",name:"EgoLite",native:true}]}),
 begin_native_gpt_import:async(id,target,browser)=>{window.bridgeActive=id;window.bridgePolls=0;window.nativeTarget=target;window.nativeBrowser=browser;window.readMode="native";return {ok:true,expires_in:600}},
 poll_native_gpt_import:async(id)=>{if(window.bridgeActive!==id)return {ok:false,error:"inactive"};window.bridgePolls++;if(window.bridgePolls<2)return {ok:true,pending:true,native_state:"waiting"};window.bridgeActive=false;return {ok:true,pending:false,browser:"Chrome",count:2,text:"RDC-CONNECTIONS-V1\ndemo@example.com\nimport-demo@example.com",identity:{email:"gpt-new@example.test",workspace:"GPT 个人工作区（演示）",workspace_visible:true}}},
 cancel_native_gpt_import:async(id)=>{if(window.bridgeActive===id)window.bridgeActive=false;return {ok:true}},
 begin_gpt_bridge:async(id,target,browser)=>{window.nativeTarget=target;window.nativeBrowser=browser;window.bridgeActive=id;window.bridgePolls=0;return {ok:true,expires_in:600}},
 poll_gpt_bridge:async(id)=>{if(window.bridgeActive!==id)return {ok:false,error:"inactive"};window.bridgePolls++;if(window.bridgePolls<2)return {ok:true,pending:true};window.bridgeActive=false;return {ok:true,pending:false,count:2,text:"RDC-CONNECTIONS-V1\ndemo@example.com\nimport-demo@example.com",identity:{email:"gpt-new@example.test",workspace:"GPT 个人工作区（演示）",workspace_visible:true}}},
 cancel_gpt_bridge:async(id)=>{if(window.bridgeActive===id)window.bridgeActive=false;return {ok:true}},
 preview_gpt_import:async(text)=>({ok:true,rows:text.split("\n").filter(x=>x.includes("@")).map(email=>({email,registered:[a,b,c,...window.registered].includes(email),previous_state:window.records[email]?.state||"unknown"}))}),
 import_visible_gpt_connections:async(text,label,confirmed)=>{label=label||"gpt-new@example.test / GPT 个人工作区（演示）";if(!confirmed)return {ok:false,error:"请确认"};let n=0;const rows=text.split("\n").filter(x=>x.includes("@"));for(const email of rows){if(![a,b,c,...window.registered].includes(email)){window.registered.push(email);n++}window.records[email]={...window.records[email],state:"verified_manual",checked_at:"2026-12-31T11:00:00Z",imports:[{label,checked_at:"2026-12-31T11:00:00Z"}]}}return {ok:true,count:rows.length,registered:n,label}},

 get_accounts:async()=>({accounts:[{email:a,devices:[devices[0]],bound:[devices[0]],quota:q(a,68)},{email:b,devices:[devices[1]],bound:[devices[1]],quota:q(b,19,true)},{email:c,devices:[],bound:[],quota:{official_ok:false,account_email:c,auth_required:true,reason:"尚未授权额度"}},...window.registered.map(email=>({email,devices:[],bound:[],quota:{official_ok:false,account_email:email,auth_required:true}}))].filter(x=>!window.removed.includes(rec("account",x.email,"").id)).map(x=>({...x,gpt_connection:window.records[x.email]||{state:"unknown",label:""}}))}),
 register_account:async(email)=>{window.registered.push(email);return {ok:true,email}},
 browser_choices:async()=>({ok:true,browsers:[{id:"chrome",name:"Chrome"},{id:"msedge",name:"Edge"}]}),
 authorize_rdc_account:async(browser)=>{window.newBrowser=browser;window.registered.push("extra-demo@example.com");setTimeout(()=>window.__rdcOnNewAccount({ok:true,email:"extra-demo@example.com"}),50);return {ok:true,pending:true}},
 open_binding_page:async(target,browser)=>{(window.bindingPages??=[]).push([target,browser]);return {ok:true}},

 set_gpt_connection:async(email,state,label,confirmed)=>{if(state==="verified_manual"&&!confirmed)return {ok:false,error:"请先核对"};window.records[email]={state,label,checked_at:"2026-12-31T11:00:00Z"};return {ok:true}},
 activate_account:async(email,id)=>{window.switches.push([email,id]);return {ok:true}},
 refresh_all_quotas:async(scope)=>{window.refreshedScope=scope;setTimeout(()=>window.__rdcOnQuotaBatchUpdate({total:3,done:3,ok:2,skipped:1,failed:0,finished:true}),50);return {ok:true,pending:true,total:3}},
 get_logs:async()=>({file:"demo.log",lines:["[DEMO] 外部维护连接受保护。\n","[DEMO] 额度查询与远程连接分离。\n","[DEMO] 实际额度需要官方授权。\n"]}),
 refresh_quota:async()=>{window.guideMutations++;return {ok:true,mode:"pending"}},open_quota_login:async()=>{window.guideMutations++;return {ok:true,mode:"login"}}
}};
})();
'''
with sync_playwright() as p:
 browser=p.chromium.launch(headless=True, **({'executable_path':os.environ['RDC_TEST_CHROMIUM']} if os.environ.get('RDC_TEST_CHROMIUM') else {}))
 for color,size in [('light',(1180,820)),('dark',(1180,820)),('light',(880,820))]:
  w,h=size
  page=browser.new_page(viewport={"width":w,"height":h},device_scale_factor=1.5,color_scheme=color)
  errors=[];page.on("pageerror",lambda e:errors.append(str(e)))
  page.add_init_script(BRIDGE);page.goto(SOURCE.as_uri());page.evaluate("window.dispatchEvent(new Event('pywebviewready'))")
  page.wait_for_function("document.querySelector('#sumAccounts').textContent==='3'")
  for view,idx in [('Overview','01'),('Devices','11'),('Accounts','02'),('Relations','12'),('Diagnostics','03'),('Settings','04')]:
   if view=='Relations':
    page.locator('#navAccounts').click()
   elif view=='Diagnostics':
    page.locator('#navSettings').click()
   page.locator('#nav'+view).click()
   page.locator('#page'+view).wait_for(state='visible')
   assert page.locator('.top-nav button').count()==3
   assert page.locator('[role=tabpanel]:visible').count()==(0 if view in ('Settings','Diagnostics') else 1)
   if view=='Relations':
    assert page.locator('#navAccounts').get_attribute('aria-selected')=='true'
    assert not page.locator('#accountListPane').is_visible()
    assert page.locator('#importGpt').is_visible()
   elif view=='Diagnostics':
    assert page.locator('#navSettings').get_attribute('aria-pressed')=='true'
    assert not page.locator('#settingsPane').is_visible()
   elif view=='Accounts':
    assert page.locator('#accountListPane').is_visible()
    assert not page.locator('#pageRelations').is_visible()
   assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"),f'horizontal overflow {size} {view} {color}'
   if view=='Overview':
    assert page.locator('#advancedCurrent').evaluate("el => el.tagName === 'SECTION'")
    for control in ('#ovAccount','#ovDevice','#badgeRun','#btnStop','#btnRestart','#setupSteps'):
     assert page.locator(control).is_visible(), f"critical local control hidden: {control}"
    assert not page.locator('#ovDeviceId').is_visible()
    assert page.locator('.setup-row').count()==3
   if view=='Accounts':
    assert page.locator('.account-row').count()==3
    assert page.locator('.quota-block button[data-act=quota-login]').count()==0
    assert page.locator('.local-cell button').count()==0
    assert page.locator('#accountViewList').get_attribute('aria-pressed')=='true'
    page.locator('#accountViewCards').click()
    assert page.locator('#connections').evaluate("e=>e.classList.contains('card-view')")
    assert page.locator('.account-row').count()==3
    if color=='light' and w==1180:
     page.screenshot(path=OUT/'RDC-UX-Accounts-cards-light.png',full_page=True)
    page.locator('#accountViewList').click()
    assert page.locator('#accountViewList').get_attribute('aria-pressed')=='true'
    # Card layout intentionally replaces previous column-header alignment.
    assert page.locator('.account-row').first.bounding_box()["width"]>120
    assert page.locator('#connections').inner_text().count('% 剩余')==2
    page.locator('button[data-act=toggle-devices]').first.click()
    assert page.locator('.device-row:visible').count()==1
    assert page.locator('button[data-act=revoke]:visible').first.is_disabled()
    switch_buttons=page.locator('button[data-act=switch-account]:visible')
    assert switch_buttons.count()==2
    assert sorted(switch_buttons.evaluate_all("(els)=>els.map(e=>e.dataset.email)"))==['mac-demo@example.com','new-demo@example.com']
    assert all(switch_buttons.nth(i).is_disabled() for i in range(2))
    assert page.locator('.account-row.is-current button[data-act=switch-account]').count()==0
    if color=='light' and w==1180:
     page.screenshot(path=OUT/'RDC-RC15-06-Devices-expanded-light.png',full_page=True,animations='disabled')

    page.locator('button[data-act=toggle-devices]').first.click()
   if color=='light' and w==1180 or color=='dark' and w==1180 or w==880 and view=='Accounts':
    page.screenshot(path=OUT/f'RDC-RC15-{idx}-{view}-{color}-{w}.png',full_page=True,animations='disabled')
   if view=='Accounts' and color=='light' and w==1180:
    page.locator('#accountSearch').fill('MacBook')
    assert page.locator('.account-row').count()==2  # includes official remote devices as well as local profiles
    page.locator('#accountSearch').fill('')
    page.locator('#accountFilter').select_option('attention')
    assert page.locator('.account-row').count()==2
    page.locator('#accountFilter').select_option('all')
    page.evaluate("window.fixtureExternal=false")
    page.evaluate("refreshOverview()")
    page.locator('.account-row').filter(has_text='new-demo@example.com').locator('[data-act=switch-account]').click()
    assert page.locator('#authSelected').inner_text()=='new-demo@example.com'
    assert not page.locator('#authAccountField').is_visible()
    assert not page.locator('#authDeviceField').is_visible()
    page.locator('#authModal').wait_for(state='visible')
    page.screenshot(path=OUT/'RDC-RC15-05-Authorization-light.png',full_page=True)
    page.locator('#closeAuth').click()
    page.evaluate('window.fixtureExternal=true')
    page.evaluate('refreshOverview()')
   if view=='Settings':
    page.locator('#themeDark').click()
    assert page.locator('html').get_attribute('data-theme')=='dark'
    page.wait_for_function("window.frameThemes.at(-1)==='dark'")
    page.locator('#themeLight').click()
    page.wait_for_function("window.frameThemes.at(-1)==='light'")
    page.locator('#themeSystem').click()
    page.wait_for_function("window.frameThemes.at(-1)===(matchMedia('(prefers-color-scheme: dark)').matches?'dark':'light')")
   assert not errors, errors
  assert page.locator('#workspaceSelect option[value=""]').text_content()=='选择 GPT'
  page.locator('#navSettings').click()
  assert page.locator('#startupMinimized').is_checked()
  page.locator('#startupMinimized').uncheck()
  page.wait_for_function('window.startupSaves.length===1 && !document.querySelector("#startupMinimized").disabled')
  assert not page.locator('#startupMinimized').is_checked()
  page.locator('#startupMinimized').check()
  page.wait_for_function('window.startupSaves.length===2 && !document.querySelector("#startupMinimized").disabled')
  assert page.evaluate('window.startupSaves')==[False,True]
  page.locator('#installUpdate').wait_for(state='visible')
  page.once("dialog",lambda dialog:dialog.dismiss())
  page.locator('#installUpdate').click()
  assert page.evaluate('window.updatePrepares')==0
  page.once("dialog",lambda dialog:dialog.accept())
  page.locator('#installUpdate').click()
  page.wait_for_function('window.updatePrepares===1 && !document.querySelector("#installUpdate").disabled')
  assert '模拟校验失败' in page.locator('#updateStatus').inner_text()
  assert page.locator('#installUpdate').is_enabled()
  # Help describes situations, homepage owns one live checklist.
  page.locator('#guideToggle').click()
  assert page.locator('#guideModal').is_visible()
  assert page.locator('.help-case').count()==4
  assert page.locator('#settingsVersion').text_content()=='RDC Tools · 2.0.0-rc.15'
  assert not page.evaluate("(()=>{const ids=Array.from(document.querySelectorAll('[id]')).map(e=>e.id);return ids.filter((id,index)=>ids.indexOf(id)!==index)})()")
  assert page.evaluate("document.querySelector('.guide-panel').scrollWidth <= document.querySelector('.guide-panel').clientWidth")
  page.locator('#guideClose').focus();page.keyboard.press('Shift+Tab')
  assert page.locator('#guideProgress').evaluate("(e)=>document.activeElement===e")
  page.keyboard.press('Tab')
  assert page.locator('#guideClose').evaluate("(e)=>document.activeElement===e")
  page.screenshot(path=OUT/f'RDC-RC15-07-Guide-{color}-{w}.png',full_page=True,animations='disabled')
  page.locator('#guideProgress').click()
  assert page.locator('#pageOverview').is_visible() and not page.locator('#guideModal').is_visible()
  assert page.locator('.setup-row').count()==3
  page.locator('#workspaceSelect').select_option('GPT 演示工作区')
  assert page.locator('.setup-row.done').count()>=1
  assert page.locator('.setup-row').first.get_by_text('读取 GPT 账号与 RDC 关联').is_visible()
  assert not page.locator('.setup-row.done button').count()
  assert page.locator('#setupQuotaDetails').is_visible()
  page.locator('#setupQuotaDetails summary').click()
  assert page.locator('.setup-account').count()==2
  assert page.evaluate("window.guideMutations")==0
  assert not errors,errors
  if color=='light' and w==1180:
   page.locator('#navOverview').click()
   assert page.locator('#openLocalSwitch').is_disabled()
   assert "请先停止当前 RDC 客户端" in page.locator('#localSwitchHint').inner_text()
   page.locator('#workspaceSelect').select_option('GPT 演示工作区')
   assert 'GPT 演示工作区' in page.locator('#gptSummary').inner_text()
   page.locator('#navAccounts').click()
   assert 'GPT 演示工作区' in page.locator('#connections').inner_text()
   assert page.locator('.account-row').count()==3
   page.locator('#accountRdc').select_option('mac-demo@example.com')
   assert page.locator('.account-row').count()==1
   assert 'mac-demo@example.com' in page.locator('#connections').inner_text()
   page.locator('#accountRdc').select_option('')
   page.locator('#accountGpt').select_option('GPT 演示工作区')
   assert page.locator('.account-row').count()==2
   page.locator('#accountGpt').select_option('')
   page.locator('#navRelations').click()
   assert page.locator('#pageAccounts').is_visible()
   assert page.locator('#navAccounts').get_attribute('aria-selected')=='true'
   assert page.locator('#workspaceDetail').inner_text().find('关联账号')>=0
   assert '历史关联' in page.locator('#workspaceDetail').inner_text()
   assert page.locator('#workspaceCards .workspace-card').count()==2
   assert page.locator('#historyGptRecords').is_visible()
   assert not page.locator('#historyGptRecords').evaluate('(el)=>el.open')
   assert page.locator('#workspaceSelect option[value="旧版手填记录"]').count()==0
   page.locator('#historyGptRecords summary').first.click()
   assert '旧版手填记录' in page.locator('#historyGptList').inner_text()
   page.locator('#historyGptRecords summary').first.click()
   page.locator('#workspaceDetail [data-op=bind-gpt]').click()
   page.locator('#bindBrowser').select_option('chrome')
   assert not page.locator('#bindOpenGpt').is_visible()
   page.locator('#bindOpenRdc').click()
   page.locator('#bindOpenGpt').wait_for(state='visible')
   page.locator('#bindOpenGpt').click()
   page.locator('#bindVerify').wait_for(state='visible')
   assert page.evaluate('window.bindingPages')==[['rdc','chrome'],['gpt','chrome']]
   page.locator('#bindVerify').click()
   assert page.locator('#importModal').is_visible()
   assert page.evaluate('importRequestedLabel')=='GPT 演示工作区'
   page.locator('#nativeBrowser').wait_for(state='visible')
   assert page.locator('#nativeBrowser').input_value()=='chrome'
   page.locator('#closeImport').click()
   page.locator('#navAccountList').click()
   assert page.locator('#connections').is_visible()
   page.locator('#navDevices').click()
   page.locator('#deviceSyncGpt').click()
   assert page.locator('#opBody [data-op=sync-one-gpt]').count()==2
   assert page.locator('#opBody [data-op=sync-new-gpt]').count()==1
   page.locator('#opDismiss').click()
   page.locator('#deviceScope').select_option('all')
   assert page.locator('#deviceInventoryList .inventory-card').count()==4
   page.locator('#deviceRdc').select_option('mac-demo@example.com')
   assert page.locator('#deviceInventoryList .inventory-card').count()==1
   assert '待刷新' in page.locator('#deviceInventoryDetail').inner_text()
   assert '2天前' in page.locator('#deviceInventoryDetail').inner_text()
   page.locator('#deviceRefresh').click()
   page.wait_for_function("document.querySelector('#deviceBatchStatus').textContent.includes('刷新完成')")
   assert page.evaluate('window.refreshedScope')==['mac-demo@example.com']
   page.locator('#deviceRdc').select_option('')
   page.locator('#deviceGpt').select_option('第二 GPT（演示）')
   page.locator('#deviceRefresh').click()
   page.wait_for_function("document.querySelector('#deviceBatchStatus').textContent.includes('刷新完成')")
   assert page.evaluate('window.refreshedScope')==['new-demo@example.com']
   page.locator('#deviceGpt').select_option('')
   page.locator('#deviceScope').select_option('remote')
   assert page.locator('#deviceInventoryList .inventory-card').count()==3
   page.locator('#deviceSearch').fill('MacBook')
   assert page.locator('#deviceInventoryList .inventory-card').count()==2
   assert len(set(page.locator('#deviceInventoryList .device-identity').all_inner_texts()))==2
   page.locator('#deviceSearch').fill('33333333-3333-4333-8333-333333333333')
   assert page.locator('#deviceInventoryList .inventory-card').count()==1
   page.locator('#deviceScope').select_option('all')
   page.locator('#deviceSearch').fill('')
   page.locator('#deviceInventoryList .inventory-card').filter(has_text='在线').filter(has_text='MacBook').click()
   assert page.locator('#deviceInventoryDetail [data-op=command]').count()==1
   page.locator('#deviceInventoryDetail [data-op=command]').click()
   assert page.locator('#routePrompt').is_visible()
   assert '33333333-3333-4333-8333-333333333333' in page.locator('#routePrompt').input_value()
   assert '尚未执行' not in page.locator('#routePrompt').input_value()
   page.keyboard.press('Escape')
   assert page.locator('#deviceInventoryList .duplicate-marker').count()==2
   page.locator('#deviceInventoryDetail [data-op=group-suggested]').click()
   assert page.locator('.group-choice:checked').count()==2
   assert page.locator('#saveGroup').is_disabled()
   assert page.evaluate('window.fixtureGroup') is None
   page.locator('.device-name-edit summary').click()
   page.locator('#groupLabel').fill('演示Mac（确认同一电脑）')
   page.locator('#groupConfirm').check()
   assert page.locator('#saveGroup').is_enabled()
   page.locator('#saveGroup').click()
   page.locator('#opModal').wait_for(state='hidden')
   assert '演示Mac（确认同一电脑）' in page.locator('#deviceInventoryDetail').inner_text()
   assert page.locator('#deviceInventoryDetail .inventory-route').count()==2
   assert page.locator('#deviceInventoryList .duplicate-marker').count()==0
   assert page.evaluate('window.switches.length')==0
   page.screenshot(path=OUT/'RDC-RC15-13-Device-group-light.png',full_page=True)
   page.locator('#navAccounts').click()
   page.locator('#accountGpt').select_option('')
   assert page.locator('button[data-act=manual-gpt]').count()==0
   page.locator('#addAccount').click()
   page.locator('#quotaBrowser').wait_for(state='visible')
   page.locator('#quotaBrowser').select_option('msedge')
   assert page.locator('#registerModal input[type=email]').count()==0
   page.screenshot(path=OUT/'RDC-RC15-09-Register-account-light.png',full_page=True)
   page.locator('#saveRegister').click()
   page.locator('#registerModal').wait_for(state='hidden')
   page.wait_for_function("document.querySelector('#connections').innerText.includes('extra-demo@example.com')")
   assert page.evaluate('window.newBrowser')=='msedge'
   page.locator('#accountSearch').fill('')
   page.locator('#importGpt').click()
   assert page.locator('#importModal').is_visible()
   page.locator('#nativeBrowser').wait_for(state='visible')
   assert 'GPT' in page.locator('#beginGptBridge').inner_text()
   page.locator('#nativeBrowser').select_option('chrome')
   page.screenshot(path=OUT/'RDC-RC15-14-GPT-import-start-light.png',animations='disabled')
   page.locator('#beginGptBridge').click()
   page.locator('#importPreview').wait_for(state='visible')
   assert not page.locator('#importReadStage').is_visible()
   assert page.locator('#importReadAgain').is_visible()
   assert page.locator('#importGptEmail').inner_text()=='gpt-new@example.test'
   assert page.locator('#importIdentityFields input').count()==0
   assert page.locator('#importGptWorkspace').inner_text()=='GPT 个人工作区（演示）'
   assert page.locator('#manualImport,#importRaw,#gptModal').count()==0
   assert '2 个 RDC 账号' in page.locator('#bridgeStatus').inner_text()
   assert page.evaluate('window.nativeBrowser')=='chrome'
   assert page.evaluate('window.nativeTarget')=='identity'
   assert page.evaluate('window.readMode')=='native'
   assert page.locator('#nativeBrowser option[value="ego"]').count()==1
   assert 'import-demo@example.com' in page.locator('#importRows').inner_text()
   assert page.evaluate('Object.keys(window.records).length')==0
   page.locator('#importPreview').wait_for(state='visible')
   assert '1 个已登记' in page.locator('#importSummary').inner_text()
   assert '1 个新邮箱' in page.locator('#importSummary').inner_text()
   assert page.locator('#saveImport').is_disabled()
   page.locator('#importConfirm').check()
   assert page.locator('#saveImport').is_enabled()
   assert page.locator('#importRaw').count()==0
   page.screenshot(path=OUT/'RDC-RC15-15-GPT-import-return-light.png',animations='disabled')
   assert page.locator('#importText').count()==0
   assert page.locator('#saveImport').bounding_box()['y']+page.locator('#saveImport').bounding_box()['height']<=h
   page.screenshot(path=OUT/'RDC-RC15-10-GPT-import-light.png',animations='disabled')
   page.locator('#saveImport').click()
   page.locator('#importModal').wait_for(state='hidden')
   assert page.locator('#connections').inner_text().find('import-demo@example.com')>=0
   assert page.evaluate('window.records["demo@example.com"].imports[0].label')=='gpt-new@example.test / GPT 个人工作区（演示）'
   assert page.evaluate('window.switches.length')==0
   page.locator('#accountGpt').select_option('gpt-new@example.test / GPT 个人工作区（演示）')
   page.locator('#refreshAllQuota').click()
   page.wait_for_function("document.querySelector('#batchStatus').textContent.includes('刷新完成')")
   assert sorted(page.evaluate('window.refreshedScope'))==['demo@example.com','import-demo@example.com']
   assert page.evaluate('window.switches.length')==0
   # External guard remains in force; managed test fixture permits explicit one-target switch only.
   page.evaluate('window.fixtureExternal=false')
   page.evaluate('refreshOverview()')
   page.evaluate('buildRows()')
   page.on("dialog",lambda dialog: dialog.accept())
   page.locator('#navOverview').click()
   page.locator('#openLocalSwitch').click()
   assert '当前：demo@example.com' in page.locator('#opBody').inner_text()
   page.locator('[data-use-email="mac-demo@example.com"]').click()
   page.wait_for_function('window.switches.length===1')
   assert page.evaluate('window.switches[0]')==['mac-demo@example.com','22222222-2222-4222-8222-222222222222']
   # Removal from the real UI: current account protected, batch apply, persistent fixture, restore.
   page.locator('#navAccounts').click()
   page.locator('#accountGpt').select_option('')
   page.locator('#accountSearch').fill('')
   page.locator('#manageAccounts').click()
   assert page.locator('#opModal').is_visible()
   assert page.locator('.record-choice:disabled').count()==1
   page.locator('.op-route').filter(has_text='new-demo@example.com').locator('input').check()
   page.screenshot(path=OUT/'RDC-RC15-Record-management-light.png',full_page=True)
   page.locator('#recordApply').click()
   page.locator('#opModal').wait_for(state='hidden')
   assert page.locator('.account-row').filter(has_text='new-demo@example.com').count()==0
   page.locator('#navSettings').click()
   page.locator('#restoreRecords').click()
   page.locator('.record-choice').first.check()
   page.locator('#recordApply').click()
   page.locator('#opModal').wait_for(state='hidden')
   page.locator('#navAccounts').click()
   assert page.locator('.account-row').filter(has_text='new-demo@example.com').count()==1
   assert not errors, errors
  print('PASS' ,color,size,'6 navigation panels, no horizontal overflow, account grouping, independent quota states, device guard, theme, no page errors',flush=True)
  page.close()
 browser.close()
