// Runs only after the user clicks Read in the popup or marked settings-page panel. Reads rendered page text,
// never session storage, hidden application state, network, cookies, or credentials.
function captureRdcVisibleAccounts() {
  if (location.protocol !== 'https:' || location.hostname !== 'chatgpt.com')
    return {ok:false,error:'请先打开 chatgpt.com 的 RDC 插件设置。'};
  const normalize=s=>String(s||'').replace(/\s+/g,' ').trim();
  const visible=el=>{
    if(!el||el.closest('[hidden],[aria-hidden=true],[inert],script,style,input,textarea,template'))return false;
    for(let node=el;node;node=node.parentElement){
      const style=getComputedStyle(node);
      if(style.display==='none'||style.visibility!=='visible'||Number(style.opacity)===0||style.contentVisibility==='hidden')return false;
    }
    return [...el.getClientRects()].some(r=>r.width>1&&r.height>1);
  };
  const names=['Remote Desktop Commander'];
  const headings=['已连接的账户','已连接的帐户','已连接账户','已连接账号','Connected accounts'];
  const endings=['连接另一个账户','连接另一个帐户','连接另一个账号','Connect another account'];
  const ordered=(a,b)=>!!(a.compareDocumentPosition(b)&Node.DOCUMENT_POSITION_FOLLOWING);
  const candidates=[...document.querySelectorAll('h1,h2,h3,h4,[role=heading],p,span,div,button,a')];
  const exact=labels=>{
    const found=candidates.filter(el=>el.children.length<=3&&visible(el)&&labels.includes(normalize(el.innerText)));
    return found.filter(el=>!found.some(other=>other!==el&&el.contains(other)));
  };
  const title=exact(names).filter(el=>!el.closest("nav,aside,[role=navigation],a[href]")), start=exact(headings), end=exact(endings);
  // There must be exactly one visibly identifiable list with a matching plugin title.
  const fail=()=>({ok:false,error:'未能唯一识别 RDC 已连接账户列表。请打开对应插件详情页，然后重新读取。'});
  if(start.length!==1||end.length!==1||!title.some(el=>ordered(el,start[0]))||!ordered(start[0],end[0]))return fail();
  let root=start[0].parentElement;
  while(root&&!root.contains(end[0]))root=root.parentElement;
  if(!root||root===document.body||root===document.documentElement)return fail();
  const shared=title.some(t=>{if(!ordered(t,start[0]))return false;let common=root;while(common&&!common.contains(t))common=common.parentElement;return common&&common!==document.body&&common!==document.documentElement;});
  if(!shared)return fail();
  const range=document.createRange();
  range.setStartAfter(start[0]);range.setEndBefore(end[0]);
  const walker=document.createTreeWalker(root,NodeFilter.SHOW_TEXT);
  const values=[];
  for(let node=walker.nextNode();node;node=walker.nextNode()){
    if(!range.intersectsNode(node)||!visible(node.parentElement))continue;
    const nodeRange=document.createRange();nodeRange.selectNodeContents(node);
    if(![...nodeRange.getClientRects()].some(r=>r.width>1&&r.height>1))continue;
    const matches=node.textContent.match(/[A-Z0-9.!#$%&'*+?^_\x60{|}~-]+@[A-Z0-9](?:[A-Z0-9-]*[A-Z0-9])?(?:\.[A-Z0-9](?:[A-Z0-9-]*[A-Z0-9])?)+/gi)||[];
    for(const email of matches){
      const value=email.toLowerCase();
      if(value.length<=254&&!values.includes(value))values.push(value);
    }
    if(values.length>100)return fail();
  }
  if(!values.length)return fail();
  return {ok:true,emails:values};
}
if (typeof module !== 'undefined') module.exports={captureRdcVisibleAccounts};

// Identity only from visible, bounded Account settings metadata. Never use a
// connection-list email, hidden values, sign-in forms, cookies or backend APIs.
function captureGptVisibleIdentity(){
 const fail=(error='未在当前 GPT 账户页面识别到唯一登录邮箱。请打开账户设置后重新读取。')=>({ok:false,error});
 if(location.protocol!=='https:'||location.hostname!=='chatgpt.com'||!/^\/settings\/account\/?$/.test(location.pathname))return fail();
 const norm=v=>String(v||'').replace(/\s+/g,' ').trim();
 const visible=el=>{if(!el||el.closest('[hidden],[aria-hidden=true],[inert],script,style,template,input,textarea'))return false;for(let n=el;n;n=n.parentElement){const s=getComputedStyle(n);if(s.display==='none'||s.visibility!=='visible'||Number(s.opacity)===0)return false;}return [...el.getClientRects()].some(r=>r.width>1&&r.height>1)};
 const exact=(root,labels)=>[...root.querySelectorAll('h1,h2,h3,h4,[role=heading],label,span,p,div,button')].filter(e=>visible(e)&&e.children.length<=2&&labels.includes(norm(e.innerText))).filter((e,_,arr)=>!arr.some(x=>x!==e&&e.contains(x)));
 const headings=exact(document,['Account','账户','帐户','账号','帳戶','帳號']);
 const emailLabels=exact(document,['Email','Email address','电子邮件','电子邮箱','邮箱','电子邮件地址','電郵','電子郵件','電子郵件地址']);
 if(!headings.length||emailLabels.length!==1)return fail();
 const label=emailLabels[0];
 const emailRE=/^[A-Z0-9.!#$%&'*+?^_\x60{|}~-]+@[A-Z0-9](?:[A-Z0-9-]*[A-Z0-9])?(?:\.[A-Z0-9](?:[A-Z0-9-]*[A-Z0-9])?)+$/i;
 function readRow(label,matcher){let root=label.parentElement;for(let depth=0;root&&root!==document.body&&root!==document.documentElement&&depth<4;depth++,root=root.parentElement){if(root.matches('main,nav,aside,[role=dialog],[role=navigation]'))break;const vals=[...root.querySelectorAll('span,p,div,button,a')].filter(e=>e!==label&&!e.contains(label)&&visible(e)&&!e.children.length).map(e=>norm(e.innerText)).filter(v=>matcher(v));const unique=[...new Set(vals)];if(unique.length>1)return null;if(unique.length===1)return unique[0];}return null;}
 const email=readRow(label,v=>v.length<=254&&emailRE.test(v));if(!email)return fail();
 const workspaceLabels=exact(document,['Current workspace','Workspace','当前工作区','工作区','目前工作區','工作區']);
 let workspace='';if(workspaceLabels.length===1){workspace=readRow(workspaceLabels[0],v=>v.length>0&&v.length<=64&&!emailRE.test(v)&&!['Edit','Change','编辑','更改','管理','切换'].includes(v))||'';}
 return {ok:true,email:email.toLowerCase(),workspace,workspace_visible:!!workspace};
}
