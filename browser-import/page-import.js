'use strict';
// A marked user-initiated, time-limited read. Only the foreground official
// settings document is inspected; no browser profiles or hidden app state.
(()=> {
 let host=null,flow=null,nonce=null,identity=null,pendingEmails=null,observer=null,timer=0,active=false,stopped=false,created=0,closedFlow='',action=null,status=null,identityOnly=null;
 const accountPage=()=>location.pathname.replace(/\/$/,'')===GPT_ACCOUNT_PATH;
 const targetUrl=path=>'https://chatgpt.com'+path+'#rdc-tools-import='+flow;
 const node=(tag,t,css='')=>{const e=document.createElement(tag);e.textContent=t;e.style.cssText=css;return e};
 function clear(){clearTimeout(timer);observer?.disconnect();observer=null;host?.remove();host=null;nonce=null;identity=null;pendingEmails=null;flow=null;active=false;stopped=false}
 function later(delay=350){clearTimeout(timer);if(!stopped)timer=setTimeout(()=>run(false),delay)}
 function halt(message,canRetry=true){stopped=true;active=false;clearTimeout(timer);status.textContent=message;action.disabled=!canRetry;action.style.display=canRetry?'inline-block':'none';identityOnly.style.display=canRetry&&!accountPage()&&identity?'inline-block':'none'}
 async function run(manual){
  if(!host||!nonce||active||rdcFlow()!==flow||document.visibilityState!=='visible'||(stopped&&!manual))return;
  if(manual){stopped=false;created=Date.now()}
  if(Date.now()-created>15000){halt(accountPage()?'未读取到可见 GPT 登录信息。请确认已登录并打开账户信息，再重试。':'未读取到 RDC 关联。可重试，或仅保存已核对的 GPT 身份。');return}
  active=true;action.disabled=true;identityOnly.style.display='none';
  try{
   if(accountPage()){
    const raw=captureGptVisibleIdentity();
    if(!raw.ok){status.textContent='等待账户信息加载…';active=false;later();return}
    const i={email:raw.email,workspace:raw.workspace,workspace_visible:raw.workspace_visible};
    if(pendingEmails!==null){
     if(JSON.stringify(i)!==JSON.stringify(identity)){halt('当前 GPT 登录身份或工作区已变化，未保存关联。请回软件重新读取。',false);return}
     const result=await chrome.runtime.sendMessage({kind:'submit',flow,nonce,identity:i});
     if(!result?.ok)throw Error(result?.error||'回传未完成');
     nonce=null;halt(result.count?'已回传 GPT 身份和 '+result.count+' 个 RDC 关联。请返回工具核对。':'已回传 GPT 身份；RDC 关联尚未读取。',false);return
    }
    const stored=await chrome.runtime.sendMessage({kind:'identity',flow,identity:i});
    if(!stored?.ok)throw Error(stored?.error||'身份读取未完成');
    location.assign(targetUrl(RDC_PATH));return;
   }
   if(!identity){location.assign(targetUrl(GPT_ACCOUNT_PATH));return}
   if(!rdcDetailVisible()){
    const link=locateRdcLink();if(link){location.assign(link+'#rdc-tools-import='+flow);return}
    status.textContent='等待 RDC 详情载入…';active=false;later();return;
   }
   const first=captureRdcVisibleAccounts();
   if(!first.ok){status.textContent='等待可见 RDC 关联列表…';active=false;later();return}
   await new Promise(resolve=>setTimeout(resolve,250));
   if(document.visibilityState!=='visible'||rdcFlow()!==flow){active=false;later();return}
   const second=captureRdcVisibleAccounts();
   if(!second.ok||JSON.stringify(first.emails)!==JSON.stringify(second.emails)){halt('页面账号列表已变化，未保存。请重新读取。');return}
   status.textContent='已读取 '+second.emails.length+' 个 RDC 关联，正在复核 GPT 身份…';
   const stored=await chrome.runtime.sendMessage({kind:'collect',flow,nonce,emails:second.emails,identity});
   if(!stored?.ok)throw Error(stored?.error||'关联读取失败');
   location.assign(targetUrl(GPT_ACCOUNT_PATH));
  }catch(e){halt(String(e.message||e))}
 }
 function show(){
  const next=rdcFlow();if(!next){clear();return}
  if(next===closedFlow)return;
  if(host&&flow===next&&host.isConnected)return;
  clear();flow=next;created=Date.now();
  host=node('div','','position:fixed;top:76px;right:24px;z-index:2147483646;max-width:min(400px,85vw);');host.id='rdc-tools-import-panel';
  const shadow=host.attachShadow({mode:'open'}),box=node('section','','font:14px/1.55 system-ui,sans-serif;background:#fff;color:#182437;border:1px solid #a4b9e3;border-radius:14px;padding:16px;box-shadow:0 10px 35px #0004;');shadow.append(box);
  const title=node('strong','RDC Tools · 读取 GPT 与 RDC','font-size:17px;display:block;margin-bottom:8px');
  status=node('p','确认本次读取请求…','margin:8px 0;overflow-wrap:anywhere');
  action=node('button','重新读取','display:none;border:0;border-radius:8px;background:#315bdb;color:#fff;padding:9px 14px;font:inherit;cursor:pointer');
  identityOnly=node('button','仅保存 GPT 身份','display:none;margin-top:8px;border:1px solid #a4b9e3;border-radius:8px;background:#fff;color:#345abe;padding:9px 14px;font:inherit;cursor:pointer');
  const close=node('button','停止读取','display:block;margin:10px 0 0;border:0;color:#345abe;background:none;cursor:pointer');
  close.onclick=()=>{closedFlow=next;clear()}; action.onclick=e=>{if(e.isTrusted)run(true)};
  identityOnly.onclick=async e=>{if(!e.isTrusted||!nonce||!identity||rdcFlow()!==flow||document.visibilityState!=='visible')return;active=true;identityOnly.disabled=true;try{const r=await chrome.runtime.sendMessage({kind:'identity-only',flow,nonce,identity});if(!r?.ok)throw Error(r?.error||'读取未完成');location.assign(targetUrl(GPT_ACCOUNT_PATH))}catch(err){identityOnly.disabled=false;halt(String(err.message||err))}};
  box.append(title,status,action,identityOnly,close);document.documentElement.append(host);
  chrome.runtime.sendMessage({kind:'probe',flow:next}).then(r=>{
   if(flow!==next||!host)return;
   if(!r?.ok){halt('本机读取请求无效，请从 RDC Tools 重新打开。',false);return}
   nonce=r.nonce;identity=r.identity||null;pendingEmails=r.emails===null||r.emails===undefined?null:r.emails;created=Date.now();
   status.textContent='正在自动读取本次打开页面的可见信息，请保持页面打开。';
   observer=new MutationObserver(()=>{if(!active&&!stopped)later(150)});observer.observe(document.documentElement,{subtree:true,childList:true});
   later(150)
  }).catch(()=>halt('助手未连接本机程序，请重新打开。',false));
 }
 window.addEventListener('hashchange',show);window.addEventListener('popstate',show);document.addEventListener('visibilitychange',()=>{if(!document.hidden&&host&&!stopped){created=Date.now();later(100)}});
 if(rdcFlow())show();
})();
