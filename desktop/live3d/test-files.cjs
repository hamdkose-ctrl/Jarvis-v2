'use strict';
const assert=require('node:assert/strict'),Module=require('node:module');const {createOfficeRPC}=require('./office-rpc.cjs');
const events={},windows=[];let ready;const started=new Promise(r=>ready=r);const area={x:0,y:0,width:1920,height:1080};
const mock={app:{whenReady:()=>Promise.resolve(),on(){},quit(){}},protocol:{registerSchemesAsPrivileged(){},handle(){}},BrowserWindow:class{constructor(){this.webContents={mainFrame:{},send(){},setWindowOpenHandler(){},on(){},session:{setPermissionRequestHandler(){}}};windows.push(this)}on(){}once(){}async loadURL(){ready()}isDestroyed(){return false}getBounds(){return{x:0,y:0,width:300,height:400}}setBounds(){}show(){}focus(){}},screen:{getPrimaryDisplay:()=>({workArea:area}),getDisplayMatching:()=>({workArea:area})},ipcMain:{on(n,f){events[n]=f},handle(n,f){events[n]=f}},dialog:{showErrorBox(t,e){throw Error(e)}}};
const old=Module._load;Module._load=function(n,...a){return n==='electron'?mock:old.call(this,n,...a)};try{require('./main.cjs')}finally{Module._load=old}
(async()=>{await started;const wc=windows[0].webContents,e={sender:wc,senderFrame:wc.mainFrame};const read={action:'list',force:false};assert.match((await events['demo:files'](e,read)).error,/Geçersiz/);events['demo:menu'](e);events['demo:workspace'](e,'chat');await new Promise(r=>setImmediate(r));const w=windows[1].webContents,we={sender:w,senderFrame:w.mainFrame};assert.match((await events['demo:files'](we,read)).error,/motoru bağlı değil/);assert.match((await events['demo:files'](we,{action:'import_folder',owner:'alice',path:'C:\\x'})).error,/Geçersiz/);assert.equal((await events['demo:files-pick'](we,'alice','upload')).ok,false);assert.match((await events['demo:workspace-drop'](we,['C:\\x'])).error,/bağlantı/);let sent;const rpc=createOfficeRPC(line=>sent=JSON.parse(line),()=>true);const pending=rpc.call('files',{action:'list',force:true});assert.equal(sent.op,'files');rpc.reply({id:sent.id,ok:true,data:{owner:'alice',files:[]}});assert.equal((await pending).data.owner,'alice');console.log('PASS: actual workspace IPC trust, offline, native picker restriction and files RPC');})().catch(e=>{console.error(e);process.exitCode=1});

assert.equal(events['demo:file-drop'],undefined);
// Only the chat attachment surface remains; the engine IPC contract above is retained.
const fs=require('node:fs'),path=require('node:path');const html=fs.readFileSync(path.join(__dirname,'workspace.html'),'utf8'),renderer=fs.readFileSync(path.join(__dirname,'workspace.js'),'utf8'),chat=fs.readFileSync(path.join(__dirname,'workspace-chat.js'),'utf8'),preload=fs.readFileSync(path.join(__dirname,'workspace-preload.cjs'),'utf8');assert.doesNotMatch(html,/data-view="files"/);assert.doesNotMatch(renderer,/function (?:renderFiles|loadFiles|fileRows)\(/);assert.doesNotMatch(renderer,/kind==='files'/);assert.match(chat,/data-file-command="ask">Soru Sor/);assert.match(chat,/attachments\.filter\(f=>f\.selected!==false\)/);assert.match(chat,/void transferStudy\(selected\[0\]\)/);
assert.match(chat,/action:'open_result',owner:who,rid,path/);
assert.match(chat,/api\.onDrop\?\./);
assert.match(chat,/pollFileResult\(r\.data\.rid,who,stamp,pollToken\)/);
assert.match(preload,/demo:workspace-drop/);
assert.match(preload,/webUtils\.getPathForFile/);
assert.match(chat,/attachments:attachmentList\.map\(file=>\(\{path:file\.path,name:file\.name\}\)\)/);
assert.match(chat,/const value=text\|\|\(selected\.length\?/);
assert.doesNotMatch(chat,/selected\.map\(file=>"\$\{file\.path\}"/);
