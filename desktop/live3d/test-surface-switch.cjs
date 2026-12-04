'use strict';
const assert=require('node:assert/strict'),Module=require('node:module');
const events={},windows=[],sent=[],area={x:0,y:0,width:1920,height:1080};let ready,reply,tools;
const started=new Promise(r=>ready=r),tick=()=>new Promise(r=>setImmediate(r));
class Window{
 constructor(opts){this.opts=opts;this.visible=false;this.closed=false;this.listeners={};this.bounds={x:20,y:30,width:opts.width,height:opts.height};this.webContents={mainFrame:{},send:(...args)=>{sent.push({w:this,args});},setWindowOpenHandler(){},on(){},setBackgroundThrottling(){},session:{setPermissionRequestHandler(){}}};windows.push(this);}
 on(n,fn){const before=this.listeners[n];this.listeners[n]=(...args)=>{before?.(...args);fn(...args)}}once(){}loadURL(url){this.url=url;if(url.endsWith('/index.html')&&!url.includes('/office/')){ready();return Promise.resolve();}return new Promise(r=>this.release=r)}
 isDestroyed(){return this.closed}isVisible(){return this.visible}getBounds(){return this.bounds}setBounds(b){this.bounds=b}setParentWindow(w){this.parent=w}setIgnoreMouseEvents(v){this.ignore=v}setAlwaysOnTop(v){this.top=v}isMinimized(){return !!this.minimized}show(){this.visible=true}showInactive(){this.visible=true}hide(){this.visible=false}focus(){}close(){this.closed=true;this.visible=false;this.listeners.closed?.()}
}
const mock={app:{whenReady:()=>Promise.resolve(),on(){},quit(){}},BrowserWindow:Window,protocol:{registerSchemesAsPrivileged(){},handle(){}},screen:{getPrimaryDisplay:()=>({workArea:area}),getDisplayMatching:()=>({workArea:area})},ipcMain:{on:(n,f)=>events[n]=f,handle:(n,f)=>events[n]=f},Menu:{buildFromTemplate:t=>{tools=t;return{popup(){}}}},dialog:{showErrorBox(t,e){throw Error(e)}}};
const original=Module._load;process.argv.push('--jarvis-parent');Module._load=function(n,...args){if(n==='electron')return mock;if(n==='./parent-state.cjs')return{connectParent:async()=>({destroyed:false,write:line=>{const q=JSON.parse(line);if(q.kind==='office_request')setImmediate(()=>reply({id:q.id,ok:true,data:{owner:'alice',result:{image:'sample'}}}));},destroy(){}}),attachParent(_p,publish,_end,answer){reply=answer;publish({mode:'connected',state:'idle',visible:true});}};return original.call(this,n,...args)};
try{require('./main.cjs')}finally{Module._load=original}
(async()=>{await started;await tick();const win=windows[0],e={sender:win.webContents,senderFrame:win.webContents.mainFrame};events['demo:ready'](e);
 const menu=()=>events['demo:menu'](e),route=kind=>events['demo:workspace'](e,kind),shown=()=>windows.slice(1).filter(w=>w.visible&&!w.closed);
 menu();route('settings');await tick();const settings=windows[1];menu();route('phone');await tick();const phone=windows[2];phone.release();await tick();assert.deepEqual(shown(),[phone]);settings.release();await tick();assert.deepEqual(shown(),[phone],'Stale settings load resurfaced');
 menu();assert.deepEqual(shown(),[],'HUD stacked above an open tool');route('settings');await tick();assert.deepEqual(shown(),[settings]);assert.equal(windows.length,3,'Settings instance was duplicated');
 menu();route('team');await tick();const office=windows[3];office.release();await tick();assert.deepEqual(shown(),[office]);menu();route('chat');await tick();const workspace=windows[4];workspace.release();await tick();assert.deepEqual(shown(),[workspace]);
 const we={sender:workspace.webContents,senderFrame:workspace.webContents.mainFrame};await events['demo:workspace-route'](we,'settings');await tick();const se={sender:settings.webContents,senderFrame:settings.webContents.mainFrame};await events['demo:settings-local'](se,{action:'phone'});await tick();assert.deepEqual(shown(),[phone]);assert.equal(windows.length,5);assert(sent.some(x=>x.w===workspace&&x.args[0]==='demo:surface-hidden'));
 // The same renderer is owned by the selected tool and stays inside its edge.
 assert.equal(win.parent,phone);assert.equal(win.ignore,true);assert.equal(win.top,false);
 const inside=()=>{const a=win.getBounds(),b=phone.getBounds();assert(a.x>=b.x&&a.y>=b.y+52&&a.x+a.width<=b.x+b.width&&a.y+a.height<=b.y+b.height-32);};
 await events['demo:settings-local'](se,{action:'size',value:.75});inside();assert.equal(win.bounds.height,293);await events['demo:settings-local'](se,{action:'size',value:.70});assert.equal(win.bounds.height,273);
 inside();const oldX=win.bounds.x;phone.bounds={...phone.bounds,x:170,width:840};phone.listeners.move();inside();assert.notEqual(win.bounds.x,oldX);
 phone.minimized=true;phone.listeners.minimize();assert.equal(win.visible,false);phone.minimized=false;phone.listeners.restore();assert.equal(win.visible,true);
 const beforeDrag={...win.bounds};events['demo:drag-start'](e);assert.deepEqual(win.bounds,beforeDrag);
 assert(sent.some(x=>x.w===win&&x.args[0]==='demo:presentation'&&x.args[1]?.active===true));
 // A screen capture restores only the selected surface, never all cached windows.
 const capture=events['demo:daily'](we,{action:'vision_capture',owner:'alice'});await tick();assert.deepEqual(shown(),[]);assert((await capture).ok);assert.deepEqual(shown(),[phone]);
 menu();assert.equal(win.parent,null);assert.equal(win.ignore,true);events['demo:pointer-hit'](e,true);assert.equal(win.ignore,false);assert.equal(win.top,true);assert.equal(win.bounds.width,900);events['demo:tools'](e);const diagnostic=tools.find(t=>t.label==='Tanılama');const pending=diagnostic.click();const notice=sent.filter(x=>x.args[0]==='demo:notice').at(-1).args[1];let resolved=false;pending.then(()=>resolved=true);
 events['demo:notice-answer']({sender:phone.webContents,senderFrame:phone.webContents.mainFrame},notice.id,0);events['demo:notice-answer'](e,notice.id,99);await tick();assert.equal(resolved,false,'Untrusted or invalid response accepted');events['demo:notice-answer'](e,notice.id,0);await pending;assert.equal(resolved,true);
 const first=diagnostic.click();const stale=sent.filter(x=>x.args[0]==='demo:notice').at(-1).args[1];const second=diagnostic.click();const latest=sent.filter(x=>x.args[0]==='demo:notice').at(-1).args[1];await first;assert.equal(win.bounds.width,900,'Old notice completion closed the replacement');events['demo:notice-answer'](e,stale.id,0);events['demo:notice-answer'](e,latest.id,0);await second;
 menu();events['demo:tools'](e);const replaced=tools.find(t=>t.label==='Tanılama').click();await events['demo:settings-local'](se,{action:'phone'});await tick();await replaced;assert.deepEqual(shown(),[phone]);
 phone.close();assert.equal(win.parent,null);assert.equal(win.ignore,true);assert.equal(win.bounds.width,210);assert.equal(win.bounds.height,273);
 assert(shown().length===0);console.log('PASS: one visible tool/HUD, last-load wins, window reuse, hidden notification, capture restoration, themed notice trust and cancellation');
})().catch(e=>{console.error(e);process.exitCode=1});
