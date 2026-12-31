'use strict';
const HOST='com.rizetngan.rdc_gpt_bridge';
chrome.runtime.onMessage.addListener((msg,sender,reply)=>{
 try{
  const url=new URL(sender.url||'');
  const flow=url.hash.match(/^#rdc-tools-import=([A-Za-z0-9_-]{24})$/)?.[1];
  if(!sender.tab||sender.frameId!==0||url.origin!=='https://chatgpt.com'||!/^\/settings\/(?:plugins(?:-settings)?|apps)(?:\/|$)/.test(url.pathname)||!flow||msg?.flow!==flow)return false;
  if(msg.kind==='probe')chrome.runtime.sendNativeMessage(HOST,{kind:'probe',flow}).then(reply,e=>reply({ok:false,error:String(e.message||e)}));
  else if(msg.kind==='submit')chrome.runtime.sendNativeMessage(HOST,{kind:'submit',nonce:msg.nonce,emails:msg.emails}).then(reply,e=>reply({ok:false,error:String(e.message||e)}));
  else return false;
  return true;
 }catch{return false}
});
