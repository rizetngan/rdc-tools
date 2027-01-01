'use strict';
const HOST='com.rizetngan.rdc_gpt_bridge';
const SETTINGS=/^\/settings\/(?:plugins(?:-settings)?|apps)(?:\/|$)/;
const ACCOUNT='/settings/account';
function scoped(url){try{const u=new URL(url||'');return u.origin==='https://chatgpt.com'&&(SETTINGS.test(u.pathname)||u.pathname.replace(/\/$/,'')===ACCOUNT)?u:null}catch{return null}}
function validIdentity(i){return !!i&&typeof i.email==='string'&&typeof i.workspace==='string'&&typeof i.workspace_visible==='boolean'&&i.email.length<=254&&i.workspace.length<=64;}
chrome.runtime.onMessage.addListener((msg,sender,reply)=>{
 if(!sender.tab?.id||sender.frameId!==0||!scoped(sender.url)||!msg||!['probe','identity','collect','identity-only','submit'].includes(msg.kind))return false;
 (async()=>{try{
  const tab=await chrome.tabs.get(sender.tab.id),url=scoped(tab.url||sender.tab.url||sender.url),flow=url?.hash.match(/^#rdc-tools-import=([A-Za-z0-9_-]{24})$/)?.[1];
  if(!flow||msg.flow!==flow)return reply({ok:false,error:'页面不是本次导入请求。请从 RDC Tools 重新打开。'});
  const key='rdc-identity-'+sender.tab.id;
  const p=await chrome.runtime.sendNativeMessage(HOST,{kind:'probe',flow});
  if(!p?.ok)return reply(p);
  let data=(await chrome.storage.session.get(key))[key];
  if(data&&(data.flow!==flow||data.nonce!==p.nonce||Date.now()-data.at>600000)){await chrome.storage.session.remove(key);data=null}
  if(msg.kind==='probe')return reply({...p,identity:data?.identity||null,emails:data?.emails||null,identity_only:data?.identity_only===true});
  if(msg.kind==='identity'){
   if(url.pathname.replace(/\/$/,'')!==ACCOUNT||!validIdentity(msg.identity))return reply({ok:false,error:'未能确认官方账户信息。'});
   await chrome.storage.session.set({[key]:{flow,nonce:p.nonce,identity:msg.identity,at:Date.now()}});
   return reply({ok:true});
  }
  if(!data||msg.nonce!==p.nonce)return reply({ok:false,error:'请先在同一浏览器标签页读取当前 GPT 账户。'});
  if(!msg.identity||JSON.stringify(msg.identity)!==JSON.stringify(data.identity))return reply({ok:false,error:'GPT 账号身份不匹配，请重新读取。'});
  if(msg.kind==='identity-only'){
   if(!SETTINGS.test(url.pathname))return reply({ok:false,error:'请先打开 RDC 关联页面。'});
   await chrome.storage.session.set({[key]:{...data,emails:[],identity_only:true}});return reply({ok:true});
  }
  if(msg.kind==='collect'){
   if(!SETTINGS.test(url.pathname)||!Array.isArray(msg.emails)||!msg.emails.length||msg.emails.length>100)return reply({ok:false,error:'未读取有效 RDC 列表。'});
   await chrome.storage.session.set({[key]:{...data,emails:msg.emails,identity_only:false}});return reply({ok:true});
  }
  if(url.pathname.replace(/\/$/,'')!==ACCOUNT||!Array.isArray(data.emails)||(!data.emails.length&&!data.identity_only))return reply({ok:false,error:'请回到账户页重新核对身份。'});
  const result=await chrome.runtime.sendNativeMessage(HOST,{kind:'submit',nonce:p.nonce,emails:data.emails,identity:data.identity,...(data.identity_only?{identity_only:true}:{})});
  if(result?.ok)await chrome.storage.session.remove(key);
  return reply(result);
 }catch(e){reply({ok:false,error:String(e.message||e)})}})();return true;
});
chrome.tabs.onRemoved.addListener(id=>chrome.storage.session.remove('rdc-identity-'+id));
