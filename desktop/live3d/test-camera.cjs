'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm');
const {webcrypto}=require('node:crypto');
function nodes(){const m=new Map();return id=>{if(!m.has(id))m.set(id,{hidden:true,disabled:false,textContent:'',value:'',classList:{add(){},remove(){}},append(){},replaceChildren(){},setAttribute(){},removeAttribute(k){delete this[k]},close(){},play:async()=>{},readyState:2,videoWidth:480,videoHeight:270});return m.get(id);};}
function timerEnv(){let n=0;const timers=new Map();return {setTimeout(fn,ms){timers.set(++n,{fn,ms});return n;},clearTimeout(id){timers.delete(id);},timers};}
(async()=>{
 const $=nodes(),events={},calls=[],t=timerEnv();let stopped=0,acquired=0;
 const track={stop(){stopped++},addEventListener(){}};const stream={getTracks:()=>[track],getVideoTracks:()=>[track]};
 const document={hidden:false,addEventListener:(k,f)=>events[k]=f,createElement:()=>({getContext:()=>({drawImage(){}}),toDataURL:()=> 'data:image/jpeg;base64,AAAA'})};
 vm.runInNewContext(fs.readFileSync('backend/phone_camera_client.js','utf8'),{$,document,addEventListener:(k,f)=>events[k]=f,isSecureContext:true,navigator:{mediaDevices:{getUserMedia:async opts=>{assert.equal(opts.audio,false);acquired++;return stream;}}},localStorage:{jk:'paired'},crypto:webcrypto,Uint8Array,AbortController,...t,fetch:async(path,opts)=>{assert.equal(path,'/api/live-camera');assert.equal(opts.headers['X-Token'],'paired');calls.push(JSON.parse(opts.body));return {ok:true,json:async()=>({ok:true})};}});
 assert.equal(acquired,0);await $('tool-live-camera').onclick();assert.equal(acquired,1);assert.deepEqual(calls.map(x=>x.op),['start','frame']);assert.equal(calls[0].session,calls[1].session);assert.equal($('live-camera-video').srcObject,stream);
 document.hidden=true;events.visibilitychange();await Promise.resolve();assert.equal(stopped,1);assert.equal(calls.at(-1).op,'stop');assert.equal($('live-camera-video').srcObject,null);assert.equal($('tool-live-camera').disabled,false);
 // Desktop: a fresh frame is displayed, a stopped or disconnected stream clears it.
 const el=nodes(),ev={},tim=timerEnv(),reqs=[];let disconnected,respond;
 const state={owner:'alice',name:'Alice',running:true,camera_ready:true,scope:'secure',tailscale:{state:'running'},https:{active:true}};
 const doc={hidden:false,getElementById:el,createElement:tag=>nodes()(tag),addEventListener:(k,f)=>ev[k]=f};
 const api={request:async q=>{reqs.push(q);if(q.op==='camera_preview')return new Promise(r=>respond=r);return {ok:true,data:state};},onDisconnected:f=>disconnected=f};
 vm.runInNewContext(fs.readFileSync('phone.js','utf8'),{document:doc,window:{jarvisPhone:api,addEventListener(){},confirm:()=>true},...tim,console});
 const flush=()=>new Promise(r=>setImmediate(r));await flush();el('preview-toggle').onclick();assert.equal(reqs.at(-1).op,'camera_preview');respond({ok:true,data:{owner:'alice',active:true,image:'data:image/jpeg;base64,AAAA'}});await flush();assert.equal(el('preview-box').hidden,false);assert.equal(el('preview-image').src,'data:image/jpeg;base64,AAAA');
 el('preview-toggle').onclick();assert.equal(el('preview-box').hidden,true);assert.equal(el('preview-image').src,undefined);el('preview-toggle').onclick();disconnected();respond({ok:true,data:{owner:'alice',active:true,image:'data:image/jpeg;base64,AAAA'}});await flush();assert.equal(el('preview-box').hidden,true);
 console.log('PASS: explicit mobile sharing, no audio, stop when hidden, desktop preview, stale reply after disconnect ignored');
})().catch(e=>{console.error(e);process.exitCode=1});
