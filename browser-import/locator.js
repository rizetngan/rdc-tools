// Locate the actual visible settings link. No credentials, private application APIs or page-wide collection.
const RDC_NAME='Remote Desktop Commander';
const RDC_PATH='/settings/plugins-settings/plugin_asdk_app_6a057d268ebc81919918d37eec718425';
const GPT_ACCOUNT_PATH='/settings/account';
const RDC_SETTINGS=/^\/settings\/(?:plugins(?:-settings)?|apps)(?:\/|$)/;
function rdcFlow(url=location.href){
 try {const u=new URL(url);if(u.origin!=='https://chatgpt.com'||!(RDC_SETTINGS.test(u.pathname)||u.pathname.replace(/\/$/,'')===GPT_ACCOUNT_PATH))return null;
 const m=u.hash.match(/^#rdc-tools-import=([A-Za-z0-9_-]{24})$/);return m?m[1]:null;}catch{return null}
}
function rdcVisible(el){if(!el||el.closest('[hidden],[aria-hidden=true],[inert]'))return false;for(let n=el;n;n=n.parentElement){const s=getComputedStyle(n);if(s.display==='none'||s.visibility!=='visible'||Number(s.opacity)===0||s.contentVisibility==='hidden')return false}return [...el.getClientRects()].some(r=>r.width>1&&r.height>1)}
function rdcText(el){return String(el?.innerText||'').replace(/\s+/g,' ').trim()}
function locateRdcLink(){
 const matches=[];
 for(const a of document.querySelectorAll('a[href]')){
  if(!rdcVisible(a))continue;
  const exact=rdcText(a)===RDC_NAME||[...a.querySelectorAll('span,div,h1,h2,h3,h4,p')].some(el=>rdcVisible(el)&&rdcText(el)===RDC_NAME);
  if(!exact)continue;
  try{const u=new URL(a.href,location.origin);if(u.origin!=='https://chatgpt.com'||!RDC_SETTINGS.test(u.pathname)||u.pathname===location.pathname||!u.pathname.split('/').filter(Boolean).slice(2).length)continue;
  u.hash='';if(!matches.includes(u.href))matches.push(u.href)}catch{}
 }
 return matches.length===1?matches[0]:null;
}
function rdcDetailVisible(){
 const title=[...document.querySelectorAll('h1,h2,h3,h4,[role=heading],p,span,div')].some(el=>el.children.length<=3&&rdcVisible(el)&&!el.closest('nav,aside,[role=navigation],a[href]')&&rdcText(el)===RDC_NAME);
 const start=[...document.querySelectorAll('h1,h2,h3,h4,[role=heading],p,span,div')].some(el=>el.children.length<=3&&rdcVisible(el)&&['已连接的账户','已连接的帐户','已连接账户','已连接账号','Connected accounts'].includes(rdcText(el)));
 return title&&start;
}
