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

// Exercise production intent selection without a second UI or engine.
const vm=require('node:vm'),fs=require('node:fs');const ctx=vm.createContext({window:{}});vm.runInContext(fs.readFileSync(require('node:path').join(__dirname,'workspace-chat.js'),'utf8'),ctx);const choose=(text,paths)=>JSON.parse(JSON.stringify(vm.runInContext('selectedFileIntent('+JSON.stringify(text)+','+JSON.stringify(paths.map(path=>({path})))+','+JSON.stringify({compare:'compare',summary:'summary',convert:'format: '})+')',ctx)));assert.deepEqual(choose('compare',['a.pdf','b.pdf']),{action:'compare',paths:['a.pdf','b.pdf']});assert.throws(()=>choose('compare',['a.pdf']),/iki/);assert.deepEqual(choose('format: Word',['a.pdf']),{action:'do',path:'a.pdf',operation:'word'});assert.throws(()=>choose('format: ',['a.pdf']),/hedef biçim/);assert.deepEqual(choose('summary',['a.pdf']),{action:'do',path:'a.pdf',operation:'ozet'});assert.deepEqual(choose('summary',['a.pdf','b.pdf']),{action:'workbench',operation:'ozet',paths:['a.pdf','b.pdf']});assert.deepEqual(choose('Ekli dosyaları özetle.',['a.pdf','b.pdf']),{action:'workbench',operation:'ozet',paths:['a.pdf','b.pdf']});assert.equal(choose('compare and add details',['a.pdf','b.pdf']),null);

// Markdown is parsed into DOM nodes; raw model/document HTML must stay text.
class TextNode{constructor(value){this.nodeValue=String(value)}}
class ElementNode{constructor(tag){this.tag=tag;this.children=[];this.dataset={};this.className='';this.href='';this.target='';this.rel=''}append(...nodes){this.children.push(...nodes)}set textContent(value){this.children=[new TextNode(value)]}get textContent(){return this.children.map(node=>node.nodeValue??node.textContent).join('')}}
const fakeDocument={createDocumentFragment:()=>new ElementNode('fragment'),createTextNode:value=>new TextNode(value),createElement:tag=>new ElementNode(tag)};
ctx.document=fakeDocument;
const escape=value=>String(value).replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;').replace(/"/g,'&quot;');
const serialize=node=>node.nodeValue!==undefined?escape(node.nodeValue):'<'+node.tag+(node.className?' class="'+escape(node.className)+'"':'')+(node.href?' href="'+escape(node.href)+'"':'')+'>'+node.children.map(serialize).join('')+'</'+node.tag+'>';
const renderMarkdown=source=>serialize(vm.runInContext('window.JarvisMarkdown.render('+JSON.stringify(source)+')',ctx));
const markdown=renderMarkdown('## Başlık\n\n**kalın** ve `kod`\n\n- bir\n- iki\n\n| A | B |\n|---|---|\n| 1 | 2 |');
assert.match(markdown,/<h2>Başlık<\/h2>/);assert.match(markdown,/<strong>kalın<\/strong>/);assert.match(markdown,/<code>kod<\/code>/);assert.match(markdown,/<ul><li>bir<\/li><li>iki<\/li><\/ul>/);assert.match(markdown,/<th>A<\/th>/);assert.match(markdown,/<td>1<\/td>/);
assert.doesNotMatch(renderMarkdown('<img src=x onerror=alert(1)>'),/<img/);
assert.match(renderMarkdown('[kaynak](https://example.com/a)'),/href="https:\/\/example.com\/a"/);

// Reject inherited Object keys rather than sending a non-operation to typed files.
for(const format of ['constructor','__proto__','toString','unknown'])assert.throws(()=>choose('format: '+format,['a.pdf']),/hedef biçim/);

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

// Explicit document extraction must preserve every selected source and user-supplied field.
const chooseTable=(text,paths)=>JSON.parse(JSON.stringify(vm.runInContext('selectedFileIntent('+JSON.stringify(text)+','+JSON.stringify(paths.map(path=>({path})))+','+JSON.stringify({table:'table: ',extract:'extract: ',convert:'format: '})+')',ctx)));
assert.deepEqual(chooseTable('table: Tarih, Tutar',['a.pdf','b.docx']),{action:'workbench',operation:'table',paths:['a.pdf','b.docx'],options:{format:'.xlsx',instruction:'Sütunlar: Tarih, Tutar'}});
assert.deepEqual(chooseTable('extract: Sözleşme süresi',['a.pdf']),{action:'workbench',operation:'table',paths:['a.pdf'],options:{format:'.xlsx',instruction:'Sözleşme süresi'}});
assert.throws(()=>chooseTable('table:',['a.pdf']),/sütun/);
assert.throws(()=>chooseTable('extract: '+ 'x'.repeat(4001),['a.pdf']),/geçersiz/);
assert.equal(chooseTable('arbitrary question',['a.pdf']),null);

// Selected table controls use the existing deterministic operations, not an inferred plan.
const chooseOps=(text,paths)=>JSON.parse(JSON.stringify(vm.runInContext('selectedFileIntent('+JSON.stringify(text)+','+JSON.stringify(paths.map(path=>({path})))+','+JSON.stringify({merge:'merge',dedupe:'dedupe: ',group:'group: ',convert:'format: '})+')',ctx)));
assert.deepEqual(chooseOps('merge',['a.xlsx','b.csv']),{action:'workbench',operation:'merge',paths:['a.xlsx','b.csv'],options:{format:'.xlsx'}});
assert.deepEqual(chooseOps('dedupe: Malzeme, Tutar',['a.xlsx']),{action:'workbench',operation:'dedupe',paths:['a.xlsx'],options:{format:'.xlsx',columns:['Malzeme','Tutar']}});
assert.deepEqual(chooseOps('dedupe: tüm sütunlar',['a.csv']),{action:'workbench',operation:'dedupe',paths:['a.csv'],options:{format:'.xlsx'}});
assert.deepEqual(chooseOps('group: Malzeme; toplam: Tutar',['a.csv']),{action:'workbench',operation:'group_sum',paths:['a.csv'],options:{format:'.xlsx',by:['Malzeme'],sum:['Tutar']}});
assert.throws(()=>chooseOps('merge',['a.xlsx']),/iki/);
assert.throws(()=>chooseOps('merge',['a.pdf','b.csv']),/hepsi/);assert.deepEqual(chooseOps('merge',['a.pdf','b.pdf']),{action:'workbench',operation:'merge',paths:['a.pdf','b.pdf'],options:{format:'.pdf'}});
assert.throws(()=>chooseOps('group: Malzeme',['a.csv']),/toplam/);
assert.throws(()=>chooseOps('dedupe:',['a.csv']),/Sütun/);
