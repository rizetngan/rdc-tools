'use strict';
(()=> {
 let host=null,flow=null,nonce=null,identity=null,pendingEmails=null,confirmed=null,debounce=0,dismissedFlow=null,refreshAction=null,observer=null;
 function remove(){host?.remove();host=null;nonce=null;identity=null;pendingEmails=null;confirmed=null;flow=null;refreshAction=null}
 function node(tag,text,css=''){const el=document.createElement(tag);el.textContent=text||'';el.style.cssText=css;return el}
 function show(){
  const next=rdcFlow();if(!next){remove();observer?.disconnect();observer=null;return}if(!observer){observer=new MutationObserver(()=>schedule());observer.observe(document.documentElement,{subtree:true,childList:true})}
  if(host&&flow===next&&host.isConnected){refreshAction?.();return;}
  remove();flow=next;
  host=node('div','','position:fixed;top:76px;right:24px;z-index:2147483646;max-width:min(400px,85vw);');host.id='rdc-tools-import-panel';
  const shadow=host.attachShadow({mode:'open'}),box=node('section','','font:14px/1.55 system-ui,sans-serif;background:#fff;color:#182437;border:1px solid #a4b9e3;border-radius:14px;padding:16px;box-shadow:0 10px 35px #0004;');shadow.append(box);
  const title=node('strong','RDC Tools · 导入账号','font-size:17px;display:block;margin-bottom:8px;');
  const status=node('p','正在确认本机导入请求…','margin:8px 0;overflow-wrap:anywhere;');
  const action=node('button','定位 RDC 详情页','border:0;border-radius:8px;background:#315bdb;color:#fff;padding:9px 14px;font:inherit;cursor:pointer;');action.disabled=true;
  const confirm=node('button','确认并回到 RDC Tools','display:none;border:0;border-radius:8px;background:#15704a;color:white;padding:9px 14px;font:inherit;cursor:pointer;margin-top:8px;');
  const preview=node('div','','max-height:190px;overflow:auto;white-space:pre-wrap;font:12px/1.5 system-ui;');
  const close=node('button','关闭提示','display:block;margin:10px 0 0;border:0;color:#345abe;background:none;cursor:pointer;');close.onclick=()=>{host?.remove();host=null;confirmed=null;nonce=null;dismissedFlow=next};
  box.append(title,status,action,preview,confirm,close);
  if(dismissedFlow===next){remove();return}
  document.documentElement.append(host);
  chrome.runtime.sendMessage({kind:'probe',flow:next}).then(r=>{
   if(flow!==next||!host)return;
   if(!r?.ok){status.textContent='未检测到本机有效导入。请从 RDC Tools 重新打开；若已登录，可在插件设置重试。'+(r?.error?'（'+r.error+'）':'');return}
   nonce=r.nonce;identity=r.identity||null;pendingEmails=r.emails||null;action.disabled=false;
   refreshAction=()=>{if(!nonce||confirmed)return;const account=location.pathname.replace(/\/$/,'')===GPT_ACCOUNT_PATH,detail=rdcDetailVisible();const label=account?(pendingEmails?'重新核对 GPT 并回传':'读取当前 GPT 账号'):!identity?'先读取 GPT 登录账号':detail?'读取当前 GPT 的 RDC 账号':'定位 RDC 详情页';if(action.textContent===label&&status.textContent!=='正在确认本机导入请求…'&&status.textContent!=='')return;action.textContent=label;status.textContent=account?(pendingEmails?'已读取 '+pendingEmails.length+' 个 RDC 关联，请重新核对 GPT 身份后回传。':'核对当前 GPT 账户页，点击读取邮箱与可见工作区。'):!identity?'先读取登录身份，再在同一标签页读取 RDC 关联。':detail?'已读取 GPT：'+identity.email+'。请核对当前工作区，再读取下方关联。':'将定位本次登录 GPT 的 RDC 详情。'};refreshAction();
  }).catch(()=>{status.textContent='浏览器助手无法连接本机程序，请确认已安装完整软件并重试。'});
  action.onclick=async e=>{
   if(!e.isTrusted||!nonce||rdcFlow()!==next)return;
   if(location.pathname.replace(/\/$/,'')===GPT_ACCOUNT_PATH){const r=captureGptVisibleIdentity();if(!r.ok){status.textContent=r.error;return}action.disabled=true;try{const i={email:r.email,workspace:r.workspace,workspace_visible:r.workspace_visible};if(pendingEmails){if(JSON.stringify(i)!==JSON.stringify(identity))throw Error('当前 GPT 登录身份或工作区已变化，请回软件重新读取。');const done=await chrome.runtime.sendMessage({kind:'submit',flow:next,nonce,identity:i});if(!done?.ok)throw Error(done?.error||'回传失败');status.textContent='已回传 '+done.count+' 个 RDC 账号及核对后的 GPT 登录身份。';action.disabled=true;nonce=null;return}const saved=await chrome.runtime.sendMessage({kind:'identity',flow:next,identity:i});if(!saved?.ok)throw Error(saved?.error||'身份读取失败');location.assign('https://chatgpt.com'+RDC_PATH+'#rdc-tools-import='+next);return}catch(err){status.textContent=String(err.message||err);action.disabled=false;return}}
   if(!identity){location.assign('https://chatgpt.com'+GPT_ACCOUNT_PATH+'#rdc-tools-import='+next);return}
   if(!rdcDetailVisible()){
    const target=locateRdcLink();
    if(target){location.assign(target+'#rdc-tools-import='+next);return}
    status.textContent='暂未找到唯一可用 RDC 设置链接。请确认已登录、正确工作区且 RDC 已安装；或者从软件重新打开插件列表。';return;
   }
   const r=captureRdcVisibleAccounts();
   if(!r.ok){status.textContent=r.error;return}
   confirmed=r.emails;preview.textContent=confirmed.join('\n');status.textContent='已识别 '+confirmed.length+' 个邮箱。GPT：'+identity.email+(identity.workspace?' / '+identity.workspace:' · 工作区未显示，请核对当前工作区')+'。确认后回传。';confirm.style.display='block';
  };
  confirm.onclick=async e=>{
   if(!e.isTrusted||!nonce||!confirmed||rdcFlow()!==next)return;
   const current=captureRdcVisibleAccounts();if(!current.ok||JSON.stringify(current.emails)!==JSON.stringify(confirmed)){status.textContent='页面账号列表已变化，请重新读取。';confirm.style.display='none';confirmed=null;preview.textContent='';return}
   confirm.disabled=true;
   try{const r=await chrome.runtime.sendMessage({kind:'collect',flow:next,nonce,emails:confirmed,identity});if(!r?.ok)throw Error(r?.error||'读取失败');location.assign('https://chatgpt.com'+GPT_ACCOUNT_PATH+'#rdc-tools-import='+next);return}
   catch(err){status.textContent=String(err.message||err);confirm.disabled=false}
  };
 }
 function schedule(){clearTimeout(debounce);debounce=setTimeout(show,200)}
 window.addEventListener('hashchange',schedule);window.addEventListener('popstate',schedule);
 // Only watch explicitly opened marked settings pages. No email scan until the trusted Read action.
 if(rdcFlow())show()
})();
