// Dependency-free UI logic regression test. This is a mocked DOM/bridge, not native WebView rendering.
'use strict';
const fs=require('fs'),path=require('path'),vm=require('vm'),assert=require('node:assert/strict');
const html=fs.readFileSync(path.join(__dirname,'../web/index.html'),'utf8');
const staticIds=[...html.split('<script>')[0].matchAll(/\sid="([^"]+)"/g)].map(x=>x[1]);assert.equal(new Set(staticIds).size,staticIds.length,'duplicate static id');
// Critical local connection controls are always visible, never behind a disclosure.
assert.match(html, /<section[^>]*id="advancedCurrent"/);
assert.doesNotMatch(html, /<details[^>]*id="advancedCurrent"/);
const localControls=html.slice(html.indexOf('id="advancedCurrent"'), html.indexOf('id="openLocalSwitch"'));
for(const id of ['btnStart','btnStop','btnRestart'])assert.match(localControls,new RegExp('id="'+id+'"'));
for(const id of ['ovDeviceId','badgeProxy','ovRuntime','ovUpdated'])assert.match(html.slice(html.indexOf('id="pageDiagnostics"')),new RegExp('id="'+id+'"'));
assert.doesNotMatch(localControls,/<summary\b|\shidden(?:[\s>]|=)/);
assert.match(html,/closest\('button\[data-inv\][^']*button\[data-use-email\]/,'local account selector must reach delegated handler');
const source=html.match(/<script>([\s\S]*?)<\/script>/)[1];
const els={};
function get(id){return els[id]??={id,hidden:false,disabled:false,checked:true,value:'0',open:false,textContent:'',innerHTML:'',style:{},className:'',dataset:{},classList:{toggle(){}},setAttribute(k,v){this[k]=v},removeAttribute(k){delete this[k]},focus(){},addEventListener(){},scrollTop:0,scrollHeight:100,clientHeight:100};}
const switchBtn=get('switchBtn');switchBtn.dataset.id='id2';
const revokeCurrent=get('revokeCurrent');revokeCurrent.dataset.id='id1';
const revokeOther=get('revokeOther');revokeOther.dataset.id='id2';
const switchAccountBtn=get('switchAccountBtn');
const mutations=['switchAccountBtn','btnStart','btnStop','btnRestart','addAuth','btnQuotaRefresh','keepalive','btnLogout','switchBtn','revokeCurrent','revokeOther'].map(get);
const doc={getElementById:get,querySelectorAll:s=>s==='button[data-act=activate]'?[switchBtn]:s==='button[data-act=switch-account]'?[switchAccountBtn]:s==='button[data-act=revoke]'?[revokeCurrent,revokeOther]:s.startsWith('button[data-act=quota-login]')?[get('btnQuotaRefresh'),get('btnQuotaLogin')]:s==='button.mutate'?mutations:[],addEventListener(){},body:{addEventListener(){}}};
let quota={official_ok:true,account_email:'a@example.test',remaining_percent:0};
let secondary={official_ok:true,account_email:'b@example.test',remaining_percent:42,stale:true};
let requestedEmail=null;const frameCalls=[];const themeMedia={matches:false,listener:null,addEventListener(name,fn){this.listener=fn}};
const beginBatchCalls=[];const batchStatusFinished={ok:true,operation_id:'batch-auth-fixture',mode:'password',browser:'auto',running:false,stopping:false,paused:false,finished:true,error:'',total:1,done:1,ok_count:1,failed:0,skipped:0,stopped:0,rows:[{email:'a@example.test',state:'done',detail:'已授权并同步额度与设备。'}]};
const api={
 sync_window_theme:async(mode)=>{frameCalls.push(mode);return {ok:true,supported:true,applied:true}},
 get_config:async()=>({config:{autostart_agent:true,desired_running:false},version:'2.0.0-rc.6'}),
 set_keepalive:async()=>({ok:true}),
 set_startup_minimized:async()=>({ok:true}),
 get_overview:async()=>({runtime:{running:true,state:'external',external:true,email:'a@example.test',device_id:'id1'},device:{name:'Test host',device_id:'id1'},quota,usage:{by_day:{x:3,y:9}}}),
 get_accounts:async()=>({accounts:[{email:'a@example.test',devices:[],bound:[],quota},{email:'b@example.test',devices:[],bound:[],quota:secondary}]}),
 get_devices:async()=>({devices:[{email:'a@example.test',device_id:'id1',name:'host',is_active:true,status:'authorized'},{email:'a@example.test',device_id:'id2',name:'host2',status:'authorized'}]}),
 get_logs:async()=>({file:'test',lines:['mock log']}),
 refresh_quota:async(email)=>{requestedEmail=email;return {ok:true,mode:'pending',account_email:email}},
 open_quota_login:async()=>({ok:true,mode:'login'}),browser_choices:async()=>({ok:true,browsers:[]}),
 batch_auth_browsers:async()=>({ok:true,browsers:[{id:'chrome',name:'Chrome'}]}),
 batch_pending_accounts:async()=>({ok:true,accounts:[{email:'c@example.test',state:'unauthorized'},{email:'d@example.test',state:'unread'}]}),
 begin_batch_rdc_authorization:async(mode,text,browser,confirmed)=>{beginBatchCalls.push({mode,text,browser,confirmed});return {ok:true,pending:true,operation_id:'batch-auth-fixture',total:Array.isArray(text)?text.length:text.trim().split(/\r?\n/).length}},
 batch_rdc_authorization_status:async id=>batchStatusFinished,
 stop_batch_rdc_authorization:async()=>({ok:true}),
};
['registerModal','gptModal','authModal','guideModal','importModal','opModal','batchAuthModal'].forEach(id=>get(id).hidden=true);
get('accountSearch').value='';
get('accountFilter').value='all';
get('accountSort').value='current';get('localFilter').value='all';get('accountGpt').value='';get('deviceGpt').value='';
const context={console,setTimeout,clearTimeout,setInterval,clearInterval,Date,document:doc,window:{pywebview:{api},matchMedia:()=>themeMedia,addEventListener(){}},navigator:{},confirm:()=>true};
vm.createContext(context);vm.runInContext(source,context);
const run=s=>vm.runInContext(s,context);
(async()=>{
 await run('refreshAll()');
 // A process does not prove official online; external ownership is separate.
 assert.equal(run("statusLabel({state:'external',running:true,external:true})[0]"),'运行中');
 assert.equal(run("statusLabel({state:'external',running:true,external:true,official_state:'offline'})[0]"),'离线');
 assert.equal(run("statusLabel({state:'external',running:true,external:true,official_state:'online'})[0]"),'在线');
 assert.match(run("connectionHelp({state:'external',running:true})"),/其他 RDC 程序管理/);
 assert.equal(run("statusLabel({state:'stopped',running:false,official_state:'online'})[0]"),'已停止');
 assert.equal(run("statusLabel({state:'online',running:true,managed:true,official_state:'offline'})[0]"),'在线');
 assert.equal(run("statusLabel({state:'reconnecting',running:true,managed:true,official_state:'online'})[0]"),'正在重连');
 assert.equal(run("statusLabel({state:'waiting_network',running:false})[0]"),'等待网络就绪');
 run("runtimeRender({runtime:{state:'waiting_network',running:false,email:'a@example.test'}})");assert.equal(els.btnStart.hidden,false);assert.equal(els.btnStop.hidden,false);assert.equal(els.btnStop.disabled,false);await run('refreshAll()');
 // Update discovery remains independently usable, including timeout and retry.
 api.check_for_update=async()=>({state:'available',current:'2.0.3',latest:'2.0.4',can_install:true});
 await run('scanUpdate(true)');assert.equal(els.updateBadge.hidden,false);
 assert.equal(els.updateBadge.textContent,'新版 2.0.4');
 assert.equal(els.installUpdate.hidden,false);assert.equal(els.checkUpdate.disabled,false);
 api.check_for_update=async()=>({state:'error',error_kind:'timeout',current:'2.0.3'});
 await run('scanUpdate(true)');assert.equal(els.updateBadge.hidden,false);
 assert.equal(els.updateBadge.textContent,'检查更新');assert.equal(els.openRelease.hidden,false);
 assert.equal(els.checkUpdate.disabled,false);assert.match(els.updateStatus.textContent,/超时/);
 await assert.rejects(run("updateWithDeadline(new Promise(()=>{}),10)"),/update-timeout/);
 api.check_for_update=async()=>({state:'current',current:'2.0.4',latest:'2.0.4'});
 await run('scanUpdate(true)');assert.match(els.updateStatus.textContent,/最新版本/);
 delete api.check_for_update;
 // Both directions and system-theme changes must update the native frame.
 run("applyTheme('dark')");await run("frameSyncPromise");assert.equal(frameCalls.at(-1),'dark');
 run("applyTheme('light')");await run("frameSyncPromise");assert.equal(frameCalls.at(-1),'light');
 run("applyTheme('system')");await run("frameSyncPromise");
 themeMedia.matches=true;themeMedia.listener();await run("frameSyncPromise");assert.equal(frameCalls.at(-1),'dark');
 themeMedia.matches=false;themeMedia.listener();await run("frameSyncPromise");assert.equal(frameCalls.at(-1),'light');

 assert.match(els.badgeRun.innerHTML,/运行中/);
 assert(els.btnStart.disabled&&els.btnStop.disabled&&els.btnRestart.disabled);
 assert(els.switchAccountBtn.disabled&&els.switchBtn.disabled&&els.revokeCurrent.disabled&&els.btnLogout.disabled);
 assert(!els.revokeOther.disabled);
 assert.match(els.qPct.textContent,/0% 剩余/);assert.match(els.qAlert.textContent,/已耗尽/);assert(!els.qAlert.hidden);assert.equal(els.qLocal.textContent,'12');
 assert.match(els.connections.innerHTML,/id1/);assert.match(els.connections.innerHTML,/id2/);
 assert.match(els.connections.innerHTML,/local-status/);
 assert.match(els.connections.innerHTML,/42% 剩余/);
 assert.match(els.connections.innerHTML,/上次额度/);
 assert.match(els.connections.innerHTML,/b@example.test/);assert.match(els.connections.innerHTML,/尚未读取关联/);
 run("showPage('Accounts')");assert(!els.pageAccounts.hidden&&els.pageOverview.hidden);
 run("setAccountView('cards')");assert.equal(els.accountViewCards['aria-pressed'],'true');assert.match(els.connections.innerHTML,/a@example.test/);run("setAccountView('list')");assert.equal(els.accountViewList['aria-pressed'],'true');
 run("showPage('Relations')");assert(!els.pageAccounts.hidden&&!els.pageRelations.hidden&&els.accountListPane.hidden);assert.equal(els.navAccounts['aria-selected'],'true');
 run("showPage('Accounts')");assert(!els.accountListPane.hidden&&els.pageRelations.hidden);
 run("showPage('Settings')");assert(!els.pageSettings.hidden&&els.pageAccounts.hidden&&!els.settingsPane.hidden);
 get('accountSearch').value='host2';run('buildRows()');assert.match(els.connections.innerHTML,/a@example.test/);assert(!els.connections.innerHTML.includes('b@example.test'));
 get('accountSearch').value='';get('accountFilter').value='attention';run('buildRows()');assert.match(els.connections.innerHTML,/b@example.test/);
 get('accountFilter').value='all';run('buildRows()');
 run("expandedAccounts.add('a@example.test');buildRows()");assert.match(els.connections.innerHTML,/收起/);

 assert(els.keepalive.checked&&els.keepalive.disabled);
 assert(els.startupMinimized.checked&&!els.startupMinimized.disabled);
 run("guideConfig.autostart_agent=false;renderControls()");assert(els.startupMinimized.disabled);
 run("guideConfig.autostart_agent=true;renderControls()");assert(!els.startupMinimized.disabled);
 // Homepage fresh/partial progress is derived from the selected real relation.
 run("openGuide()");assert(!els.guideModal.hidden);run("closeGuide()");assert(els.guideModal.hidden);
 run("workspaceRecords=[{label:'GPT A',identity:{email:'gpt-a@example.test',confirmed:true,source:'browser_visible'},latest:['a@example.test','b@example.test'],historical:[]}];workspaceScope='GPT A';rt={email:'a@example.test',state:'online',running:true,managed:true};overviewKnown=true;quotaCurrent={official_ok:true,account_email:'a@example.test',remaining_percent:0};accounts[1].quota.auth_required=true;renderSetup()");
 assert.equal(run("setupModel()[0].done"),true);
 assert.equal(run("setupModel().length"),3);
 assert.equal(run("setupModel()[1].detail"),'1/2 个已授权');
 assert.equal(run("setupModel()[1].done"),false);
 assert.equal(run("setupModel()[2].done"),true);
 assert.equal(run("localState('a@example.test')"),'正在使用');
 assert.equal(run("localState('b@example.test')"),'未连接');
 run("rt={email:'a@example.test',state:'offline',running:true};inventory=[]");
 assert.equal(run("localState('a@example.test')"),'未连接');
 assert.equal(run("setupModel()[2].done"),false);
 run("overviewKnown=false;workspaceScope=''");
 assert.equal(run("localState('a@example.test')"),'—');
 assert.equal(run("setupModel()[0].done"),false);
 run("inventory=[{id:'a',name:' Office-PC ',routes:[{email:'a@example.test',name:'Office-PC',device_id:'id1'}]},{id:'b',name:'office-pc',routes:[{email:'b@example.test',name:'OFFICE-PC',device_id:'id2'}]},{id:'c',name:'Other PC',routes:[{email:'a@example.test',name:'Other PC',device_id:'id3'}]},{id:'d',name:'未命名设备',routes:[{email:'a@example.test',name:'未命名设备'}]},{id:'e',name:'未命名设备',routes:[{email:'b@example.test',name:'未命名设备'}]}]");
 assert.equal(run("sameNameCandidates(inventory[0]).map(x=>x.id).join(',')"),'b');
 assert.equal(run("sameNameCandidates(inventory[3]).length"),0);
 run("inventory=[]");
 run("closeGuide();workspaceRecords=[];workspaceScope=''");
 await run("refreshAll()");

 run("renderQuota({official_ok:true,account_email:'b@example.test',remaining_percent:90},{})");
 assert.equal(els.qPct.textContent,'—');assert.match(els.qDetail.textContent,/请刷新当前账号额度/);
 run("runtimeRender({runtime:{running:true,state:'starting',email:'a@example.test',managed:true}})");
 assert.match(els.badgeRun.innerHTML,/正在启动/);assert(els.btnRestart.disabled);assert(!els.btnStop.disabled);
 run("runtimeRender({runtime:{running:true,state:'connecting',email:'a@example.test',managed:true}})");
 assert.match(els.badgeRun.innerHTML,/正在连接远控/);assert(!els.btnStop.disabled);
 run("runtimeRender({runtime:{running:true,state:'ready',email:'a@example.test',managed:true}})");
 assert.match(els.badgeRun.innerHTML,/连接中/);assert(!els.badgeRun.className.includes(' ok'));
 run("runtimeRender({runtime:{running:true,state:'online',email:'a@example.test',managed:true}})");
 assert.match(els.badgeRun.innerHTML,/在线/);
 let calls=0;context.delayAction=()=>new Promise(resolve=>{calls++;setTimeout(()=>resolve({ok:true}),30)});
 let results=await Promise.all([run("mutate('Test',delayAction,'Done',{refresh:false})"),run("mutate('Test',delayAction,'Done',{refresh:false})")]);
 assert.equal(calls,1);assert.equal(results[1],null);assert.equal(els.message.textContent,'Done');
 await run("mutate('Test',async()=>({ok:false,error:'rollback'}),'wrong success',{refresh:false})");
 assert.match(els.message.textContent,/rollback/);assert.match(els.message.className,/error/);
 run("showAuth('','a@example.test')");assert(!els.authModal.hidden);assert(els.authProgress.hidden);assert(!els.authPick.hidden);
 run('closeAuthModal()');assert(els.authModal.hidden);
 get('diagnostics').open=true;get('logFollow').checked=false;
 await run('refreshLogs()');assert(!get('logBox').textContent.includes('mock log'));
 await run('refreshLogs(true)');assert.equal(els.logBox.textContent,'mock log');
 run("showPage('Diagnostics')");assert(!els.pageSettings.hidden&&!els.pageDiagnostics.hidden&&els.settingsPane.hidden);assert.equal(els.navSettings['aria-pressed'],'true');
 run("showPage('Settings')");assert(!els.settingsPane.hidden&&els.pageDiagnostics.hidden);

 // Real relationships are independent, many-to-many, and never inferred from names.
 const multi={accounts:[{email:'a@example.test',devices:[],bound:[],quota},{email:'b@example.test',devices:[],bound:[],quota:secondary}],devices:[],workspaces:[
 {label:'g1',identity:{email:'gpt1@example.test',confirmed:true,source:'browser_visible'},display:'gpt1@example.test',latest:['a@example.test','b@example.test'],historical:[],checked_at:'2027-01-01T10:00:00Z'},
 {label:'g2',identity:{email:'gpt2@example.test',confirmed:true,source:'browser_visible'},display:'gpt2@example.test',latest:['a@example.test'],historical:['b@example.test'],checked_at:'2027-01-01T10:01:00Z'},
 {label:'g3',identity:{email:'gpt3@example.test',confirmed:true,source:'browser_visible'},display:'gpt3@example.test',latest:['b@example.test'],historical:[],checked_at:'2027-01-01T10:01:00Z'},
 {label:'old',identity:{email:'old@example.test',confirmed:true,source:'legacy_manual'},latest:['a@example.test'],historical:[]}
 ],inventory:[{id:'multi',name:'Mac physical',status:'online',routes:[
 {key:'a|id-a',email:'a@example.test',device_id:'id-a',name:'Mac physical',status:'online',quota_state:'fresh',quota_percent:31},
 {key:'b|id-b',email:'b@example.test',device_id:'id-b',name:'Mac physical',status:'online',quota_state:'fresh',quota_percent:67}
 ]}]};
 let snapCalls=0;api.get_relationship_snapshot=async()=>{snapCalls++;return {...multi,ok:true}};
 await run("refreshRelations(true)");assert.equal(snapCalls,1);
 assert.equal(run("gptLabels('a@example.test').join(',')"),'g1,g2');
 assert.equal(run("gptLabels('b@example.test').join(',')"),'g1,g3');
 assert.equal(run("deviceGptLabels(inventory[0]).length"),3);
 get('deviceSearch').value='';get('deviceScope').value='all';get('deviceState').value='all';get('deviceRdc').value='';get('deviceGpt').value='';
 run("selectedInventory='multi';renderDeviceCenter()");
 assert.match(els.deviceInventoryList.innerHTML,/2 个 RDC 账号 · 3 个 GPT/);
 assert.match(els.deviceInventoryDetail.innerHTML,/gpt1@example.test/);
 assert.match(els.deviceInventoryDetail.innerHTML,/gpt2@example.test/);
 assert.doesNotMatch(els.deviceInventoryDetail.innerHTML,/old@example.test/);
 // Both filters must match the same RDC route, not separate routes of one device.
 get('deviceRdc').value='b@example.test';get('deviceGpt').value='g2';run('renderDeviceCenter()');
 assert.doesNotMatch(els.deviceInventoryList.innerHTML,/Mac physical/);
 get('deviceRdc').value='';run('renderDeviceCenter()');assert.match(els.deviceInventoryDetail.innerHTML,/a@example.test/);assert.doesNotMatch(els.deviceInventoryDetail.innerHTML,/b@example.test/);
 assert.match(els.deviceInventoryDetail.innerHTML,/gpt2@example.test/);
 get('deviceGpt').value='';run("workspaceScope='g1';renderDeviceCenter();openRoute(inventory[0],inventory[0].routes[0],false)");
 assert.equal(els.opTitle.textContent,'选择用于远控的 GPT');assert.match(els.opBody.innerHTML,/gpt1@example.test/);assert.match(els.opBody.innerHTML,/gpt2@example.test/);
 assert.doesNotMatch(els.opBody.innerHTML,/gpt3@example.test/);
 run("closeOp();openRoute(inventory[0],inventory[0].routes[0],false,'g2')");
 assert.match(els.opBody.innerHTML,/GPT：gpt2@example.test/);
 assert.doesNotMatch(els.opBody.innerHTML,/GPT：gpt1@example.test/);
 assert.equal(run("workspaceScope"),'g1');
 run("closeOp();openGptSync()");assert.match(els.opBody.innerHTML,/gpt1@example.test/);assert.match(els.opBody.innerHTML,/gpt2@example.test/);assert.match(els.opBody.innerHTML,/读取其他 GPT 账号/);
 run("closeOp()");
 // A transient read failure cannot erase previously verified local metadata.
 api.get_relationship_snapshot=async()=>{throw Error('fixture read failed')};
 await run("refreshRelations(true)");
 assert.equal(run("gptLabels('a@example.test').join(',')"),'g1,g2');assert.equal(run("inventoryKnown"),false);
 assert.match(els.inventoryHint.textContent,/上次读取/);
 delete api.get_relationship_snapshot;
 run("workspaceRecords=[];workspaceScope='';inventory=[]");await run('refreshAll()');
 // A manual refresh first displays pending, then consumes the verified callback once.
 quota={official_ok:true,account_email:'b@example.test',remaining_percent:90};
 await run('quotaRefresh(false)');assert.match(els.message.className,/busy/);
 await run('window.__rdcOnQuotaUpdate()');assert.match(els.message.className,/error/);assert.equal(els.qPct.textContent,'—');
 quota={official_ok:true,account_email:'a@example.test',remaining_percent:17,stale:false};
 await run('quotaRefresh(false)');assert.match(els.message.className,/busy/);
 await run('window.__rdcOnQuotaUpdate()');assert.match(els.message.className,/success/);assert.match(els.qPct.textContent,/17% 剩余/);
 await run("quotaRefresh(false,'b@example.test')");
 assert.equal(requestedEmail,'b@example.test');
 secondary={official_ok:true,account_email:'b@example.test',remaining_percent:31,stale:false};
 await run("window.__rdcOnQuotaUpdate('a@example.test')");
 assert.match(els.message.className,/busy/);
 await run("window.__rdcOnQuotaUpdate('b@example.test')");
 assert.match(els.message.className,/success/);
 assert.match(els.connections.innerHTML,/31% 剩余/);
 assert.match(els.qPct.textContent,/17% 剩余/);
 run("message('Different operation','success')");await run('window.__rdcOnQuotaUpdate()');assert.equal(els.message.textContent,'Different operation');
 assert.equal(run(`countdown({official_ok:true,source:'official',fetched_at:'2026-12-31T22:00:00Z'},Date.parse('2027-01-01T01:00:00Z'))`),'重置时间已到 · 待刷新');
 assert.equal(run(`quotaTone({stale:true},100)`),'stale');
 assert.equal(run(`quotaTone({},0)`),'zero');
 assert.equal(run(`quotaTone({},19)`),'low');
 // No completion event arrives: receipt is distinct from final identity verification.
 api.quota_authorization_status=async id=>({operation_id:id,kind:'refresh',email:'a@example.test',running:true,phase:'verifying'});
 api.open_quota_login=async()=>({ok:true,operation_id:'fixture'});
 await run("quotaRefresh(true,'a@example.test')");
 await new Promise(resolve=>setTimeout(resolve,30));
 assert.match(els.message.textContent,/正在核对 RDC 账号/);
 assert.equal(run("quotaManualPending"),true);
 await run("window.__rdcOnQuotaUpdate('a@example.test',true)");
 assert.equal(run("quotaManualPending"),true);
 run("clearTimeout(quotaReadbackTimer)");
 api.quota_authorization_status=async id=>({operation_id:id,kind:'refresh',email:'a@example.test',running:false,phase:'failed',ok:false,error:'账号核对超时'});
 await run("pollQuotaReadback('fixture',true)");
 assert.equal(run("quotaManualPending"),false);
 assert.match(els.message.textContent,/账号核对超时/);
 assert.equal(els.btnQuotaLogin.disabled,false);
 // Successful readback for new account with no callback event.
 run("quotaReadback=true;quotaReadbackId='new-fixture';quotaDiscover=true;quotaManualPending=true");
 api.quota_authorization_status=async id=>({operation_id:id,kind:'new',email:'a@example.test',running:true,phase:'devices',ok:true,verified:true});
 const realOverview=api.get_overview;let releaseOverview;
 api.get_overview=()=>new Promise(resolve=>{releaseOverview=()=>realOverview().then(resolve)});
 const earlyPoll=run("pollQuotaReadback('new-fixture',true)");
 try{
  await new Promise(resolve=>setTimeout(resolve,15));
  assert.equal(typeof releaseOverview,'function'); // overview deliberately blocked
  assert.match(els.message.textContent,/已授权 a@example.test，正在后台同步设备/);
  assert.match(els.message.className,/success/);
  assert.equal(run("quotaManualPending"),true); // second query remains serialized
 }finally{api.get_overview=realOverview;if(releaseOverview)releaseOverview()}
 await earlyPoll;
 run("clearTimeout(quotaReadbackTimer)");
 api.quota_authorization_status=async id=>({operation_id:id,kind:'new',email:'a@example.test',running:false,phase:'done',ok:true});
 await run("pollQuotaReadback('new-fixture',true)");
 assert.equal(run("quotaManualPending"),false);
 assert.match(els.message.textContent,/已授权读取 a@example.test/);
 assert.doesNotMatch(html,/id="batchAuthorize"/);
 assert.match(html,/id="batchAuthOpen"[^>]*>批量授权/);
 assert.match(html,/id="batchAuthModal"/);
 // 批量授权（B 路线自动登录 / C 路线备用）：确认、提交、进度、暂停、停止与关闭。
 get('batchAuthText').value='';get('batchAuthConfirm').checked=false;run("batchAuthMode='password';batchModeUI()");
 assert.equal(els.batchAuthStart.disabled,true);
 await run("openBatchAuth()");assert.equal(els.batchAuthModal.hidden,false);
 await run("loadBatchBrowsers()");assert.equal(get('batchBrowser').value,'chrome');
 assert.equal(els.batchBrowserRow.hidden,false);
 assert.equal(els.batchKnownPanel.hidden,false);assert.equal(els.batchTextRow.hidden,true);
 assert.match(els.batchKnownRows.innerHTML,/c@example\.test/);
 assert.match(els.batchKnownRows.innerHTML,/type="password"/);
 assert.doesNotMatch(els.batchKnownRows.innerHTML,/a@example\.test/);
 get('batchPw0').value='  synthetic,| pass  ';get('batchPw1').value='';get('batchAuthConfirm').checked=true;run('updateBatchStart()');
 assert.equal(els.batchAuthStart.disabled,false);
 await run('startBatchAuth()');
 assert.equal(beginBatchCalls.at(-1).mode,'password');assert.equal(beginBatchCalls.at(-1).confirmed,true);assert.equal(beginBatchCalls.at(-1).browser,'chrome');
 assert.equal(beginBatchCalls.at(-1).text.length,1);
 assert.equal(beginBatchCalls.at(-1).text[0].email,'c@example.test');
 assert.equal(beginBatchCalls.at(-1).text[0].password,'  synthetic,| pass  ');
 assert.equal(get('batchPw0').value,'');assert.equal(get('batchPw1').value,'');
 assert.equal(get('batchAuthText').value,'');assert.equal(run('batchAuthPending'),true);
 assert.equal(els.batchAuthStop.hidden,false);assert.equal(els.batchAuthStart.disabled,true);
 await run(`window.__rdcOnBatchAuthUpdate({ok:true,operation_id:'batch-auth-fixture',mode:'password',running:true,stopping:false,paused:false,finished:false,error:'',total:2,done:0,ok_count:0,failed:0,skipped:0,stopped:0,rows:[{email:'a@example.test',state:'running',detail:'正在打开官方授权页并自动登录…'},{email:'b@example.test',state:'waiting',detail:''}]})`);
 assert.match(els.batchSummary.textContent,/已完成 0 \/ 2/);
 assert.match(els.batchRows.innerHTML,/a@example\.test/);assert.match(els.batchRows.innerHTML,/进行中/);assert.equal(els.batchPaused.hidden,true);
 assert.equal(run('batchAuthPending'),true);
 await run(`window.__rdcOnBatchAuthUpdate({ok:true,operation_id:'batch-auth-fixture',mode:'password',running:false,stopping:false,paused:false,finished:true,error:'',total:2,done:2,ok_count:1,failed:1,skipped:0,stopped:0,rows:[{email:'a@example.test',state:'done',detail:'已授权并同步额度与设备。'},{email:'b@example.test',state:'failed',detail:'账号或密码不正确，未授权。'}]})`);
 assert.equal(run('batchAuthPending'),false);
 assert.match(els.batchSummary.textContent,/完成 1 \/ 2/);
 assert.match(els.batchRows.innerHTML,/已完成/);assert.match(els.batchRows.innerHTML,/失败/);
 assert.match(els.message.textContent,/未完成 1/);assert.match(els.message.className,/warn/);
 assert.equal(els.batchAuthStop.hidden,true);
 // 暂停：错误提示展示，未轮到的账号标为未执行。
 run("batchAuthId='batch-auth-paused';batchAuthPending=true;batchAuthState=null;batchAuthNotifiedId=''");
 await run(`window.__rdcOnBatchAuthUpdate({ok:true,operation_id:'batch-auth-paused',mode:'password',running:false,stopping:false,paused:true,finished:true,error:'需要人工介入，批量授权已暂停。',total:2,done:1,ok_count:0,failed:1,skipped:0,stopped:0,rows:[{email:'a@example.test',state:'needs_user',detail:'需要人工处理'},{email:'b@example.test',state:'waiting',detail:'已暂停，未执行。'}]})`);
 assert.equal(els.batchPaused.hidden,false);assert.match(els.batchPaused.textContent,/暂停/);
 assert.match(els.batchRows.innerHTML,/需人工处理/);assert.match(els.batchRows.innerHTML,/未执行/);
 assert.match(els.message.className,/error/);assert.equal(run('batchAuthPending'),false);
 // C 路线：仅邮箱列表，隐藏浏览器选择，使用系统默认浏览器。
 run("setBatchMode('assisted')");get('batchAuthText').value='a@example.test\nb@example.test';get('batchAuthConfirm').checked=true;run('updateBatchStart()');
 assert.equal(els.batchBrowserRow.hidden,true);assert.equal(run('batchAuthMode'),'assisted');
 await run('startBatchAuth()');
 assert.equal(beginBatchCalls.at(-1).mode,'assisted');assert.equal(beginBatchCalls.at(-1).browser,'default');assert.equal(beginBatchCalls.at(-1).confirmed,true);
 assert.equal(get('batchAuthText').value,'');assert.equal(run('batchAuthPending'),true);
 run("clearTimeout(batchAuthTimer);batchAuthTimer=null;batchAuthPending=false;batchAuthId='';batchAuthNotifiedId=''");
 get('batchAuthText').value='';run('closeBatchAuth()');assert.equal(els.batchAuthModal.hidden,true);
 // Existing batch refresh also completes through readback when the event is lost.
 run("quotaRefreshBatchTracking=true;quotaRefreshBatchId='batch-fixture';quotaBatchPending=true");
 api.quota_batch_refresh_status=async id=>({operation_id:id,total:2,done:2,ok:1,skipped:1,failed:0,finished:true});
 await run("pollQuotaRefreshBatch('batch-fixture')");
 assert.equal(run("quotaBatchPending"),false);
 assert.match(els.batchStatus.textContent,/刷新完成/);
 // Do not consume or clear a completed native authorization before updating UI.
 let clearCalls=0;api.clear_auth_status=async()=>{clearCalls++;throw Error('lost acknowledgment')};
 api.get_auth_status=async()=>({ok:true,state:'success',email:'a@example.test',device_id:'id1'});
 run("authPending=true;authPolling=false;authEpoch++;authDeadline=Date.now()+10000");
 await run("pollAuth(authEpoch)");
 assert.equal(clearCalls,0);assert.equal(run("authPending"),false);
 assert.match(els.message.textContent,/授权成功/);
 // Mac uses native reading first, with the one-time permission named up front.
 run("bridgePending=false;nativeIsMac=true;nativePermission=false;nativeBrowserIds=new Set(['chrome'])");
 get('nativeBrowser').value='chrome';run('updateImportBrowserHint()');
 assert.match(els.bridgeStatus.textContent,/辅助功能/);assert.equal(els.helperSetup.open,false);
 assert.match(els.beginGptBridge.textContent,/授权辅助功能并读取/);
 run("nativePermission=true;updateImportBrowserHint()");
 assert.match(els.bridgeStatus.textContent,/无需安装浏览器助手/);assert.equal(els.helperSetup.open,false);
 get('nativeBrowser').value='default';run('updateImportBrowserHint()');
 assert.equal(els.helperSetup.open,true);assert.match(els.bridgeStatus.textContent,/需要浏览器助手/);
 console.log('PASS: external process protections, local-ready vs official-online, quota zero and account identity, manual quota callback, recent usage, unified device list, keepalive, mutation serialization, persistent errors, authorization wizard, paused logs.');
})().catch(e=>{console.error(e);process.exitCode=1});
