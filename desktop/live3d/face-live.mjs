import * as THREE from 'three';
import {EyeMotion,eyeTransform,eyeBasis} from './face-motion.mjs';
import {REGION,EYES,H,V,MOUTH,MOUTH_SCALE} from './face-layout.mjs';
const canvas=(w,h)=>Object.assign(document.createElement('canvas'),{width:w,height:h});
async function bitmap(url){const r=await fetch(url);if(!r.ok)throw new Error(`Göz dokusu: ${url} (HTTP ${r.status})`);return createImageBitmap(await r.blob());}
export async function createLiveEyes(pairs,gradeRGB){
  if(!pairs.length||pairs.some(p=>p.original.image.width!==REGION.atlas||p.original.image.height!==REGION.atlas||p.original.flipY!==false))throw new Error('Göz UV düzeni eşleşmedi');
  const [clean,mask,normalClean,mrClean]=await Promise.all(['face_clean','face_eye_mask','face_normal_clean','face_mr_clean'].map(n=>bitmap(`./assets/${n}.png`)));
  const {x,y,w,h,atlas}=REGION,scale=Math.min(1,512/Math.max(w,h)),patch=canvas(Math.round(w*scale),Math.round(h*scale)),ctx=patch.getContext('2d');
  const tex=new THREE.CanvasTexture(patch);tex.flipY=false;tex.colorSpace=THREE.SRGBColorSpace;tex.generateMipmaps=false;tex.minFilter=THREE.LinearFilter;tex.magFilter=THREE.LinearFilter;
  const enabled={value:0},faceTex={value:tex},rect={value:new THREE.Vector4(x/atlas,y/atlas,w/atlas,h/atlas)};
  const profiles=new Map();
  for(const [name,map] of [['original',pairs[0].original],['balanced',pairs[0].balanced]]){
    const base=canvas(w,h),bc=base.getContext('2d',{willReadFrequently:true});bc.drawImage(clean,0,0);
    if(name==='balanced'){const pixels=bc.getImageData(0,0,w,h),d=pixels.data;for(let i=0;i<d.length;i+=4){gradeRGB(d[i],d[i+1],d[i+2],d,i);}bc.putImageData(pixels,0,0);}
    const sprites=EYES.map(e=>{const c=canvas(e.w,e.h),sc=c.getContext('2d');sc.drawImage(map.image,e.left,e.top,e.w,e.h,0,0,e.w,e.h);sc.globalCompositeOperation='destination-in';sc.drawImage(mask,e.left-x,e.top-y,e.w,e.h,0,0,e.w,e.h);return c;});profiles.set(name,{base,sprites});
  }
  const corrected=new Map();
  for(const {m} of pairs){
    for(const [field,patchImage] of [['normalMap',normalClean],['roughnessMap',mrClean],['metalnessMap',mrClean]]){
      const source=m[field];if(!source)continue;
      if(source.image.width!==source.image.height||source.flipY!==false)throw new Error('PBR göz haritası eşleşmedi');
      if(!corrected.has(source)){
        const factor=source.image.width/atlas;const c=canvas(source.image.width,source.image.height),cc=c.getContext('2d');cc.drawImage(source.image,0,0);cc.drawImage(patchImage,x*factor,y*factor,w*factor,h*factor);
        const map=source.clone();map.source=new THREE.Source(c);map.needsUpdate=true;corrected.set(source,map);
      }
    }
  }
  clean.close();mask.close();normalClean.close();mrClean.close();
  for(const {m} of pairs){
    for(const field of ['normalMap','roughnessMap','metalnessMap'])if(corrected.has(m[field]))m[field]=corrected.get(m[field]);
    m.onBeforeCompile=shader=>{
      shader.uniforms.jarvisEyeEnabled=enabled;shader.uniforms.jarvisEyeMap=faceTex;shader.uniforms.jarvisEyeRect=rect;
      shader.fragmentShader='uniform float jarvisEyeEnabled;\nuniform sampler2D jarvisEyeMap;\nuniform vec4 jarvisEyeRect;\n'+shader.fragmentShader;
      const chunk=THREE.ShaderChunk.map_fragment.replace('diffuseColor *= sampledDiffuseColor;',`if (jarvisEyeEnabled > 0.5) {
        vec2 faceUV=(vMapUv-jarvisEyeRect.xy)/jarvisEyeRect.zw;
        if (all(greaterThanEqual(faceUV,vec2(0.0))) && all(lessThanEqual(faceUV,vec2(1.0)))) {
          vec2 edge=min(faceUV,1.0-faceUV);
          float blend=smoothstep(0.0,0.012,min(edge.x,edge.y));
          sampledDiffuseColor=mix(sampledDiffuseColor,texture2D(jarvisEyeMap,faceUV),blend);
        }
      }
      diffuseColor *= sampledDiffuseColor;`);
      if(!chunk.includes('jarvisEyeEnabled'))throw new Error('Three.js göz shader uyumsuzluğu');
      shader.fragmentShader=shader.fragmentShader.replace('#include <map_fragment>',chunk);
      shader.fragmentShader=shader.fragmentShader.replace('#include <opaque_fragment>',`
        #ifdef USE_MAP
          if (jarvisEyeEnabled > 0.5) {
            vec2 faceUV=(vMapUv-jarvisEyeRect.xy)/jarvisEyeRect.zw;
            if (all(greaterThanEqual(faceUV,vec2(0.0))) && all(lessThanEqual(faceUV,vec2(1.0)))) {
              vec3 ink=texture2D(jarvisEyeMap,faceUV).rgb;
              float cyan=smoothstep(0.08,0.22,min(ink.g,ink.b)-ink.r);
              float dark=1.0-smoothstep(0.08,0.18,max(ink.r,max(ink.g,ink.b)));
              vec2 edge=min(faceUV,1.0-faceUV);
              float blend=smoothstep(0.0,0.12,min(edge.x,edge.y));
              outgoingLight=mix(outgoingLight,vec3(0.006,0.009,0.012),dark*blend);
              outgoingLight=mix(outgoingLight,vec3(0.001,0.75,0.80),cyan);
            }
          }
        #endif
        #include <opaque_fragment>`);
    };m.customProgramCacheKey=()=> 'jarvis-live-face-4k-v1';m.needsUpdate=true;
  }
  let profile='balanced',last=null;const motion=new EyeMotion(),localSprites=new WeakMap();
  function draw(p){
    const key=[profile,...p.eyes.flat().map(v=>v.toFixed(3)),...p.mouth.map(v=>v.toFixed(2))].join(':');if(last===key)return;last=key;
    const {base,sprites}=profiles.get(profile);ctx.setTransform(1,0,0,1,0,0);ctx.clearRect(0,0,patch.width,patch.height);ctx.scale(scale,scale);ctx.drawImage(base,0,0);
    EYES.forEach((e,i)=>{
      const [open,width,tilt,arch]=p.eyes[i],sprite=sprites[i];
      const {h:H,v:V}=eyeBasis(e);
      ctx.save();ctx.translate(e.x-x,e.y-y);
      if(Math.abs(arch)<.05){
        const t=eyeTransform(open,width,tilt,e);ctx.transform(t.a,t.b,t.c,t.d,0,0);ctx.drawImage(sprite,e.left-e.x,e.top-e.y);
      }else{
        // Reproject into the eye-local frame only for the curved happy eye.
        // The eye center stays fixed; no gaze translation is applied.
        let local=localSprites.get(sprite);if(!local){local=canvas(384,384);const lc=local.getContext('2d');lc.translate(192,192);lc.transform(H[0],V[0],H[1],V[1],0,0);lc.drawImage(sprite,e.left-e.x,e.top-e.y);localSprites.set(sprite,local);}
        ctx.transform(H[0],H[1],V[0],V[1],0,0);ctx.rotate(tilt);ctx.scale(width*e.widthScale,1);
        for(let k=0;k<384;k++){const u=(k+.5-192)/(96/e.widthScale);const curve=arch*3*(Math.max(0,1-u*u)-.65);ctx.drawImage(local,k,0,1,384,k-192,-192*open+curve,1,384*open);}
      }
      ctx.restore();
    });
    // One crisp mouth line. Keep all surrounding face pixels free of glow.
    const [rawWidth,curve,opening]=p.mouth;
    // Preserve expressive curvature/opening, but never shrink the visible mouth below 44 atlas pixels.
    const mw=Math.max(44,rawWidth)*MOUTH_SCALE;
    ctx.save();ctx.translate(MOUTH[0]-x,MOUTH[1]-y);ctx.transform(H[0],H[1],V[0],V[1],0,0);
    const mouthColor=profile==='balanced'?'#49e1f2':'#62ebfa';
    const drawArc=(width,bend)=>{ctx.beginPath();ctx.moveTo(-width/2,0);ctx.quadraticCurveTo(0,2*bend*MOUTH_SCALE,width/2,0);};
    ctx.lineCap='round';ctx.lineJoin='round';
    ctx.shadowColor='transparent';ctx.shadowBlur=0;ctx.shadowOffsetX=0;ctx.shadowOffsetY=0;ctx.strokeStyle=mouthColor;ctx.lineWidth=7.1*MOUTH_SCALE;
    if(opening>2.5){
      ctx.beginPath();
      ctx.moveTo(-mw/2,0);
      ctx.quadraticCurveTo(0,(2*curve-opening)*MOUTH_SCALE,mw/2,0);
      ctx.quadraticCurveTo(0,(2*curve+opening)*MOUTH_SCALE,-mw/2,0);
      ctx.closePath();
      ctx.fillStyle='#0b1013';
      ctx.fill();
      // Single visible contour only on the top lip to prevent an inner nested-line look.
      drawArc(mw,curve-opening*.46);
      ctx.stroke();
    }else{
      drawArc(mw,curve);
      ctx.stroke();
    }
    ctx.restore();
    tex.needsUpdate=true;enabled.value=1;
  }
  return {
    update:dt=>draw(motion.step(dt)),
    audio:level=>motion.audio(level),
    profile:p=>{profile=p;last=null;},
    auto:on=>{motion.setEnabled(on);last=null;},
    state:mode=>{motion.setMode(mode||'idle');},
    blink:()=>{if(!motion.enabled)motion.setEnabled(true);motion.blink();},
    doubleBlink:()=>{if(!motion.enabled)motion.setEnabled(true);motion.doubleBlink();},
    wink:side=>{if(!motion.enabled)motion.setEnabled(true);motion.wink(side);},
    expression:mode=>{if(!motion.enabled)motion.setEnabled(true);motion.show(mode);},
    demo:()=>{if(!motion.enabled)motion.setEnabled(true);motion.demo();}
  };
}
