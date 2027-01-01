// Called only for an explicit RDC Tools import in an existing EgoLite browser.
// Own task space, exact marked official pages and bounded visible metadata only.
import fs from 'node:fs/promises';
const ACCOUNT='https://chatgpt.com/settings/account';
const DETAIL='https://chatgpt.com/settings/plugins-settings/plugin_asdk_app_6a057d268ebc81919918d37eec718425';
const delay=ms=>new Promise(resolve=>setTimeout(resolve,ms));
function same(a,b){return !!a?.ok&&!!b?.ok&&a.email===b.email&&a.workspace===b.workspace&&a.workspace_visible===b.workspace_visible;}
export async function run(marker) {
 if(!/^[A-Za-z0-9_-]{24}$/.test(marker))return;
 let task=null,result={ok:false,code:'unsupported'};
 try{
   const raw=await fs.readFile(new URL('capture.js',import.meta.url),'utf8');
   // Use existing bounded capture implementation, with stricter explicit workspace labels.
   const source=raw.replace("'Current workspace','Workspace','当前工作区','工作区','目前工作區','工作區'","'Current workspace','当前工作区','目前工作區','當前工作區'");
   const account=new Function('marker','if(location.origin!=="https://chatgpt.com"||location.pathname.replace(/\\/$/,"")!=="/settings/account"||location.hash!=="#rdc-tools-import="+marker)return {ok:false};\n'+source+'\nreturn captureGptVisibleIdentity();');
   const detail=new Function('marker','if(location.origin!=="https://chatgpt.com"||location.pathname.replace(/\\/$/,"")!=="/settings/plugins-settings/plugin_asdk_app_6a057d268ebc81919918d37eec718425"||location.hash!=="#rdc-tools-import="+marker)return {ok:false};\n'+source+'\nreturn captureRdcVisibleAccounts();');
   task=await createTaskSpace('RDC Tools import '+marker);
   const page=task.page('p1');
   const url=path=>path+'#rdc-tools-import='+marker;
   async function stable(fn,compare){
     let prev=null;
     const end=Date.now()+15000;
     while(Date.now()<end){
       const value=await page.evaluate(fn,marker);
       if(value?.ok&&compare(prev,value))return value;
       prev=value?.ok?value:null;
       await delay(350);
     }
     return null;
   }
   await page.goto(url(ACCOUNT));
   const before=await stable(account,same);
   if(!before){result={ok:false,code:'login'};return;}
   await page.goto(url(DETAIL));
   const list=await stable(detail,(a,b)=>!!a?.ok&&JSON.stringify(a.emails)===JSON.stringify(b.emails));
   await page.goto(url(ACCOUNT));
   const after=await stable(account,same);
   if(!same(before,after)){result={ok:false,code:'changed'};return;}
   result={ok:true,browser:'ego',identity:{email:after.email,workspace:after.workspace,workspace_visible:after.workspace_visible},emails:list?.emails||[],identity_only:!list};
 }catch{result={ok:false,code:'unsupported'};}
 finally {
   if(task){try{await task.finish({keep:[]});}catch{result={ok:false,code:'changed'};}}
   console.log('RDC_RESULT:'+JSON.stringify(result));
 }
}
