import {frameBudget,mascotHz} from './render-budget.mjs';
import {repairZipperSkin} from './garment-skin.mjs';
import {createLiveEyes} from './face-live.mjs';
import {expressionForMotion} from './face-motion.mjs';
import {names,oneShot,repetitions,danceMotions,LiveMotion,stateFace,pageMotion,pageHoldSeconds} from './motion-catalog.mjs';
import * as THREE from 'three';
import {FBXLoader} from 'three/addons/loaders/FBXLoader.js';
import {GLTFLoader} from 'three/addons/loaders/GLTFLoader.js';
import {RoomEnvironment} from 'three/addons/environments/RoomEnvironment.js';
const api=window.desktopDemo,stage=document.getElementById('stage'),message=document.getElementById('message');
let colorProfile='balanced',applyProfile=null,liveEyes=null,eyeStatus='Gözler hazırlanıyor';
const reducedMotion=window.matchMedia('(prefers-reduced-motion: reduce)');
let eyeMode='idle',eyeError='',eyesEnabled=true;
let mixer,model,action,current='rest',wanted='wave',ready=false,fps=0,bindInfo='',requestId=0;
let jarvisMode='demo',jarvisState=null,mouthLevel=0,mouthAt=-Infinity;
const liveMotion=new LiveMotion();
let modelPointerHit=()=>false;
const activeActions=new Set();
let fade=null,danceWide=false;
function useDanceLayout(wide){if(danceWide!==wide){danceWide=wide;api.setDanceLayout(wide);}}
const fadeSeconds=.32;
function report(extra=''){api.status(`PBR GLB · ${names[current]} · ${fps} FPS · ${colorProfile==='balanced'?'Dengeli renk':'Orijinal renk'}\n${bindInfo} · ${eyeStatus} · Göz modu: ${eyeMode}${extra?'\n'+extra:''}`);}
function failure(e){message.hidden=false;message.textContent='3D deneme: '+e.message;report(e.message);console.error(e);}
function setEyeMode(mode){
  eyeMode=mode;
  if(!liveEyes){eyeStatus=eyeError?'Göz katmanı HATA: '+eyeError:'Gözler hazırlanıyor';return;}
  liveEyes.state(mode);
  if(!eyesEnabled){eyeStatus='Sabit gözler';return;}
  if(mode==='speaking') eyeStatus='Canlı gözler · Konuşma';
  else if(mode==='thinking') eyeStatus='Canlı gözler · Odak';
  else eyeStatus=liveEyes?('Canlı gözler · '+({happy:'Mutlu',sad:'Üzgün',surprised:'Şaşkın',sleepy:'Uykulu',shy:'Utangaç'}[mode]||'Doğal')):'Sabit gözler';
}

// The GLB has one shared diffuse atlas. Grade its pixels without changing UVs,
// normals, metallic/roughness maps, geometry or the original file.
function smooth(a,b,x){const t=Math.max(0,Math.min(1,(x-a)/(b-a)));return t*t*(3-2*t);}
function gradeRGB(r,g,b,target=null,offset=0){
  const y=.2126*r+.7152*g+.0722*b;
  const neutral=1-smooth(14,60,Math.max(r,g,b)-Math.min(r,g,b));
  const white=smooth(155,235,y)*neutral;
  const dark=(1-smooth(22,105,y))*neutral;
  const cyan=smooth(18,90,Math.min(g,b)-r)*smooth(80,175,Math.min(g,b));
  // Retain texture detail rather than replacing the fabric with flat colors.
  const cloth=neutral*smooth(100,170,y)*(1-.65*smooth(190,250,y));
  const mid=neutral*smooth(35,85,y)*(1-smooth(125,185,y));
  const f=1-.13*white-.17*dark-.08*cloth-.18*mid;
  const out=target||[0,0,0];
  out[offset]=Math.round(Math.max(0,Math.min(255,r*f-3*white-12*cyan)));
  out[offset+1]=Math.round(Math.max(0,Math.min(255,g*f-2*white-20*cyan)));
  out[offset+2]=Math.round(Math.max(0,Math.min(255,b*f+7*white-24*cyan)));
  return out;
}
function makeGradedMap(original){
  const image=original.image,canvas=document.createElement('canvas');
  canvas.width=image.width;canvas.height=image.height;
  const ctx=canvas.getContext('2d',{willReadFrequently:true});
  if(!ctx||!canvas.width||!canvas.height)throw new Error('Renk dokusu okunamadı');
  ctx.drawImage(image,0,0);const pixels=ctx.getImageData(0,0,canvas.width,canvas.height),d=pixels.data;
  for(let i=0;i<d.length;i+=4){gradeRGB(d[i],d[i+1],d[i+2],d,i);}
  ctx.putImageData(pixels,0,0);
  const map=original.clone();map.source=new THREE.Source(canvas);map.needsUpdate=true;return map;
}
// Preserve the approved camera, model normalization and animation code.
// Match projected height to the last explicit normal size, even while the native
// viewport is resizing. Waiting for a later wide-layout flag causes a visible zoom.
function viewportFov(height,normalHeight){
 const reference=Number.isFinite(normalHeight)&&normalHeight>0?normalHeight:height;
 return 2*Math.atan(Math.tan(34*Math.PI/360)*Math.max(1,height)/Math.max(1,reference))*180/Math.PI;
}
async function init(){
const scene=new THREE.Scene(),camera=new THREE.PerspectiveCamera(34,300/390,.01,100);
camera.position.set(0,1.3,4);camera.lookAt(0,1,0);
const renderer=new THREE.WebGLRenderer({alpha:true,antialias:true,powerPreference:'default'});renderer.setPixelRatio(Math.min(devicePixelRatio,2));renderer.setClearColor(0,0);renderer.outputColorSpace=THREE.SRGBColorSpace;renderer.toneMapping=THREE.NeutralToneMapping;renderer.toneMappingExposure=.9;stage.append(renderer.domElement);
const pmrem=new THREE.PMREMGenerator(renderer),room=new RoomEnvironment();scene.environment=pmrem.fromScene(room,.04).texture;room.dispose();pmrem.dispose();const hemi=new THREE.HemisphereLight(0xffffff,0x606d7e,1.2);scene.add(hemi);const light=new THREE.DirectionalLight(0xffffff,1.8);light.position.set(-3,5,6);scene.add(light);const fill=new THREE.DirectionalLight(0xffffff,.7);fill.position.set(4,2,-4);scene.add(fill);
let layout={wide:false,normalHeight:stage.clientHeight};
// A larger viewport needs a larger FOV to keep the character the same size in pixels.
let renderW=0,renderH=0;
const size=()=>{const w=Math.max(1,stage.clientWidth),h=Math.max(1,stage.clientHeight);if(w!==renderW||h!==renderH){renderer.setSize(w,h,false);renderW=w;renderH=h;}camera.aspect=w/h;camera.fov=viewportFov(h,layout.normalHeight);camera.updateProjectionMatrix();};
api.onLayout(info=>{layout=info;size();});size();new ResizeObserver(size).observe(stage);
const modelFetch=fetch('./assets/model_glb.glb');void clipFor('idle').catch(e=>console.warn('Bekleme ön yükleme:',e));const data=await modelFetch;if(!data.ok)throw new Error('GLB dosyası okunamadı');const gltf=await new GLTFLoader().parseAsync(await data.arrayBuffer(),'');model=gltf.scene;repairZipperSkin(model);model.updateMatrixWorld(true);const bounds=new THREE.Box3().setFromObject(model),sz=bounds.getSize(new THREE.Vector3()),center=bounds.getCenter(new THREE.Vector3());if(!Number.isFinite(sz.y)||sz.y<=0)throw new Error('Geçersiz model boyutu');const wrapper=new THREE.Group(),inner=new THREE.Group();inner.add(model);inner.position.set(-center.x,-bounds.min.y,-center.z);wrapper.add(inner);wrapper.scale.setScalar(1.85/sz.y);scene.add(wrapper);
const materials=new Set(),graded=new Map();model.traverse(o=>{if(o.isMesh){for(const m of (Array.isArray(o.material)?o.material:[o.material]))if(m?.map)materials.add(m);}});
const anisotropy=Math.min(8,renderer.capabilities.getMaxAnisotropy());
for(const m of materials){
  for(const map of new Set([m.map,m.normalMap,m.roughnessMap,m.metalnessMap]))if(map){map.anisotropy=anisotropy;map.needsUpdate=true;}
  if(!graded.has(m.map))graded.set(m.map,makeGradedMap(m.map));
}
const pairs=[...materials].map(m=>({m,original:m.map,balanced:graded.get(m.map)}));
try{liveEyes=await createLiveEyes(pairs,gradeRGB,model);eyeStatus="Canlı gözler";setEyeMode(jarvisMode==='connected'?stateFace(jarvisState):'idle');liveEyes.audio(mouthLevel);}catch(e){eyeError=e.message;eyeStatus="Göz katmanı HATA: "+eyeError;console.warn(e);}
applyProfile=()=>{liveEyes?.profile(colorProfile);const balanced=colorProfile==='balanced';renderer.toneMappingExposure=balanced?.88:.9;hemi.intensity=.45;light.intensity=2.4;fill.intensity=.35;for(const p of pairs){p.m.map=balanced?p.balanced:p.original;p.m.envMapIntensity=.65;p.m.needsUpdate=true;}report();};
const pointerRay=new THREE.Raycaster(),pointerNDC=new THREE.Vector2(),pointerMeshes=[];
model.traverse(source=>{
 if(!source.isMesh)return;
 // CPU-only collision proxy: reuse geometry/materials, skin each vertex once per probe.
 // It is never added to the rendered scene and allocates no GPU resources.
 const vertices=new Float64Array(source.geometry.attributes.position.count*3),vertex=new THREE.Vector3();
 const proxy=new THREE.SkinnedMesh(source.geometry,source.material);
 proxy.getVertexPosition=(index,target)=>target.fromArray(vertices,index*3);
 pointerMeshes.push({source,proxy,vertices,vertex});
});
modelPointerHit=(x,y)=>{
 const b=renderer.domElement.getBoundingClientRect();if(x<b.left||x>=b.right||y<b.top||y>=b.bottom)return false;
 pointerNDC.set((x-b.left)/b.width*2-1,1-(y-b.top)/b.height*2);pointerRay.setFromCamera(pointerNDC,camera);
 const proxies=[];
 for(const {source,proxy,vertices,vertex} of pointerMeshes){
  if(!source.visible)continue;
  for(let i=0;i<vertices.length/3;i++)source.getVertexPosition(i,vertex).toArray(vertices,i*3);
  proxy.matrixWorld.copy(source.matrixWorld);proxy.computeBoundingSphere();proxies.push(proxy);
 }
 return pointerRay.intersectObjects(proxies,false).some(hit=>!(Array.isArray(hit.object.material)?hit.object.material:[hit.object.material]).every(m=>m.visible===false||m.opacity===0));
};
applyProfile();mixer=new THREE.AnimationMixer(model);mixer.addEventListener('finished',onMotionFinished);mixer.addEventListener('loop',onMotionLoop);ready=true;message.hidden=true;
const budget=frameBudget();let lastFPS=performance.now(),frames=0;renderer.setAnimationLoop(t=>{const visible=!document.hidden||!window.__jarvisVisualReady;const dt=budget(t,mascotHz(jarvisMode,jarvisState,current,!!fade),visible);if(!visible){frames=0;lastFPS=t;}if(dt===null)return;const held=press?.moved===true;if(!held){advanceFade(dt);mixer.update(dt);if(current===pageMotion&&liveMotion.pageOpen&&liveMotion.pageShowing&&jarvisState==='idle'&&action?.time>=pageHoldSeconds&&!action.paused){action.time=pageHoldSeconds;action.paused=true;mixer.update(0);}}const next=reducedMotion.matches||held?null:liveMotion.tick(dt);if(next)void switchMotion(next);if(performance.now()-mouthAt>200&&mouthLevel!==0){mouthLevel=0;liveEyes?.audio(0);}liveEyes?.update(dt);renderer.render(scene,camera);if(lastPointer&&performance.now()-lastPointerSample>=80)refreshPointerHit();if(!window.__jarvisVisualReady&&liveEyes&&action){window.__jarvisVisualReady=true;api.ready();}frames++;if(t-lastFPS>=1000){fps=Math.round(frames*1000/(t-lastFPS));lastFPS=t;frames=0;report();}});
renderer.domElement.addEventListener('webglcontextlost',e=>{e.preventDefault();failure(new Error('WebGL bağlamı kayboldu. Pencereyi yeniden aç.'));});
await switchMotion(wanted);
 // Draw the first real frame explicitly instead of waiting for a hidden window's RAF.
 if(!window.__jarvisVisualReady&&liveEyes&&action){
   mixer.update(0);liveEyes.update(0);renderer.render(scene,camera);
   window.__jarvisVisualReady=true;api.ready();
 }
}
const cache=new Map();
async function clipFor(id){
  if(cache.has(id))return cache.get(id);
  const loading=(async()=>{const r=await fetch(`./assets/${id}.fbx`);if(!r.ok)throw new Error('FBX okunamadı: '+id);const src=new FBXLoader().parse(await r.arrayBuffer(),'');const c=src.animations?.[0];if(!c)throw new Error('FBX hareketi bulunamadı: '+id);
    // Desktop walking stays in place. Keep the source vertical bounce and rotations.
    if(id==='walk')for(const track of c.tracks){const binding=THREE.PropertyBinding.parseTrackName(track.name);if(/Hips$/.test(binding.nodeName)&&binding.propertyName==='position')for(let i=3;i<track.values.length;i+=3){track.values[i]=track.values[0];track.values[i+2]=track.values[2];}}
    return c;})();
  cache.set(id,loading);
  try{return await loading;}catch(e){if(cache.get(id)===loading)cache.delete(id);throw e;}
}
// Interruption-safe weighted blend. Imported FBX clips are unchanged.
function beginFade(next){
  const weights=new Map([...activeActions].map(a=>[a,a.getEffectiveWeight()]));
  fade={next,weights,elapsed:0,duration:danceWide?.55:fadeSeconds};
}
function advanceFade(dt){
  if(!fade)return;
  const f=fade;f.elapsed=Math.min(f.duration,f.elapsed+dt);
  const t=f.elapsed/f.duration,u=t*t*(3-2*t);
  for(const [a,initial] of f.weights){
    a.setEffectiveWeight(initial+( (a===f.next?1:0)-initial)*u);
  }
  if(t>=1){
    for(const a of [...activeActions])if(a!==f.next){a.stop();activeActions.delete(a);}
    fade=null;
    if(!danceMotions.has(current))useDanceLayout(false);
  }
}
function onMotionFinished(event){
  if(event.action===action&&oneShot.has(current)&&wanted===current){
    const next=jarvisMode==='demo'?'idle':liveMotion.finished(current);
    if(next)void switchMotion(next);
  }
}
function onMotionLoop(event){
  if(event.action!==action||current!==wanted)return;
  const next=liveMotion.loop(current);if(next)void switchMotion(next);
}
async function switchMotion(id){
  if(!Object.hasOwn(names,id))return;
  wanted=id;const ticket=++requestId;if(!ready)return;
  try{
    if(id==='rest'){
      action=null;beginFade(null);current=id;setEyeMode('idle');bindInfo='Orijinal sabit poz';message.hidden=true;report();return;
    }
    const clip=await clipFor(id);
    if(ticket!==requestId)return;
    const bad=[];for(const t of clip.tracks){try{const p=THREE.PropertyBinding.parseTrackName(t.name),n=THREE.PropertyBinding.findNode(model,p.nodeName);if(!n||!(p.propertyName in n))bad.push(t.name);}catch{bad.push(t.name);}}
    if(bad.length)throw new Error(`${id}: ${bad.length} uyumsuz kanal; mevcut hareket korundu.`);
    const next=mixer.clipAction(clip),alreadyActive=activeActions.has(next);
    // Do not rewind a looping animation when the same state is selected again.
    if(next===action&&!oneShot.has(id)&&next.isRunning())return;
    const previousWeight=alreadyActive?next.getEffectiveWeight():0;
    if(!alreadyActive||oneShot.has(id)||!next.isRunning())next.reset();
    next.setEffectiveWeight(previousWeight).setEffectiveTimeScale(1);
    next.clampWhenFinished=oneShot.has(id);
    const repeat=oneShot.has(id)?repetitions[id]:Infinity;
    next.setLoop(repeat===1?THREE.LoopOnce:THREE.LoopRepeat,repeat);
    if(danceMotions.has(id))useDanceLayout(true);
    next.play();activeActions.add(next);action=next;beginFade(next);
    current=id;
    setEyeMode(jarvisMode==='connected'?stateFace(jarvisState):expressionForMotion(id));
    bindInfo=`Kanal ${clip.tracks.length}/${clip.tracks.length} · ${clip.duration.toFixed(2)} sn · Orijinal FBX · ${oneShot.has(id)?'Tek sefer':'Döngü'}`;message.hidden=true;report();
  }catch(e){if(ticket===requestId){liveMotion.failed(id,current);wanted=current;failure(e);}}
}
api.onPresentation?.(info=>{if(info?.active===false){const next=liveMotion.dismissPresentation();if(next)void switchMotion(next);}else if(!reducedMotion.matches)liveMotion.present(info?.active===true);});
api.onJarvisState(info=>{
  const next=liveMotion.receive(info.mode,info.state);jarvisMode=info.mode;jarvisState=info.state;
  // Update audio even when the state has not changed; do not restart clips.
  mouthLevel=jarvisMode==='connected'&&jarvisState==='speaking'?info.mouthLevel||0:0;mouthAt=performance.now();liveEyes?.audio(mouthLevel);
  if(next){setEyeMode(jarvisMode==='connected'?stateFace(jarvisState):'idle');void switchMotion(next);}
});
api.onMotion(id=>{if(id.startsWith('eyes_')){
  if(!liveEyes){report('Göz katmanı başlatılamadı: '+(eyeError||'henüz yükleniyor'));return;}
  eyesEnabled=id!=='eyes_fixed';
  if(id==='eyes_auto'||id==='eyes_fixed'){liveEyes.auto(eyesEnabled);setEyeMode(jarvisMode==='connected'?stateFace(jarvisState):expressionForMotion(current));}
  else if(id==='eyes_blink'){liveEyes.blink();eyeStatus='Canlı gözler · Kırpma';}
  else if(id==='eyes_double'){liveEyes.doubleBlink();eyeStatus='Canlı gözler · Çift kırpma';}
  else if(id==='eyes_wink_left'||id==='eyes_wink_right'){liveEyes.wink(id==='eyes_wink_left'?'left':'right');eyeStatus='Canlı gözler · Tek göz kırpma';}
  else if(id==='eyes_demo'){liveEyes.demo();eyeStatus='Canlı gözler · İfade demosu';}
  else {const mode=({eyes_happy:'happy',eyes_sad:'sad',eyes_surprised:'surprised',eyes_sleepy:'sleepy',eyes_shy:'shy',eyes_talk:'speaking',eyes_focus:'thinking'})[id];if(mode){liveEyes.expression(mode);eyeStatus='Canlı gözler · İfade testi';}}
  report();return;}
if(id==='color_original'||id==='color_balanced'){colorProfile=id==='color_original'?'original':'balanced';applyProfile?.();return;}if(jarvisMode==='demo')void switchMotion(id);});
let press=null,dragFrame=null;
let lastPointer=null,pointerFrame=null,pointerValue=null,lastPointerSample=0,uiPointerHeld=false;
function pointerHitAt(x,y){
 if(!Number.isFinite(x)||!Number.isFinite(y))return false;
 if(document.querySelector('dialog[open]'))return true;
 const target=document.elementFromPoint(x,y);if(!target)return false;
 if(target.closest('button,input,textarea,select,summary,.hud-composer,.jarvis-dialog'))return true;
 return !liveMotion.pageOpen&&modelPointerHit(x,y);
}
function refreshPointerHit(){
 if(!api.pointerHit)return;
 lastPointerSample=performance.now();
 const hit=!!press||uiPointerHeld||!!lastPointer&&pointerHitAt(lastPointer.x,lastPointer.y);
 if(hit!==pointerValue){pointerValue=hit;api.pointerHit(hit);}
}
function queuePointerHit(point){
 if(!api.pointerHit)return;
 if(point&&Number.isFinite(point.x)&&Number.isFinite(point.y))lastPointer=point;
 if(pointerFrame===null)pointerFrame=requestAnimationFrame(()=>{pointerFrame=null;refreshPointerHit();});
}
if(api.pointerHit){
 // Electron forwards mousemove while the native window ignores mouse input.
 document.addEventListener('mousemove',e=>queuePointerHit({x:e.clientX,y:e.clientY}),{passive:true});
 document.addEventListener('mouseleave',()=>{lastPointer=null;refreshPointerHit();});
 document.addEventListener('pointerdown',e=>{if(e.button===0&&e.target.closest('button,input,textarea,select,summary,.hud-composer,.jarvis-dialog')){uiPointerHeld=true;refreshPointerHit();}},true);
 for(const name of ['pointerup','pointercancel'])document.addEventListener(name,e=>{uiPointerHeld=false;lastPointer={x:e.clientX,y:e.clientY};refreshPointerHit();},true);
 window.addEventListener('blur',()=>{uiPointerHeld=false;lastPointer=null;refreshPointerHit();});
 api.onPointerProbe?.(point=>{pointerValue=null;queuePointerHit(point);});
 api.onHUD?.(()=>{pointerValue=null;queuePointerHit();});
 api.pointerHit(false);
}
function flushDrag(){if(dragFrame!==null){cancelAnimationFrame(dragFrame);dragFrame=null;}if(press?.moved)api.moveDrag();}
stage.addEventListener('pointerdown',e=>{if(e.button!==0||document.body.classList.contains('hud-open'))return;press={x:e.screenX,y:e.screenY,moved:false,id:e.pointerId};stage.setPointerCapture(e.pointerId);api.startDrag();refreshPointerHit();});
stage.addEventListener('pointermove',e=>{if(!press||press.id!==e.pointerId)return;if(Math.hypot(e.screenX-press.x,e.screenY-press.y)>5)press.moved=true;if(press.moved&&dragFrame===null)dragFrame=requestAnimationFrame(()=>{dragFrame=null;if(press?.moved)api.moveDrag();});});
function end(e,click){if(!press||press.id!==e.pointerId)return;const moved=press.moved;flushDrag();press=null;api.endDrag();refreshPointerHit();if(click&&!moved){if(jarvisMode==='demo')void switchMotion(wanted==='talk'||wanted==='talk2'?'idle':'talk');else if(jarvisMode==='connected')api.talk();}}
stage.addEventListener('pointerup',e=>end(e,true));stage.addEventListener('pointercancel',e=>end(e,false));stage.addEventListener('lostpointercapture',e=>end(e,false));stage.addEventListener('contextmenu',e=>{e.preventDefault();api.menu();});
init().catch(failure);
