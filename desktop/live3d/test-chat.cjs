'use strict';
const assert=require('node:assert/strict'),Module=require('node:module');
const {createOfficeRPC}=require('./office-rpc.cjs');
const events={},windows=[];let ready;const started=new Promise(r=>ready=r);const area={x:0,y:0,width:1920,height:1080};
const mock={app:{whenReady:()=>Promise.resolve(),on(){},quit(){}},protocol:{registerSchemesAsPrivileged(){},handle(){}},BrowserWindow:class{constructor(){this.webContents={mainFrame:{},send(){},setWindowOpenHandler(){},on(){},session:{setPermissionRequestHandler(){}}};windows.push(this)}on(){}once(){}async loadURL(){ready()}isDestroyed(){return false}getBounds(){return{x:0,y:0,width:300,height:400}}setBounds(){}show(){}focus(){}},screen:{getPrimaryDisplay:()=>({workArea:area}),getDisplayMatching:()=>({workArea:area})},ipcMain:{on(n,f){events[n]=f},handle(n,f){events[n]=f}},dialog:{showErrorBox(t,e){throw Error(e)}}};
const old=Module._load;Module._load=function(n,...a){return n==='electron'?mock:old.call(this,n,...a)};try{require('./main.cjs')}finally{Module._load=old}
(async()=>{await started;const wc=windows[0].webContents,e={sender:wc,senderFrame:wc.mainFrame};const read={action:'read',past:false};
 assert.equal((await events['demo:chat'](e,read)).ok,false);events['demo:menu'](e);
 assert.match((await events['demo:chat'](e,read)).error,/Geçersiz/);events['demo:workspace'](e,'chat');await new Promise(r=>setImmediate(r));const w=windows[1].webContents,we={sender:w,senderFrame:w.mainFrame};assert.match((await events['demo:chat'](we,read)).error,/motoru bağlı değil/);assert.match((await events['demo:chat'](we,{action:'upload',owner:'alice',paths:['C:\\secret']})).error,/Geçersiz/);
 assert.match((await events['demo:chat']({sender:{},senderFrame:{}},read)).error,/Geçersiz/);
 assert.match((await events['demo:chat'](e,{action:'upload',owner:'alice',paths:['C:\\secret']})).error,/Geçersiz/);
 assert.equal((await events['demo:chat-pick'](e,'alice')).ok,false);
 let sent;const rpc=createOfficeRPC(line=>sent=JSON.parse(line),()=>true);const pending=rpc.call('chat',{action:'send',owner:'alice',text:'merhaba'});assert.equal(sent.op,'chat');assert.equal(sent.args.text,'merhaba');rpc.reply({id:sent.id,ok:true,data:{owner:'alice',queued:true}});assert.equal((await pending).data.queued,true);
 console.log('PASS: actual Electron chat IPC offline/untrusted/renderer-upload guards, real RPC envelope and reply');
})().catch(e=>{console.error(e);process.exitCode=1});

// Exercise the production request builder with a selected control and its fields.
const vm=require('node:vm'),fs=require('node:fs');
const chatSource=fs.readFileSync(require('node:path').join(__dirname,'workspace-chat.js'),'utf8');
const refreshLine=chatSource.split('\n').find(line=>line.includes('async function refresh('));
assert.ok(refreshLine,'refresh must exist');
assert.ok(!refreshLine.includes('document.hidden'),'refresh must not stop polling while the native workspace is hidden');
assert.match(chatSource,/window\.addEventListener\('focus',wake\)/);
assert.match(chatSource,/visibilitychange/);
assert.match(chatSource,/gotReply=follow&&last\?\.role==='assistant'/);
assert.match(chatSource,/if\(gotReply\)follow=false/);
assert.match(chatSource,/attachments\.length\)paintFiles\(\);else setFileMode\(false\)/,'removing the last attachment must leave File Desk mode');
const ctx=vm.createContext({window:{}});
vm.runInContext(chatSource,ctx);
const choose=(operation,paths,detail='')=>{
 Object.assign(ctx,{operation,selected:paths.map(path=>({path})),detail});
 return JSON.parse(JSON.stringify(vm.runInContext('fileControlRequest(operation,selected,detail)',ctx)));
};
assert.deepEqual(choose('compare',['a.pdf','b.pdf']),{action:'compare',paths:['a.pdf','b.pdf']});
assert.throws(()=>choose('compare',['a.pdf']),/iki/);
assert.deepEqual(choose('convert',['a.pdf'],'Word'),{action:'do',path:'a.pdf',operation:'word'});
assert.deepEqual(choose('summary',['a.pdf']),{action:'do',path:'a.pdf',operation:'ozet'});
assert.deepEqual(choose('summary',['a.pdf','b.pdf']),{action:'workbench',operation:'ozet',paths:['a.pdf','b.pdf']});
assert.equal(choose(null,['a.pdf','b.pdf'],'Seçili dosyaları karşılaştır.'),null);
for(const format of ['','constructor','__proto__','toString','unknown'])assert.throws(()=>choose('convert',['a.pdf'],format),/hedef biçim/);
const question='Bu dosyada kalan bütçe ne kadar?';
assert.deepEqual(choose('ask',['a.pdf'],question),{action:'workbench',operation:'ask',paths:['a.pdf'],options:{question}});
assert.equal(choose(null,['a.pdf'],question),null);
assert.throws(()=>choose('ask',['a.pdf','b.pdf'],question),/tek dosya/);

// Stop uses the existing exact chat command even while normal RPC is pending.
(async()=>{
 const sent=[];const rpc=createOfficeRPC(line=>sent.push(JSON.parse(line)),()=>true);
 const read=rpc.call('chat',{action:'read',past:false});
 assert.equal((await rpc.call('chat',{action:'send',owner:'alice',text:'merhaba'})).ok,false);
 assert.equal((await rpc.call('chat',{action:'send',owner:'alice',text:'dur',extra:true})).ok,false);
 const stop=rpc.call('chat',{action:'send',owner:'alice',text:'dur'});
 assert.equal(sent.length,2);assert.equal(sent[1].args.text,'dur');
 assert.equal((await rpc.call('study',{action:'stop',owner:'alice'})).ok,false);
 rpc.reply({id:sent[1].id,ok:true,data:{owner:'alice',queued:false}});assert.equal((await stop).ok,true);
 rpc.reply({id:sent[0].id,ok:true,data:{owner:'alice',rows:[]}});assert.equal((await read).ok,true);
})().catch(e=>{console.error(e);process.exitCode=1});

// Typed fields preserve the selected sources and existing Workbench operation names.
assert.deepEqual(choose('table',['a.pdf','b.docx'],'Tarih, Tutar'),{action:'workbench',operation:'table',paths:['a.pdf','b.docx'],options:{format:'.xlsx',instruction:'Sütunlar: Tarih, Tutar'}});
assert.deepEqual(choose('extract',['a.pdf'],'Sözleşme süresi'),{action:'workbench',operation:'table',paths:['a.pdf'],options:{format:'.xlsx',instruction:'Sözleşme süresi'}});
assert.throws(()=>choose('table',['a.pdf']),/sütun/);
assert.throws(()=>choose('extract',['a.pdf'],'x'.repeat(4001)),/geçersiz/);
assert.deepEqual(choose('merge',['a.xlsx','b.csv']),{action:'workbench',operation:'merge',paths:['a.xlsx','b.csv'],options:{format:'.xlsx'}});
assert.deepEqual(choose('merge',['a.pdf','b.pdf']),{action:'workbench',operation:'merge',paths:['a.pdf','b.pdf'],options:{format:'.pdf'}});
assert.deepEqual(choose('join_columns',['a.xlsx'],'Ad, Soyad; Tam Ad'),{action:'workbench',operation:'join_columns',paths:['a.xlsx'],options:{format:'.xlsx',columns:['Ad','Soyad'],name:'Tam Ad'}});
assert.throws(()=>choose('join_columns',['a.xlsx'],'Ad; Tam Ad'),/iki sütun/);
assert.throws(()=>choose('join_columns',['a.xlsx','b.xlsx'],'Ad, Soyad; Tam Ad'),/tek Excel/);
assert.throws(()=>choose('join_columns',['a.xlsx'],'Ad, Soyad'),/noktalı virgül/);
assert.deepEqual(choose('dedupe',['a.xlsx'],'Malzeme, Tutar'),{action:'workbench',operation:'dedupe',paths:['a.xlsx'],options:{format:'.xlsx',columns:['Malzeme','Tutar']}});
assert.deepEqual(choose('dedupe',['a.csv']),{action:'workbench',operation:'dedupe',paths:['a.csv'],options:{format:'.xlsx'}});
assert.deepEqual(choose('group',['a.csv'],'Malzeme; Tutar'),{action:'workbench',operation:'group_sum',paths:['a.csv'],options:{format:'.xlsx',by:['Malzeme'],sum:['Tutar']}});
assert.throws(()=>choose('merge',['a.xlsx']),/iki/);
assert.throws(()=>choose('merge',['a.pdf','b.csv']),/PDF|Excel/);
assert.throws(()=>choose('group',['a.csv'],'Malzeme'),/toplam/);
assert.throws(()=>choose('dedupe',['a.csv'],','),/Sütun/);
