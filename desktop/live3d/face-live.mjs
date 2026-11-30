import * as THREE from 'three';
import {REGION,EYES,EyeMotion,eyeTransform,eyeBasis,H,V} from './face-motion.mjs';
const canvas=(w,h)=>Object.assign(document.createElement('canvas'),{width:w,height:h});
async function bitmap(url){const r=await fetch(url);if(!r.ok)throw new Error(`Göz dokusu: ${url} (HTTP ${r.status})`);return createImageBitmap(await r.blob());}
export async function createLiveEyes(pairs,gradeRGB){
  if(!pairs.length||pairs.some(p=>p.original.image.width!==2048||p.original.image.height!==2048||p.original.flipY!==false))throw new Error('Göz UV düzeni eşleşmedi');
  const [clean,mask,normalClean,mrClean]=await Promise.all(['face_clean','face_eye_mask','face_normal_clean','face_mr_clean'].map(n=>bitmap(`./assets/${n}.png`)));
  const {x,y,w,h,atlas}=REGION,patch=canvas(w,h),ctx=patch.getContext('2d');
  const tex=new THREE.CanvasTexture(patch);tex.flipY=false;tex.colorSpace=THREE.SRGBColorSpace;tex.generateMipmaps=false;tex.minFilter=THREE.LinearFilter;tex.magFilter=THREE.LinearFilter;
  const enabled={value:0},colorGrade={value:1},faceTex={value:tex},rect={value:new THREE.Vector4(x/atlas,y/atlas,w/atlas,h/atlas)};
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
      if(source.image.width!==atlas||source.image.height!==atlas||source.flipY!==false)throw new Error('PBR göz haritası eşleşmedi');
      if(!corrected.has(source)){
        const c=canvas(atlas,atlas),cc=c.getContext('2d');cc.drawImage(source.image,0,0);cc.drawImage(patchImage,x,y);
        const map=source.clone();map.source=new THREE.Source(c);map.needsUpdate=true;corrected.set(source,map);
      }
    }
  }
  clean.close();mask.close();normalClean.close();mrClean.close();
  for(const {m} of pairs){
    for(const field of ['normalMap','roughnessMap','metalnessMap'])if(corrected.has(m[field]))m[field]=corrected.get(m[field]);
    m.onBeforeCompile=shader=>{
      shader.uniforms.jarvisColorGrade=colorGrade;shader.uniforms.jarvisEyeEnabled=enabled;shader.uniforms.jarvisEyeMap=faceTex;shader.uniforms.jarvisEyeRect=rect;
      shader.fragmentShader='uniform float jarvisColorGrade;\nuniform float jarvisEyeEnabled;\nuniform sampler2D jarvisEyeMap;\nuniform vec4 jarvisEyeRect;\n'+shader.fragmentShader;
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
          if (jarvisColorGrade > 0.5) {
            vec2 u=vMapUv;
            float region=smoothstep(0.76,0.82,u.x)*(1.0-smoothstep(0.97,1.0,u.x))*smoothstep(0.045,0.095,u.y)*(1.0-smoothstep(0.245,0.285,u.y));
            float peak=max(diffuseColor.g,diffuseColor.b);
            float cyan=smoothstep(0.025,0.18,min(diffuseColor.g,diffuseColor.b)-diffuseColor.r)*smoothstep(0.04,0.18,peak);
            float dark=(1.0-smoothstep(0.018,0.09,peak))*(1.0-cyan);
            outgoingLight *= 1.0-0.40*region*dark;
            // Mouth-only brightness: local face axes, not a global exposure change.
            vec2 mouthDelta=u*2048.0-vec2(1892.0,351.0);
            vec2 mouthLocal=vec2(dot(mouthDelta,vec2(0.219,0.976)),dot(mouthDelta,vec2(0.976,-0.219)));
            float mouthRegion=(1.0-smoothstep(36.0,43.0,abs(mouthLocal.x)))*(1.0-smoothstep(22.0,29.0,abs(mouthLocal.y)));
            vec3 displayColor=mix(vec3(0.008,0.48,0.67),vec3(0.008,0.56,0.76),mouthRegion);
            outgoingLight=mix(outgoingLight,displayColor*(0.82+0.18*clamp(peak,0.0,1.0)),region*cyan*0.93);
          }
        #endif
        #include <opaque_fragment>`);
    };m.customProgramCacheKey=()=> 'jarvis-live-face-v20';m.needsUpdate=true;
  }
  let profile='balanced',last=null;const motion=new EyeMotion(),localSprites=new WeakMap();
  function draw(p){
    const key=[profile,...p.eyes.flat().map(v=>v.toFixed(3)),...p.mouth.map(v=>v.toFixed(2))].join(':');if(last===key)return;last=key;
    const {base,sprites}=profiles.get(profile);ctx.setTransform(1,0,0,1,0,0);ctx.clearRect(0,0,w,h);ctx.drawImage(base,0,0);
    EYES.forEach((e,i)=>{
      const [open,width,tilt,arch]=p.eyes[i],sprite=sprites[i];
      const {h:H,v:V}=eyeBasis(e);
      ctx.save();ctx.translate(e.x-x,e.y-y);
      if(Math.abs(arch)<.05){
        const t=eyeTransform(open,width,tilt,e);ctx.transform(t.a,t.b,t.c,t.d,0,0);ctx.drawImage(sprite,e.left-e.x,e.top-e.y);
      }else{
        // Reproject into the eye-local frame only for the curved happy eye.
        // The eye center stays fixed; no gaze translation is applied.
        let local=localSprites.get(sprite);if(!local){local=canvas(128,128);const lc=local.getContext('2d');lc.translate(64,64);lc.transform(H[0],V[0],H[1],V[1],0,0);lc.drawImage(sprite,e.left-e.x,e.top-e.y);localSprites.set(sprite,local);}
        ctx.transform(H[0],H[1],V[0],V[1],0,0);ctx.rotate(tilt);ctx.scale(width*e.widthScale,1);
        for(let k=0;k<128;k++){const u=(k+.5-64)/(32/e.widthScale);const curve=arch*(Math.max(0,1-u*u)-.65);ctx.drawImage(local,k,0,1,128,k-64,-64*open+curve,1,128*open);}
      }
      ctx.restore();
    });
    // One crisp mouth line. Keep all surrounding face pixels free of glow.
    const [rawWidth,curve,opening]=p.mouth;
    // Preserve expressive curvature/opening, but never shrink the visible mouth below 44 atlas pixels.
    const mw=Math.max(44,rawWidth);
    ctx.save();ctx.translate(1892-x,351-y);ctx.transform(H[0],H[1],V[0],V[1],0,0);
    const mouthColor=profile==='balanced'?'#49e1f2':'#62ebfa';
    const drawArc=(width,bend)=>{ctx.beginPath();ctx.moveTo(-width/2,0);ctx.quadraticCurveTo(0,2*bend,width/2,0);};
    ctx.lineCap='round';ctx.lineJoin='round';
    ctx.shadowColor='transparent';ctx.shadowBlur=0;ctx.shadowOffsetX=0;ctx.shadowOffsetY=0;ctx.strokeStyle=mouthColor;ctx.lineWidth=7.1;
    if(opening>2.5){
      ctx.beginPath();
      ctx.moveTo(-mw/2,0);
      ctx.quadraticCurveTo(0,2*curve-opening,mw/2,0);
      ctx.quadraticCurveTo(0,2*curve+opening,-mw/2,0);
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
    profile:p=>{profile=p;colorGrade.value=p==='balanced'?1:0;last=null;},
    auto:on=>{motion.setEnabled(on);last=null;},
    state:mode=>{motion.setMode(mode||'idle');},
    blink:()=>{if(!motion.enabled)motion.setEnabled(true);motion.blink();},
    doubleBlink:()=>{if(!motion.enabled)motion.setEnabled(true);motion.doubleBlink();},
    wink:side=>{if(!motion.enabled)motion.setEnabled(true);motion.wink(side);},
    expression:mode=>{if(!motion.enabled)motion.setEnabled(true);motion.show(mode);},
    demo:()=>{if(!motion.enabled)motion.setEnabled(true);motion.demo();}
  };
}
