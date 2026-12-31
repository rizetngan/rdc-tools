'use strict';
const $=id=>document.getElementById(id);
let emails=[],nonce=null;
const HOST='com.rizetngan.rdc_gpt_bridge';
function reset(){emails=[];nonce=null;$('send').disabled=true;$('result').hidden=true;$('confirm').checked=false;$('copy').disabled=true;$('list').replaceChildren()}
$('read').onclick=async()=>{
  reset();$('read').disabled=true;$('status').textContent='正在读取当前页…';
  try{
    const [tab]=await chrome.tabs.query({active:true,currentWindow:true});
    if(!tab?.id||new URL(tab.url).origin!=='https://chatgpt.com')throw Error('请打开 chatgpt.com 的 RDC 插件详情页。');
    const [{result}]=await chrome.scripting.executeScript({target:{tabId:tab.id},func:captureRdcVisibleAccounts});
    if(!result?.ok)throw Error(result?.error||'未读取到列表。');
    emails=result.emails;
    try{const probe=await chrome.runtime.sendNativeMessage(HOST,{kind:'probe'});if(probe?.ok)nonce=probe.nonce}catch(e){}
    for(const email of emails){const row=document.createElement('div');row.textContent=email;$('list').append(row)}
    $('result').hidden=false;$('status').textContent='识别到 '+emails.length+' 个邮箱，请核对。'+(nonce?' 可回传到正在等待的 RDC Tools。':' 请先在 RDC Tools 点击连接 GPT，或使用备用复制。');
  }catch(e){$('status').textContent=e.message||'读取失败。'}finally{$('read').disabled=false}
};
$('confirm').onchange=()=>{$('copy').disabled=!$('confirm').checked||!emails.length;$('send').disabled=!$('confirm').checked||!emails.length||!nonce};
$('send').onclick=async()=>{if(!$('confirm').checked||!emails.length||!nonce)return;$('send').disabled=true;try{const result=await chrome.runtime.sendNativeMessage(HOST,{kind:'submit',nonce,emails});if(!result?.ok)throw Error(result?.error||'回传失败');nonce=null;$('status').textContent='已回传 '+result.count+' 个账号。请返回 RDC Tools 预览并确认。'}catch(e){$('status').textContent=e.message||'回传失败；可使用备用复制。';$('send').disabled=!nonce}};
$('copy').onclick=async()=>{
  if(!$('confirm').checked||!emails.length)return;
  const text=['RDC-CONNECTIONS-V1',...emails].join('\n');
  try{await navigator.clipboard.writeText(text);$('status').textContent='已复制，返回 RDC Tools 粘贴确认。'}
  catch(e){$('status').textContent='无法自动复制，请手动复制已显示的邮箱列表。'}
};
