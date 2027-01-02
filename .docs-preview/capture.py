import ast,pathlib
from playwright.sync_api import sync_playwright
root=pathlib.Path.cwd()
out=root/'docs-capture-output';out.mkdir(exist_ok=True)
tree=ast.parse((root/'tests/render_ui.py').read_text())
bridge=next(ast.literal_eval(n.value) for n in tree.body if isinstance(n,ast.Assign) and any(isinstance(x,ast.Name) and x.id=='BRIDGE' for x in n.targets))
bridge=bridge.replace('2.0.0-rc.15','2.0.4').replace("state:'available',latest:'2.0.0-rc.99',can_install:true","state:'current',latest:'2.0.4',current:'2.0.4',can_install:false")
bridge=bridge.replace('window.fixtureExternal=true','window.fixtureExternal=false').replace('"external":"ready"','"external":"online"').replace('stale,demo:true','stale,demo:false').replace('version:"2.0.4"','startup_network_gate_supported:true,version:"2.0.4"')
bridge+=r'''
window.registered.push("pending-demo@example.com");
window.pywebview.api.set_startup_wait_network=async()=>({ok:true});
window.pywebview.api.batch_auth_browsers=async()=>({ok:true,browsers:[{id:"chrome",name:"Chrome"},{id:"msedge",name:"Edge"}]});
window.pywebview.api.batch_pending_accounts=async()=>({ok:true,accounts:[{email:"new-demo@example.com",state:"unauthorized"},{email:"pending-demo@example.com",state:"unauthorized"}]});
'''
with sync_playwright() as p:
 b=p.chromium.launch(headless=True)
 for theme in ['light','dark']:
  page=b.new_page(viewport={'width':1180,'height':820},device_scale_factor=1.25,color_scheme=theme)
  page.route('**/*', lambda route: route.continue_() if route.request.url.startswith('file:') else route.abort())
  errors=[];page.on('pageerror',lambda e:errors.append(str(e)))
  page.add_init_script(bridge);page.goto((root/'web/index.html').as_uri())
  page.evaluate("window.dispatchEvent(new Event('pywebviewready'))")
  page.wait_for_function("document.querySelector('#sumAccounts').textContent==='4'")
  page.locator('#workspaceSelect').select_option('GPT 演示工作区')
  def shot(n, full=True):
   page.wait_for_timeout(250)
   assert page.evaluate('document.documentElement.scrollWidth<=innerWidth')
   assert not errors, errors
   page.screenshot(path=out/(n+'.png'),full_page=full,animations='disabled')
  if theme=='light':
   assert page.locator('#badgeRun').inner_text()=='在线';shot('01-console')
   page.locator('#openLocalSwitch').click();assert page.locator('#opModal').is_visible();shot('10-switch-local');page.locator('#opDismiss').click()
   page.locator('#navAccounts').click();shot('02-accounts')
   page.locator('#importGpt').click();page.locator('#nativeBrowser').wait_for(state='visible');page.locator('#nativeBrowser').select_option('chrome');page.locator('#beginGptBridge').click();page.locator('#importPreview').wait_for(state='visible');assert page.locator('#importGptEmail').inner_text()=='gpt-new@example.test';shot('09-gpt-read');page.locator('#closeImport').click()
   page.locator('#batchAuthOpen').click();page.locator('#batchPw0').wait_for(state='visible');assert page.locator('#batchPw0').get_attribute('type')=='password';assert page.locator('#batchPw0').input_value()=='';shot('03-batch-authorization')
   page.locator('#closeBatchAuth').click()
   page.locator('#navRelations').click();shot('04-gpt-relationships')
   page.locator('#navDevices').click();shot('05-device-center')
   page.locator('#navSettings').click();assert '2.0.4' in page.locator('#settingsVersion').inner_text();shot('06-settings')
   page.locator('#navOverview').click();page.locator('#guideToggle').click();assert page.locator('.help-case').count()==4;shot('07-help',False)
  else:
   page.locator('#navAccounts').click();page.locator('#accountViewCards').click();shot('08-accounts-dark')
  page.close()
 b.close()
print('CAPTURED',len(list(out.glob('*.png'))))
