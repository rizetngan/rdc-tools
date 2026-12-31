'use strict';
(()=> {
 let host=null,flow=null,nonce=null,confirmed=null,debounce=0,dismissedFlow=null,refreshAction=null,observer=null;
 function remove(){host?.remove();host=null;nonce=null;confirmed=null;flow=null;refreshAction=null}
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
   nonce=r.nonce;action.disabled=false;
   refreshAction=()=>{if(!nonce||confirmed)return;const detail=rdcDetailVisible();const label=detail?'读取当前 GPT 的 RDC 账号':'定位 RDC 详情页';if(action.textContent===label&&status.textContent!=='正在确认本机导入请求…'&&status.textContent!=='')return;action.textContent=label;status.textContent=detail?'请先确认浏览器中当前 GPT 账号及工作区是目标对象。点击读取后才会收集本页显示的 RDC 邮箱。':'若已登录，将从当前插件设置寻找 Remote Desktop Commander；若未连接或工作区不可用，请切换到正确账号后重试。'};refreshAction();
  }).catch(()=>{status.textContent='浏览器助手无法连接本机程序，请确认已安装完整软件并重试。'});
  action.onclick=e=>{
   if(!e.isTrusted||!nonce||rdcFlow()!==next)return;
   if(!rdcDetailVisible()){
    const target=locateRdcLink();
    if(target){location.assign(target+'#rdc-tools-import='+next);return}
    status.textContent='暂未找到唯一可用 RDC 设置链接。请确认已登录、正确工作区且 RDC 已安装；或者从软件重新打开插件列表。';return;
   }
   const r=captureRdcVisibleAccounts();
   if(!r.ok){status.textContent=r.error;return}
   confirmed=r.emails;preview.textContent=confirmed.join('\n');status.textContent='已识别 '+confirmed.length+' 个邮箱。请核对当前 GPT 账号与列表，确认后回传。';confirm.style.display='block';
  };
  confirm.onclick=async e=>{
   if(!e.isTrusted||!nonce||!confirmed||rdcFlow()!==next)return;
   const current=captureRdcVisibleAccounts();if(!current.ok||JSON.stringify(current.emails)!==JSON.stringify(confirmed)){status.textContent='页面账号列表已变化，请重新读取。';confirm.style.display='none';confirmed=null;preview.textContent='';return}
   confirm.disabled=true;
   try{const r=await chrome.runtime.sendMessage({kind:'submit',flow:next,nonce,emails:confirmed});if(!r?.ok)throw Error(r?.error||'回传失败');status.textContent='已回传 '+r.count+' 个 RDC 账号，请返回软件确认工作区并导入。';action.disabled=true;confirm.style.display='none';preview.textContent='';nonce=null;confirmed=null}
   catch(err){status.textContent=String(err.message||err);confirm.disabled=false}
  };
 }
 function schedule(){clearTimeout(debounce);debounce=setTimeout(show,200)}
 window.addEventListener('hashchange',schedule);window.addEventListener('popstate',schedule);
 // Only watch explicitly opened marked settings pages. No email scan until the trusted Read action.
 if(rdcFlow())show()
})();
