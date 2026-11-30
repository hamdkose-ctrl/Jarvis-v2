import assert from 'node:assert/strict';
import fs from 'node:fs';
import vm from 'node:vm';
import {frameBudget,mascotHz} from './render-budget.mjs';
import {performance} from 'node:perf_hooks';
const measure=(hz,visible=true)=>{const next=frameBudget();let count=0;for(let i=0;i<600;i++)if(next(i*1000/60,hz,visible)!==null)count++;return count;};
const idle=measure(20),active=measure(30),hidden=measure(30,false);assert.equal(idle,200);assert.equal(active,300);assert.equal(hidden,0);
for(const s of ['speaking','listening','thinking','working','greeting'])assert.equal(mascotHz('connected',s,'idle',false),30);
assert.equal(mascotHz('connected','idle','idle',false),20);assert.equal(mascotHz('connected','idle','idle',true),30);
const clock=frameBudget();assert.equal(clock(0,30),0);assert.equal(clock(10000,30,false),null);assert.equal(clock(20000,30),0);assert(clock(20034,30)<.04);
const source=fs.readFileSync(new URL('./renderer.js',import.meta.url),'utf8');
const ctx=vm.createContext({});vm.runInContext(source.slice(source.indexOf('function smooth('),source.indexOf('function makeGradedMap(')),ctx);
// Original colour expression, copied from V55; check that in-place conversion is byte-identical.
const old=ctx.gradeRGB;const v55=vm.createContext({});const base=source.slice(source.indexOf('function smooth('),source.indexOf('function makeGradedMap(')).replace('function gradeRGB(r,g,b,target=null,offset=0){','function gradeRGB(r,g,b){').replace(/const out=target\|\|\[0,0,0\];[\s\S]*?return out;/,'return [r*f+2*white-12*cyan,g*f-1*white+1*cyan,b*f-2*white+2*cyan].map(v=>Math.round(Math.max(0,Math.min(255,v))));');vm.runInContext(base,v55);
const d=new Uint8ClampedArray(256*256*4);for(let i=0;i<d.length;i+=4){d[i]=i/4%256;d[i+1]=(i/1024)|0;d[i+2]=(i/4*97)%256;d[i+3]=255;}
const expect=d.slice();for(let i=0;i<expect.length;i+=4){const rgb=v55.gradeRGB(expect[i],expect[i+1],expect[i+2]);expect.set(rgb,i);}for(let i=0;i<d.length;i+=4)old(d[i],d[i+1],d[i+2],d,i);assert.deepEqual(d,expect);
// Actual main state function: redundant idle events suppressed; repeated real audio frames NOT suppressed.
const main=fs.readFileSync(new URL('./main.cjs',import.meta.url),'utf8');let sent=[],bubble=0;const stub=vm.createContext({connectionGeneration:0,connection:{mode:'connecting',state:'idle'},lastVisualState:'',officeRPC:{clear(){}},phoneWindow:null,officeWindow:null,workspace:null,settingsWindow:null,win:{isDestroyed:()=>false,webContents:{send:(_,s)=>sent.push(s)}},visualReady:false,captureBusy:false,updateSpeechBubble:()=>bubble++});vm.runInContext(main.slice(main.indexOf('function publishState('),main.indexOf('const sizes=')),stub);const push=s=>stub.publishState(s);for(let i=0;i<10;i++)push({mode:'connected',state:'idle',visible:true});assert.equal(sent.length,1);for(let i=0;i<30;i++)push({mode:'connected',state:'speaking',visible:true,mouthLevel:.8,speech:{id:'a',text:'Merhaba'}});assert.equal(sent.length,31);assert.equal(bubble,2);push({mode:'offline',state:'idle'});assert.equal(sent.length,32);assert.equal(bubble,3);
console.log(`PASS: 10-second simulated 60 Hz display: idle ${idle}, active ${active}, hidden ${hidden}; 65,536 RGB samples identical; repeated audio preserved, redundant idle and bubble messages suppressed.`);
