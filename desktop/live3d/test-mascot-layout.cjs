'use strict';
const assert=require('node:assert/strict'),Module=require('node:module');const {createOfficeRPC}=require('./office-rpc.cjs');
const events={},windows=[],opened=[];let ready;const started=new Promise(r=>ready=r);const area={x:0,y:0,width:1920,height:1080};let cursor={x:80,y:100};
const mock={shell:{openExternal:async u=>opened.push(u)},app:{whenReady:()=>Promise.resolve(),on(){},quit(){}},protocol:{registerSchemesAsPrivileged(){},handle(){}},BrowserWindow:class{constructor(opts){this.opts=opts;this.sent=[];this.webContents={mainFrame:{},send:(...a)=>this.sent.push(a),setWindowOpenHandler(){},on(){},session:{setPermissionRequestHandler(){}}};windows.push(this)}on(){}once(){}async loadURL(){ready()}isDestroyed(){return false}getBounds(){return this.bounds||{x:this.opts.x,y:this.opts.y,width:this.opts.width,height:this.opts.height}}setIgnoreMouseEvents(value,options){this.mouseIgnore=(this.mouseIgnore||[]).concat([{value,options}])}setBounds(b){this.bounds={...b}}setPosition(x,y,animate){this.moves=(this.moves||[]).concat([[x,y,animate]]);this.bounds={...this.getBounds(),x,y}}setSize(w,h){this.size=[w,h]}show(){this.visible=true}hide(){this.visible=false}focus(){}},screen:{getCursorScreenPoint:()=>cursor,getPrimaryDisplay:()=>({workArea:area}),getDisplayMatching:()=>({workArea:area})},ipcMain:{on(n,f){events[n]=f},handle(n,f){events[n]=f}},dialog:{showErrorBox(t,e){throw Error(e)}}};
const old=Module._load;Module._load=function(n,...a){return n==='electron'?mock:old.call(this,n,...a)};try{require('./main.cjs')}finally{Module._load=old}

(async()=>{await started;const win=windows[0],e={sender:win.webContents,senderFrame:win.webContents.mainFrame},tick=()=>new Promise(r=>setImmediate(r));
 const normal={...win.getBounds()},height=()=>win.sent.filter(x=>x[0]==='demo:layout-info').at(-1)[1].normalHeight;
 events['demo:ready'](e);assert.equal(height(),273);
 assert.equal(win.mouseIgnore.at(-1).value,true,'Transparent window must start click-through');
 const pointerCount=win.mouseIgnore.length;events['demo:pointer-hit']({sender:{},senderFrame:{}},true);events['demo:pointer-hit'](e,'true');assert.equal(win.mouseIgnore.length,pointerCount);
 events['demo:pointer-hit'](e,true);assert.equal(win.mouseIgnore.at(-1).value,false);const solidCount=win.mouseIgnore.length;for(let i=0;i<20;i++)events['demo:pointer-hit'](e,true);assert.equal(win.mouseIgnore.length,solidCount,'Routing repeated native calls without a state change');
 events['demo:pointer-hit'](e,false);assert.equal(win.mouseIgnore.at(-1).value,true);assert.equal(win.mouseIgnore.at(-1).options.forward,true);
 events['demo:drag-start'](e);events['demo:pointer-hit'](e,false);assert.equal(win.mouseIgnore.at(-1).value,false,'Drag lost its pointer capture outside the silhouette');events['demo:drag-end'](e);assert.equal(win.mouseIgnore.at(-1).value,true);

 // A stale enlarged viewport must never become the next normal model reference.
 win.bounds={...normal,width:900,height:1190};events['demo:menu'](e);assert.equal(height(),273);
 events['demo:hud-close'](e);assert.deepEqual([win.getBounds().width,win.getBounds().height],[210,273]);assert.equal(height(),273);
 events['demo:menu'](e);events['demo:workspace'](e,'settings');await tick();const settings=windows[1],se={sender:settings.webContents,senderFrame:settings.webContents.mainFrame};
 await events['demo:settings-local'](se,{action:'size',value:.75});assert.equal(height(),293);
 events['demo:menu'](e);const hud={...win.getBounds()};await events['demo:settings-local'](se,{action:'size',value:.65});assert.deepEqual(win.getBounds(),hud,'Late size setting resized the active HUD');assert.equal(height(),254);
 events['demo:hud-close'](e);assert.deepEqual([win.getBounds().width,win.getBounds().height],[195,254]);
 win.bounds={...win.getBounds(),x:500,y:300};cursor={x:100,y:100};events['demo:drag-start'](e);cursor={x:160.4,y:120.4};events['demo:drag-move'](e);const count=win.moves.length;
 for(let i=0;i<20;i++)events['demo:drag-move'](e);assert.equal(win.moves.length,count,'Same-position native calls still repaint the transparent window');assert.equal(win.moves.at(-1)[2],false);assert(win.moves.at(-1).slice(0,2).every(Number.isInteger));
 const nativeMove=win.setPosition.bind(win);win.setPosition=(x,y,animate)=>{nativeMove(x,y,animate);win.bounds.x=x+1;};cursor={x:180.4,y:120.4};events['demo:drag-move'](e);const quantizedCount=win.moves.length;for(let i=0;i<20;i++)events['demo:drag-move'](e);assert.equal(win.moves.length,quantizedCount,'DPI quantization caused repeated correction attempts');win.setPosition=nativeMove;win.bounds.x-=1;
 events['demo:dance-layout'](e,true);const held={...win.getBounds()};events['demo:drag-end'](e);assert(win.getBounds().height>held.height);assert.equal(height(),254);events['demo:dance-layout'](e,false);assert.deepEqual(win.getBounds(),held);
 // Real renderer pointer handlers: burst coalescing and final move before release.
 const fs=require('node:fs'),vm=require('node:vm'),src=fs.readFileSync(require('node:path').join(__dirname,'renderer.js'),'utf8'),handlers={},frames=new Map(),calls=[];let id=0;
 const stage={addEventListener:(name,fn)=>handlers[name]=fn,setPointerCapture(){}},api={startDrag:()=>calls.push('start'),moveDrag:()=>calls.push('move'),endDrag:()=>calls.push('end')};
 vm.runInNewContext(src.slice(src.indexOf('let press='),src.indexOf('init().catch')), {stage,api,document:{body:{classList:{contains:()=>false}}},jarvisMode:'connected',requestAnimationFrame:fn=>{frames.set(++id,fn);return id;},cancelAnimationFrame:id=>frames.delete(id)});
 handlers.pointerdown({button:0,pointerId:1,screenX:100,screenY:100});for(let n=110;n<180;n++)handlers.pointermove({pointerId:1,screenX:n,screenY:120});assert.equal(frames.size,1);assert.deepEqual(calls,['start']);
 const first=frames.entries().next().value;frames.delete(first[0]);first[1]();assert.deepEqual(calls,['start','move']);handlers.pointermove({pointerId:1,screenX:190,screenY:120});assert.equal(frames.size,1);handlers.pointerup({pointerId:1});assert.deepEqual(calls,['start','move','move','end']);assert.equal(frames.size,0);handlers.lostpointercapture({pointerId:1});assert.equal(calls.at(-1),'end');
 console.log('PASS: canonical size across corrupt/HUD/dance viewports, late size changes, native position deduplication, fractional rounding and renderer drag coalescing/final flush');
})().catch(e=>{console.error(e);process.exitCode=1});
