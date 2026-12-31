"""Render RC5's actual front-end against an anonymous fixture, not a mock design.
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
let theme="system";
window.guideMutations=0;window.guideQuotaMode="demo";
window.pywebview={api:{
 get_config:async()=>({config:{theme,autostart_agent:true,desired_running:false},version:"2.0.0-rc.5"}),
 set_theme:async(mode)=>{theme=mode;return {ok:true}},
 set_keepalive:async()=>{window.guideMutations++;return {ok:true}},
 get_overview:async()=>({runtime:{running:true,state:"external",external:true,managed:false,email:a,device_id:i,proxy_ok:true,updated_at:"演示数据",data_dir:"独立测试数据"},device:{name:devices[0].name,device_id:i},quota:window.guideQuotaMode==="stale"?{...q(a,68,true),demo:false}:window.guideQuotaMode==="auth"?{account_email:a,auth_required:true}:q(a,68),usage:{by_day:{x:3,y:9}}}),
 get_devices:async()=>({devices}),
 get_accounts:async()=>({accounts:[{email:a,devices:[devices[0]],bound:[devices[0]],quota:q(a,68)},{email:b,devices:[devices[1]],bound:[devices[1]],quota:q(b,19,true)},{email:c,devices:[],bound:[],quota:{official_ok:false,account_email:c,auth_required:true,reason:"尚未授权额度"}}]}),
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
  for view,idx in [('Overview','01'),('Accounts','02'),('Diagnostics','03'),('Settings','04')]:
   page.locator('#nav'+view).click()
   page.locator('#page'+view).wait_for(state='visible')
   assert page.locator('[role=tabpanel]:visible').count()==1
   assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"),f'horizontal overflow {size} {view} {color}'
   if view=='Accounts':
    assert page.locator('.account-row').count()==3
    if w>880:
     for index in range(3):
      header=page.locator('.account-list-caption>span').nth(index).bounding_box()
      for row in page.locator('.account-main').all():
       cell=row.locator(':scope > *').nth(index).bounding_box()
       assert abs(header['x']-cell['x'])<2, (index,header,cell)

    assert page.locator('#connections').inner_text().count('% 剩余')==2
    page.locator('button[data-act=toggle-devices]').first.click()
    assert page.locator('.device-row:visible').count()==1
    assert page.locator('button[data-act=revoke]:visible').first.is_disabled()
    if color=='light' and w==1180:
     page.screenshot(path=OUT/'RDC-RC5-06-Devices-expanded-light.png',full_page=True,animations='disabled')

    page.locator('button[data-act=toggle-devices]').first.click()
   if color=='light' and w==1180 or color=='dark' and w==1180 or w==880 and view=='Accounts':
    page.screenshot(path=OUT/f'RDC-RC5-{idx}-{view}-{color}-{w}.png',full_page=True,animations='disabled')
   if view=='Accounts' and color=='light' and w==1180:
    page.locator('#accountSearch').fill('MacBook')
    assert page.locator('.account-row').count()==1
    page.locator('#accountSearch').fill('')
    page.locator('#accountFilter').select_option('attention')
    assert page.locator('.account-row').count()==2
    page.locator('#accountFilter').select_option('all')
    page.locator('#addAuth').click()
    page.locator('#authModal').wait_for(state='visible')
    page.screenshot(path=OUT/'RDC-RC5-05-Authorization-light.png',full_page=True)
    page.locator('#closeAuth').click()
   if view=='Settings':
    page.locator('#themeDark').click()
    assert page.locator('html').get_attribute('data-theme')=='dark'
    page.locator('#themeSystem').click()
   assert not errors, errors
  # Open real guide and verify status, focus, exact navigation, no state-changing action.
  page.locator('#guideToggle').click()
  assert page.locator('#guideModal').is_visible()
  assert page.locator('.guide-row').count()==7
  assert page.locator('#guideState-update').inner_text()=='当前 2.0.0-rc.5'
  assert page.locator('#settingsVersion').text_content()=='RDC Tools · 2.0.0-rc.5'
  assert not page.evaluate("(()=>{const ids=Array.from(document.querySelectorAll('[id]')).map(e=>e.id);return ids.filter((id,index)=>ids.indexOf(id)!==index)})()")
  assert page.locator('#guideState-account').inner_text()=='外部账号'
  assert page.locator('#guideState-device').inner_text()=='外部托管'
  assert page.locator('#guideState-keepalive').inner_text()=='外部托管'
  assert page.locator('#guideState-quota').inner_text()=='演示数据'
  assert page.locator('#guideState-proxy').inner_text()=='直连 · 可选'
  assert page.evaluate("document.querySelector('.guide-panel').scrollWidth <= document.querySelector('.guide-panel').clientWidth")
  page.locator('#guideClose').focus();page.keyboard.press('Shift+Tab')
  assert page.locator('#guideGo-update').evaluate("(e)=>document.activeElement===e")
  page.keyboard.press('Tab')
  assert page.locator('#guideClose').evaluate("(e)=>document.activeElement===e")
  page.screenshot(path=OUT/f'RDC-RC5-07-Guide-{color}-{w}.png',full_page=True,animations='disabled')
  page.keyboard.press('Escape')
  assert not page.locator('#guideModal').is_visible()
  assert page.locator('#guideToggle').evaluate("(e)=>document.activeElement===e")
  for key,target,focus in [('account','Accounts','connections'),('device','Accounts','connections'),('connection','Overview','currentTitle'),('quota','Overview','quotaTitle'),('keepalive','Settings','settingsKeepaliveTitle'),('proxy','Settings','editProxy'),('update','Settings','checkUpdate')]:
   page.locator('#guideToggle').click()
   page.locator('#guideGo-'+key).click()
   assert not page.locator('#guideModal').is_visible()
   assert page.locator('#page'+target).is_visible()
   assert page.locator('#'+focus).evaluate("(e)=>document.activeElement===e"), (key,focus)
  for mode,state,focus in [('stale','历史数据','btnQuotaRefresh'),('auth','待授权','btnQuotaLogin')]:
   page.evaluate("(mode)=>{window.guideQuotaMode=mode}",mode)
   page.evaluate("refreshOverview()")
   page.locator('#guideToggle').click()
   assert page.locator('#guideState-quota').inner_text()==state
   page.locator('#guideGo-quota').click()
   assert page.locator('#'+focus).evaluate("(e)=>document.activeElement===e"),(mode,focus)
  assert page.evaluate("window.guideMutations") == 0
  assert page.locator('#keepalive').is_disabled()
  assert not errors, errors
  print('PASS',color,size,'4 navigation panels, no horizontal overflow, account grouping, independent quota states, device guard, theme, no page errors',flush=True)
  page.close()
 browser.close()
