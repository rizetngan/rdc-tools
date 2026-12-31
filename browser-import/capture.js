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
  const fail=()=>({ok:false,error:'未能唯一识别 RDC 已连接账户列表。请打开对应插件详情页，或使用手动复制 GPT 查询结果的方式。'});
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
