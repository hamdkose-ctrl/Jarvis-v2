// Exercise the actual main.cjs protocol handler, without Electron GUI.
const assert=require('node:assert/strict');
const Module=require('node:module');const fs=require('node:fs/promises');
let resolveHandler;const registered=new Promise(r=>resolveHandler=r);
const mock={app:{whenReady:()=>Promise.resolve(),on(){},quit(){}},protocol:{registerSchemesAsPrivileged(){},handle(s,h){assert.equal(s,'jarvisdemo');resolveHandler(h);}},BrowserWindow:class{constructor(){this.webContents={setWindowOpenHandler(){},on(){},session:{setPermissionRequestHandler(){}}};}isDestroyed(){return false}setIgnoreMouseEvents(){}on(){}once(){}async loadURL(){}},screen:{getPrimaryDisplay:()=>({workArea:{x:0,y:0,width:1920,height:1080}})},ipcMain:{on(){},handle(){}},dialog:{showErrorBox(t,e){throw Error(e);}}};
const original=Module._load;Module._load=function(name,...args){return name==='electron'?mock:original.call(this,name,...args);};
try{require('./main.cjs');}finally{Module._load=original;}
(async()=>{const handler=await registered;
for(const name of ['face_clean','face_normal_clean','face_mr_clean','jarvis_logo']){const p=`assets/${name}.png`;const r=await handler({url:`jarvisdemo://local/${p}`,method:'GET'});assert.equal(r.status,200,p);assert.equal(r.headers.get('content-type'),'image/png');assert.deepEqual(Buffer.from(await r.arrayBuffer()),await fs.readFile(`${__dirname}/${p}`));}
assert.equal((await handler({url:'jarvisdemo://local/hud.js',method:'GET'})).status,200);
for(const [name,type] of [['assets/face_surface.json','application/json; charset=utf-8'],['face-layout.mjs','text/javascript; charset=utf-8'],['design-system.js','text/javascript; charset=utf-8'],['design-system.css','text/css; charset=utf-8'],['assets/jarvis-mark.svg','image/svg+xml'],['assets/mascot-preview.png','image/png']]){const r=await handler({url:'jarvisdemo://local/'+name,method:'GET'});assert.equal(r.status,200,name);assert.equal(r.headers.get('content-type'),type);}
assert.equal((await handler({url:'jarvisdemo://local/assets/fonts/not-allowed.woff',method:'GET'})).status,404);
for(const name of ["workspace.html","workspace.css","workspace.js"])assert.equal((await handler({url:`jarvisdemo://local/${name}`,method:"GET"})).status,200);
for(const [url,method,status] of [['jarvisdemo://local/package.json','GET',404],['jarvisdemo://other/assets/face_clean.png','GET',403],['jarvisdemo://local/assets/face_clean.png','POST',403]])assert.equal((await handler({url,method})).status,status);
console.log('PASS: actual protocol handler serves face textures and logo byte-for-byte; rejects unrelated paths, host and methods');})().catch(e=>{console.error(e);process.exitCode=1;});
