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
const main=fs.readFileSync(new URL('./main.cjs',import.meta.url),'utf8');let sent=[],bubble=0;const stub=vm.createContext({connectionGeneration:0,connection:{mode:'connecting',state:'idle'},lastVisualState:'',officeRPC:{clear(){}},phoneWindow:null,officeWindow:null,workspace:null,settingsWindow:null,menuBounds:null,win:{isDestroyed:()=>false,webContents:{send:(_,s)=>sent.push(s)}},visualReady:false,captureBusy:false,updateSpeechBubble:()=>bubble++});vm.runInContext(main.slice(main.indexOf("let lastHUDCaption=''"),main.indexOf('const sizes=')),stub);const push=s=>stub.publishState(s);for(let i=0;i<10;i++)push({mode:'connected',state:'idle',visible:true});assert.equal(sent.length,1);for(let i=0;i<30;i++)push({mode:'connected',state:'speaking',visible:true,mouthLevel:.8,speech:{id:'a',text:'Merhaba'}});assert.equal(sent.length,31);assert.equal(bubble,2);push({mode:'offline',state:'idle'});assert.equal(sent.length,32);assert.equal(bubble,3);
console.log(`PASS: 10-second simulated 60 Hz display: idle ${idle}, active ${active}, hidden ${hidden}; cool off-white/anthracite/turquoise palette and texture tone order preserved; repeated audio preserved, redundant idle and bubble messages suppressed.`);

// Native resize events can arrive before the layout message. No frame may zoom.
const viewport=vm.createContext({});vm.runInContext(source.slice(source.indexOf('function viewportFov('),source.indexOf('async function init(')),viewport);
const referenceHeight=273,projection=h=>h/Math.tan(viewport.viewportFov(h,referenceHeight)*Math.PI/360),normalProjection=projection(referenceHeight);
for(const height of [273,492,415,273,390,273])assert(Math.abs(projection(height)-normalProjection)<1e-8,'Viewport resize changed projected mascot size');
assert.equal(viewport.viewportFov(390,390),34,'Explicit size selection must retain normal field of view');
console.log('PASS: normal, wide, menu and restore viewports keep projected mascot height stable, even before layout notification');

// Execute the actual office loop without WebGL: pause must stop simulation, not camera input.
const officeSource=fs.readFileSync(new URL('./office/ofis3d.js',import.meta.url),'utf8');
const loopStart=officeSource.lastIndexOf('  _dongu(now) {'),loopEnd=officeSource.indexOf('\n  // Kapaklar',loopStart);
const loopMethod=officeSource.slice(loopStart,loopEnd).trim().replace(/^_dongu\(now\)/,'function officeFrame(now)');
let hiddenOffice=false,draws=0,controlMoves=false,updates=0;
const officeContext=vm.createContext({requestAnimationFrame:()=>1,document:{get hidden(){return hiddenOffice}}});vm.runInContext(loopMethod,officeContext);
const office={duraklat:true,_renderDirty:true,_frameBudget:frameBudget(),kap:{clientWidth:800},saat:{elapsedTime:0},kontrol:{update:()=>{updates++;const changed=controlMoves;controlMoves=false;return changed;}},_dongu(){},_kaydirmaSiniri(){},_dakika:()=>600,_dkT:0,masalar:new Map(),_zarflariIlerlet(){},_mekanizmalar(){},sahne:{},kamera:{},renderer:{render(){draws++;},shadowMap:{}},_etiketleriYerlestir(){},_sonGun:0,_gunIsigi(){}};
const frame=t=>officeContext.officeFrame.call(office,t);
frame(0);assert.equal(draws,1,'Paused office did not draw its initial/dirty frame');assert.equal(office.saat.elapsedTime,0);
for(let t=40;t<400;t+=40)frame(t);assert.equal(draws,1,'Paused scene kept redrawing without interaction');
controlMoves=true;frame(440);assert.equal(draws,2,'Pause blocked camera movement');assert.equal(office.saat.elapsedTime,0,'Camera movement resumed people');
office._renderDirty=true;frame(480);assert.equal(draws,3,'Paused resize/lighting change was not drawn');
office.duraklat=false;frame(520);assert(office.saat.elapsedTime>0);const drawn=draws;hiddenOffice=true;frame(560);assert.equal(draws,drawn,'Hidden office rendered');
console.log('PASS: paused office camera/dirty frames work; idle pause and hidden windows draw nothing');

// Shared geometry/material/texture resources and non-mesh lines are released once.
const disposeStart=officeSource.lastIndexOf('  yokEt() {'),disposeEnd=officeSource.lastIndexOf('\n  }\n}');
const disposeBody=officeSource.slice(disposeStart+'  yokEt() {'.length,disposeEnd);
const disposeContext=vm.createContext({cancelAnimationFrame(){}});vm.runInContext('function disposeOffice(){'+disposeBody+'}',disposeContext);
const released={geometry:0,material:0,texture:0,shadow:0,context:0};
const geometry={dispose(){released.geometry++;}},texture={isTexture:true,dispose(){released.texture++;}},material={map:texture,normalMap:texture,dispose(){released.material++;}},shadow={dispose(){released.shadow++;}};
const disposed={_raf:1,_ro:{disconnect(){}},kontrol:{dispose(){}},sahne:{traverse(fn){fn({isMesh:true,geometry,material});fn({isMesh:true,geometry,material});fn({geometry,material:[material]});fn({shadow});},environment:texture},renderer:{dispose(){},forceContextLoss(){released.context++;},domElement:{remove(){}}},katman:{remove(){}},lejant:{remove(){}},ipucu:{remove(){}}};
disposeContext.disposeOffice.call(disposed);disposeContext.disposeOffice.call(disposed);
assert.deepEqual(released,{geometry:1,material:1,texture:1,shadow:1,context:1});console.log('PASS: office GPU resources, shadow map and context released once across repeated close');

// Late logo loading must repaint a paused scene, and must not revive a closed one.
const badgeStart=officeSource.indexOf('  _logo(r) {'),badgeEnd=officeSource.indexOf('\n  // Modüler',badgeStart);
const badgeMethod=officeSource.slice(badgeStart,badgeEnd).trim().replace(/^_logo\(r\)/,'function createBadge(r)');
let loadBadge;class BadgeNode{constructor(geometry,material){this.geometry=geometry;this.material=material;this.children=[];this.position={};this.rotation={};}add(...nodes){this.children.push(...nodes);}}
const badgeContext=vm.createContext({silindir:()=>new BadgeNode(),malzeme:()=>({}),THREE:{Group:BadgeNode,Mesh:BadgeNode,CircleGeometry:class{},MeshBasicMaterial:class{constructor(options){Object.assign(this,options)}},SRGBColorSpace:'srgb',TextureLoader:class{load(url,ready,progress,error){loadBadge={ready,error}}}}});vm.runInContext(badgeMethod,badgeContext);
const owner={ayar:{logo:'local-logo.svg'},_renderDirty:false};const badge=badgeContext.createBadge.call(owner,.64);assert.equal(badge.children[1].visible,false);loadBadge.ready({});assert.equal(badge.children[1].visible,true);assert(owner._renderDirty,'Late logo left paused office blank');
const closedOwner={ayar:{logo:'local-logo.svg'},_renderDirty:false,_disposed:true};const closedBadge=badgeContext.createBadge.call(closedOwner,.64);let disposedLogo=0;loadBadge.ready({dispose(){disposedLogo++}});assert.equal(disposedLogo,1);assert.equal(closedBadge.children[1].visible,false);assert.equal(closedOwner._renderDirty,false);
console.log('PASS: late logo triggers one dirty repaint; disposed office releases a late image without reviving');
