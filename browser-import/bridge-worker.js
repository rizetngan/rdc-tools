'use strict';
const HOST='com.rizetngan.rdc_gpt_bridge';
const SETTINGS=/^\/settings\/(?:plugins(?:-settings)?|apps)(?:\/|$)/;
function scoped(url){try{const u=new URL(url||'');return u.origin==='https://chatgpt.com'&&SETTINGS.test(u.pathname)?u:null}catch{return null}}
chrome.runtime.onMessage.addListener((msg,sender,reply)=>{
 if(!sender.tab?.id||sender.frameId!==0||!scoped(sender.url)||!msg||!['probe','submit'].includes(msg.kind))return false;
 (async()=>{
  try{
   // The document URL supplied by MessageSender may predate a same-document hash navigation.
   // Resolve the current tab URL through the normal extension API (site permission only).
   const tab=await chrome.tabs.get(sender.tab.id);
   const url=scoped(tab.url||sender.tab.url||sender.url);
   const flow=url?.hash.match(/^#rdc-tools-import=([A-Za-z0-9_-]{24})$/)?.[1];
   if(!flow||msg.flow!==flow)return reply({ok:false,error:'页面不是本次导入请求。请从软件重新打开。'});
   if(msg.kind==='probe')return reply(await chrome.runtime.sendNativeMessage(HOST,{kind:'probe',flow}));
   return reply(await chrome.runtime.sendNativeMessage(HOST,{kind:'submit',nonce:msg.nonce,emails:msg.emails}));
  }catch(e){reply({ok:false,error:String(e.message||e)})}
 })();
 return true;
});
