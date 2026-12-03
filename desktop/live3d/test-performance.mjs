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
// Reference palette keeps local texture contrast while cooling whites and darkening cloth.
const grade=(r,g,b)=>Array.from(ctx.gradeRGB(r,g,b));
const white=grade(255,255,255),charcoal=grade(100,100,100),cyan=grade(20,240,240);
assert(white[2]>white[0]&&white[2]>white[1]&&white.every(v=>v>=200&&v<240),'Off-white fabric lost its cool tone');
assert(charcoal.every(v=>v>=65&&v<90),'Anthracite cloth became flat black or light grey');
assert(cyan[1]>cyan[0]+100&&cyan[2]>cyan[0]+100,'Turquoise accents lost their colour');
let previous=-1;
for(let value=0;value<256;value++){
 const rgb=grade(value,value,value);assert(rgb.every(v=>Number.isInteger(v)&&v>=0&&v<=255));
 const luminance=.2126*rgb[0]+.7152*rgb[1]+.0722*rgb[2];assert(luminance>=previous,'Texture tones inverted');previous=luminance;
}
// Actual main state function: redundant idle events suppressed; repeated real audio frames NOT suppressed.
const main=fs.readFileSync(new URL('./main.cjs',import.meta.url),'utf8');let sent=[],bubble=0;const stub=vm.createContext({connectionGeneration:0,connection:{mode:'connecting',state:'idle'},lastVisualState:'',officeRPC:{clear(){}},phoneWindow:null,officeWindow:null,workspace:null,settingsWindow:null,win:{isDestroyed:()=>false,webContents:{send:(_,s)=>sent.push(s)}},visualReady:false,captureBusy:false,updateSpeechBubble:()=>bubble++});vm.runInContext(main.slice(main.indexOf('function publishState('),main.indexOf('const sizes=')),stub);const push=s=>stub.publishState(s);for(let i=0;i<10;i++)push({mode:'connected',state:'idle',visible:true});assert.equal(sent.length,1);for(let i=0;i<30;i++)push({mode:'connected',state:'speaking',visible:true,mouthLevel:.8,speech:{id:'a',text:'Merhaba'}});assert.equal(sent.length,31);assert.equal(bubble,2);push({mode:'offline',state:'idle'});assert.equal(sent.length,32);assert.equal(bubble,3);
console.log(`PASS: 10-second simulated 60 Hz display: idle ${idle}, active ${active}, hidden ${hidden}; cool off-white/anthracite/turquoise palette and texture tone order preserved; repeated audio preserved, redundant idle and bubble messages suppressed.`);

// Native resize events can arrive before the layout message. No frame may zoom.
const viewport=vm.createContext({});vm.runInContext(source.slice(source.indexOf('function viewportFov('),source.indexOf('async function init(')),viewport);
const referenceHeight=273,projection=h=>h/Math.tan(viewport.viewportFov(h,referenceHeight)*Math.PI/360),normalProjection=projection(referenceHeight);
for(const height of [273,492,415,273,390,273])assert(Math.abs(projection(height)-normalProjection)<1e-8,'Viewport resize changed projected mascot size');
assert.equal(viewport.viewportFov(390,390),34,'Explicit size selection must retain normal field of view');
console.log('PASS: normal, wide, menu and restore viewports keep projected mascot height stable, even before layout notification');
