// Dependency-free UI logic regression test. This is a mocked DOM/bridge, not native WebView rendering.
'use strict';
const fs=require('fs'),path=require('path'),vm=require('vm'),assert=require('node:assert/strict');
const html=fs.readFileSync(path.join(__dirname,'../web/index.html'),'utf8');
const staticIds=[...html.split('<script>')[0].matchAll(/\sid="([^"]+)"/g)].map(x=>x[1]);assert.equal(new Set(staticIds).size,staticIds.length,'duplicate static id');
// Critical local connection controls are always visible, never behind a disclosure.
assert.match(html, /<section[^>]*id="advancedCurrent"/);
assert.doesNotMatch(html, /<details[^>]*id="advancedCurrent"/);
const localControls=html.slice(html.indexOf('id="advancedCurrent"'), html.indexOf('id="openLocalSwitch"'));
for(const id of ['ovDeviceId','badgeProxy','ovRuntime','ovUpdated','btnStart','btnStop','btnRestart'])assert.match(localControls,new RegExp('id="'+id+'"'));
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
const api={
 sync_window_theme:async(mode)=>{frameCalls.push(mode);return {ok:true,supported:true,applied:true}},
 get_config:async()=>({config:{autostart_agent:true,desired_running:false},version:'2.0.0-rc.6'}),
 set_keepalive:async()=>({ok:true}),
 get_overview:async()=>({runtime:{running:true,state:'external',external:true,email:'a@example.test',device_id:'id1'},device:{name:'Test host',device_id:'id1'},quota,usage:{by_day:{x:3,y:9}}}),
 get_accounts:async()=>({accounts:[{email:'a@example.test',devices:[],bound:[],quota},{email:'b@example.test',devices:[],bound:[],quota:secondary}]}),
 get_devices:async()=>({devices:[{email:'a@example.test',device_id:'id1',name:'host',is_active:true,status:'authorized'},{email:'a@example.test',device_id:'id2',name:'host2',status:'authorized'}]}),
 get_logs:async()=>({file:'test',lines:['mock log']}),
 refresh_quota:async(email)=>{requestedEmail=email;return {ok:true,mode:'pending',account_email:email}},
 open_quota_login:async()=>({ok:true,mode:'login'}),
};
['registerModal','gptModal','authModal','guideModal','importModal','opModal'].forEach(id=>get(id).hidden=true);
get('accountSearch').value='';
get('accountFilter').value='all';
get('accountSort').value='current';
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
 assert.match(els.connections.innerHTML,/当前账号/);
 assert.match(els.connections.innerHTML,/42% 剩余/);
 assert.match(els.connections.innerHTML,/待刷新/);
 assert.match(els.connections.innerHTML,/b@example.test/);assert.match(els.connections.innerHTML,/未导入关联/);
 run("showPage('Accounts')");assert(!els.pageAccounts.hidden&&els.pageOverview.hidden);
 run("setAccountView('cards')");assert.equal(els.accountViewCards['aria-pressed'],'true');assert.match(els.connections.innerHTML,/a@example.test/);run("setAccountView('list')");assert.equal(els.accountViewList['aria-pressed'],'true');
 run("showPage('Relations')");assert(!els.pageAccounts.hidden&&!els.pageRelations.hidden&&els.accountListPane.hidden);assert.equal(els.navAccounts['aria-selected'],'true');
 run("showPage('Accounts')");assert(!els.accountListPane.hidden&&els.pageRelations.hidden);
 run("showPage('Settings')");assert(!els.pageSettings.hidden&&els.pageAccounts.hidden&&!els.settingsPane.hidden);
 get('accountSearch').value='host2';run('buildRows()');assert.match(els.connections.innerHTML,/a@example.test/);assert(!els.connections.innerHTML.includes('b@example.test'));
 get('accountSearch').value='';get('accountFilter').value='attention';run('buildRows()');assert.match(els.connections.innerHTML,/b@example.test/);
 get('accountFilter').value='all';run('buildRows()');
 run("expandedAccounts.add('a@example.test');buildRows()");assert.match(els.connections.innerHTML,/收起更多操作/);

 assert(els.keepalive.checked&&els.keepalive.disabled);
 // Guide is a read-only index. Unverified/optional/external states must not imply missing authorization.
 run("openGuide()");assert(!els.guideModal.hidden);
 assert.match(els['guideState-account'].textContent+els['guideState-account'].innerHTML,/已添加/);
 assert.match(els['guideState-keepalive'].innerHTML,/本工具无法管理此连接/);
 assert.match(els['guideState-device'].innerHTML,/查看授权/);
 assert.match(els['guideState-update'].innerHTML,/2\.0\.0-rc\.6/);assert.equal(els.settingsVersion.textContent,'RDC Tools · 2.0.0-rc.6');
 run("jumpGuide('keepalive')");assert(els.guideModal.hidden&&!els.pageSettings.hidden&&els.keepalive.disabled);
 run("overviewKnown=false;relationsKnown=false;configKnown=false");
 assert.equal(run("guideModel().account.label"),'加载中');
 assert.equal(run("guideModel().device.label"),'加载中');assert.equal(run("guideModel().connection.label"),'加载中');
 assert.equal(run("guideModel().keepalive.label"),'加载中');assert.equal(run("guideModel().quota.label"),'未查询');
 run("overviewKnown=true;relationsKnown=true;configKnown=true;rt={email:'a@example.test',device_id:'id1',state:'online',running:true,managed:true,proxy_ok:true};guideConfig={autostart_agent:false};devices[0].token_state='valid';quotaCurrent={official_ok:true,account_email:'a@example.test',remaining_percent:0}");
 assert.equal(run("guideModel().device.label"),'本机已授权');
 assert.equal(run("guideModel().quota.label"),'已更新');assert.equal(run("guideModel().proxy.label"),'直连，无需代理');
 assert.equal(run("guideModel().keepalive.label"),'未开启自动启动');
 run("quotaCurrent.stale=true");assert.equal(run("guideModel().quota.label"),'待刷新');
 run("quotaCurrent.auth_required=true");assert.equal(run("guideModel().quota.label"),'需额度授权');
 run("quotaCurrent={official_ok:true,account_email:'b@example.test',remaining_percent:50}");assert.equal(run("guideModel().quota.label"),'未查询');
 run("rt={state:'stopped',running:false};devices=[];accounts=[]");assert.equal(run("guideModel().account.label"),'添加账号');assert.equal(run("guideModel().device.label"),'需授权');
 run("openGuide();jumpGuide('account')");assert(!els.pageAccounts.hidden&&els.guideModal.hidden);
 await run("refreshAll()");

 run("renderQuota({official_ok:true,account_email:'b@example.test',remaining_percent:90},{})");
 assert.equal(els.qPct.textContent,'—');assert.match(els.qDetail.textContent,/请刷新当前账号额度/);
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
 console.log('PASS: external process protections, local-ready vs official-online, quota zero and account identity, manual quota callback, recent usage, unified device list, keepalive, mutation serialization, persistent errors, authorization wizard, paused logs.');
})().catch(e=>{console.error(e);process.exitCode=1});
