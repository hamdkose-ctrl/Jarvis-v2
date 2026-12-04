'use strict';
const assert=require('node:assert/strict');
const {pageSize,split}=require('./workspace-room.js');
const {workspaceDimensions}=require('./layout.cjs');
assert.deepEqual(workspaceDimensions({width:1920,height:1040}),{width:1280,height:840});
assert.deepEqual(workspaceDimensions({width:720,height:480}),{width:720,height:480});
// Portrait and landscape documents must stay fully readable without distortion.
for(const [w,h,nw,nh] of [[610,620,560,740],[300,420,1600,900],[900,280,800,1200]]){
 const page=pageSize(w,h,nw,nh);
 assert(page.width<=w&&page.height<=h);
 assert(Math.abs(page.width/page.height-nw/nh)<1e-8);
 const wide=pageSize(w,h,nw,nh,'width');
 assert.equal(wide.width,w);
 assert.equal(wide.height,w*nh/nw);
}
assert.equal(pageSize(0,10,20,30),null);
assert.equal(pageSize(300,420,NaN,30),null);
assert.equal(pageSize(400,600,560,740,'custom',999).width,1200);
assert.equal(pageSize(400,600,560,740,'custom',1).width,80);
// Dragging and keyboard sizing remain bounded and store only proportions.
const prefs=new Map();global.localStorage={getItem:key=>prefs.get(key)??null,setItem:(key,value)=>prefs.set(key,value)};
function fixture(){const attributes={},properties={};return {
 host:{style:{setProperty:(key,value)=>properties[key]=value},getBoundingClientRect:()=>({left:20,width:1000})},
 handle:{setAttribute:(key,value)=>attributes[key]=value,setPointerCapture:()=>{}},attributes,properties
};}
let f=fixture(),dispose=split(f.host,f.handle,{key:'study'});
assert.equal(f.attributes['aria-valuenow'],'60');
f.handle.onpointerdown({button:0,pointerId:1,preventDefault(){}});
f.handle.onpointermove({clientX:1500});f.handle.onpointerup();
assert.equal(f.attributes['aria-valuenow'],'76');
assert.equal(prefs.get('jarvis.workspace.split.study'),'0.76');
dispose();assert.equal(f.handle.onpointermove,null);
f=fixture();dispose=split(f.host,f.handle,{key:'study'});
assert.equal(f.attributes['aria-valuenow'],'76');
f.handle.onkeydown({key:'ArrowLeft',preventDefault(){}});
assert.equal(f.attributes['aria-valuenow'],'73');
f.handle.onkeydown({key:'Home',preventDefault(){}});
assert.equal(f.attributes['aria-valuenow'],'60');
f.handle.ondblclick();assert.equal(f.properties['--pane-share'],'60%');dispose();
delete global.localStorage;
console.log('PASS: portrait/landscape fit, zoom limits, bounded split, keyboard, preferences and disposal');
