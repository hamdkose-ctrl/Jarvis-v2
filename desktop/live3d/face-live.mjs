import * as THREE from 'three';
import {EyeMotion} from './face-motion.mjs';
import {REGION,FACE_EYES,FACE_MOUTH} from './face-layout.mjs';
const canvas=(w,h)=>Object.assign(document.createElement('canvas'),{width:w,height:h});
async function bitmap(url){const r=await fetch(url);if(!r.ok)throw new Error(`Göz dokusu: ${url} (HTTP ${r.status})`);return createImageBitmap(await r.blob());}
export async function createLiveEyes(pairs,gradeRGB,model){
  if(!pairs.length||pairs.some(p=>p.original.image.width!==REGION.atlas||p.original.image.height!==REGION.atlas||p.original.flipY!==false))throw new Error('Göz UV düzeni eşleşmedi');
  // Correct the source model's baked facial relief once, on a geometry clone.
  // Exact rest-position checks prevent applying these points to another model.
  const surfaceResponse=await fetch('./assets/face_surface.json');
  if(!surfaceResponse.ok)throw new Error('Yüz yüzeyi okunamadı');
  const surface=await surfaceResponse.json(),meshes=[];
  model.traverse(o=>{if(o.isSkinnedMesh)meshes.push(o);});
  const mesh=meshes.find(o=>o.geometry.attributes.position.count===surface.vertices);
  if(!mesh)throw new Error('Yüz geometrisi eşleşmedi');
  const source=mesh.geometry.attributes.position;
  for(const [i,x,y,z] of surface.points){
    if(i>=source.count||Math.abs(source.getX(i)-x)>1e-5||Math.abs(source.getY(i)-y)>1e-5||Math.abs(source.getZ(i)-z)>1e-5)throw new Error('Yüz yüzeyi kaynak modelle eşleşmedi');
  }
  const geometry=mesh.geometry.clone();
  for(const [i,,,,z] of surface.points)geometry.attributes.position.setZ(i,z);
  geometry.attributes.position.needsUpdate=true;mesh.geometry=geometry;
  const [clean,normalClean,mrClean]=await Promise.all(['face_clean','face_normal_clean','face_mr_clean'].map(n=>bitmap(`./assets/${n}.png`)));
  const {x,y,w,h,atlas}=REGION;
  const profiles=new Map();
  for(const name of ['original','balanced']){
    const base=canvas(w,h),bc=base.getContext('2d',{willReadFrequently:true});bc.drawImage(clean,0,0);
    if(name==='balanced'){const pixels=bc.getImageData(0,0,w,h),d=pixels.data;for(let i=0;i<d.length;i+=4)gradeRGB(d[i],d[i+1],d[i+2],d,i);bc.putImageData(pixels,0,0);}
    const tex=new THREE.CanvasTexture(base);tex.flipY=false;tex.colorSpace=THREE.SRGBColorSpace;profiles.set(name,tex);
  }
  const balancedPalette={value:1};
  const enabled={value:1},faceTex={value:profiles.get('original')},rect={value:new THREE.Vector4(x/atlas,y/atlas,w/atlas,h/atlas)};
  const eyes=FACE_EYES.map(p=>({value:new THREE.Vector2(...p)}));
  const eyePose=[{value:new THREE.Vector4(1,1,0,0)},{value:new THREE.Vector4(1,1,0,0)}];
  const mouthCenter={value:new THREE.Vector2(...FACE_MOUTH)},mouthPose={value:new THREE.Vector3(55,7,0)};
  const corrected=new Map();
  for(const {m} of pairs){
    for(const [field,patchImage] of [['normalMap',normalClean],['roughnessMap',mrClean],['metalnessMap',mrClean]]){
      const source=m[field];if(!source)continue;
      if(source.image.width!==source.image.height||source.flipY!==false)throw new Error('PBR göz haritası eşleşmedi');
      if(!corrected.has(source)){
        const factor=source.image.width/atlas,c=canvas(source.image.width,source.image.height),cc=c.getContext('2d');cc.drawImage(source.image,0,0);cc.drawImage(patchImage,x*factor,y*factor,w*factor,h*factor);
        const map=source.clone();map.source=new THREE.Source(c);map.needsUpdate=true;corrected.set(source,map);
      }
    }
  }
  clean.close();normalClean.close();mrClean.close();
  const declarations=`uniform float jarvisEyeEnabled;
    uniform float jarvisBalancedPalette;
    uniform sampler2D jarvisEyeMap;
    uniform vec4 jarvisEyeRect;
    uniform vec2 jarvisEye0,jarvisEye1,jarvisMouth;
    uniform vec4 jarvisPose0,jarvisPose1;
    uniform vec3 jarvisMouthPose;
    varying vec3 vJarvisFacePosition;
    float jarvisSweatCloth(vec3 rgb,vec3 p){
      float lightFabric=smoothstep(0.20,0.42,dot(rgb,vec3(0.2126,0.7152,0.0722)));
      float neutral=1.0-smoothstep(0.08,0.20,max(rgb.r,max(rgb.g,rgb.b))-min(rgb.r,min(rgb.g,rgb.b)));
      return smoothstep(0.58,0.62,p.y)*lightFabric*neutral*jarvisBalancedPalette;
    }
    vec3 jarvisSweatDetail(vec3 rgb,vec3 p){
      float cloth=jarvisSweatCloth(rgb,p);
      // Strengthen existing fabric/stitch shading without brightening white highlights.
      rgb-=max(vec3(0.55,0.56,0.60)-rgb,vec3(0.0))*0.12*cloth;
      float pull=(1.0-smoothstep(0.020,0.030,abs(p.x)))
        *smoothstep(0.952,0.961,p.y)*(1.0-smoothstep(1.024,1.032,p.y))
        *smoothstep(0.24,0.255,p.z)*jarvisBalancedPalette;
      // The zipper pull is neutral silver; retain the original etched shading.
      return mix(rgb,vec3(dot(rgb,vec3(0.2126,0.7152,0.0722))),pull*0.92);
    }
    vec3 jarvisLowerClothes(vec3 rgb,vec3 p){
      float neutral=1.0-smoothstep(0.03,0.12,max(rgb.r,max(rgb.g,rgb.b))-min(rgb.r,min(rgb.g,rgb.b)));
      float luminance=dot(rgb,vec3(0.2126,0.7152,0.0722));
      // Keep off-white toe caps, laces/soles and turquoise inserts intact.
      float grey=neutral*(1.0-smoothstep(0.26,0.48,luminance))*jarvisBalancedPalette;
      float legs=1.0-smoothstep(0.30,0.34,abs(p.x));
      float trousers=smoothstep(0.20,0.24,p.y)*(1.0-smoothstep(0.65,0.70,p.y))*legs;
      float shoes=(1.0-smoothstep(0.20,0.25,p.y))*legs;
      vec3 factor=vec3(1.0);
      factor=mix(factor,vec3(0.58,0.59,0.65),trousers*grey);
      factor=mix(factor,vec3(0.52,0.54,0.62),shoes*grey);
      return rgb*factor;
    }
    float jarvisStroke(float distance,float radius){
      float aa=max(fwidth(distance),0.00025);
      return 1.0-smoothstep(radius-aa,radius+aa,distance);
    }
    // Original mascot eye: tall rounded arch with a separate inner light dot.
    float jarvisEllipse(vec2 p,vec2 radii){
      float a=length(p/radii),b=length(p/(radii*radii));
      return b<0.0001?-min(radii.x,radii.y):a*(a-1.0)/b;
    }
    vec2 jarvisEye(vec2 p,vec2 center,vec4 pose){
      vec2 q=p-center;
      float c=cos(pose.z),s=sin(pose.z);
      q=mat2(c,-s,s,c)*q;
      float hw=0.057*pose.y;
      float arch=(0.078-pose.w*0.0007)*pose.x;
      float baseline=-arch*0.5;
      vec2 eq=q-vec2(0.0,baseline);
      float distance=eq.y>=0.0?abs(jarvisEllipse(eq,vec2(hw,max(arch,0.002))))
        :min(length(eq-vec2(-hw,0.0)),length(eq-vec2(hw,0.0)));
      // A collapsed arch is a clean closed eyelid, with no lingering dot.
      float closed=length(q-vec2(clamp(q.x,-hw,hw),0.0));
      distance=mix(closed,distance,smoothstep(0.06,0.25,pose.x));
      float radius=mix(0.003,0.013,smoothstep(0.03,0.6,pose.x));
      vec2 dotQ=q-vec2(0.028*pose.y,-0.025*pose.x);
      float dotDistance=jarvisEllipse(dotQ,vec2(0.0065*pose.y,max(0.002,0.0125*pose.x)));
      float aa=max(fwidth(dotDistance),0.00025);
      float dotLight=(1.0-smoothstep(-aa,aa,dotDistance))*smoothstep(0.10,0.35,pose.x);
      float core=max(jarvisStroke(distance,radius),dotLight);
      float halo=exp(-pow(max(distance-radius,0.0)/0.024,2.0));
      halo=max(halo,exp(-pow(max(dotDistance,0.0)/0.016,2.0))*smoothstep(0.10,0.35,pose.x));
      return vec2(core,halo);
    }
    vec2 jarvisLips(vec2 p){
      vec2 q=p-jarvisMouth;
      float hw=jarvisMouthPose.x*0.0007;
      float bend=jarvisMouthPose.y*0.003;
      float opening=jarvisMouthPose.z*0.0022;
      float cx=clamp(q.x,-hw,hw),u=cx/hw;
      float arc=length(q-vec2(cx,bend*(u*u-0.5)));
      float oval=abs(length(q/vec2(hw,max(opening,0.002)))-1.0)*min(hw,max(opening,0.002));
      float distance=mix(arc,oval,smoothstep(0.003,0.012,opening));
      return vec2(jarvisStroke(distance,0.0105),exp(-pow(max(distance-0.0105,0.0)/0.018,2.0)));
    }`;
  for(const {m} of pairs){
    for(const field of ['normalMap','roughnessMap','metalnessMap'])if(corrected.has(m[field]))m[field]=corrected.get(m[field]);
    m.onBeforeCompile=shader=>{
      Object.assign(shader.uniforms,{jarvisEyeEnabled:enabled,jarvisBalancedPalette:balancedPalette,jarvisEyeMap:faceTex,jarvisEyeRect:rect,jarvisEye0:eyes[0],jarvisEye1:eyes[1],jarvisPose0:eyePose[0],jarvisPose1:eyePose[1],jarvisMouth:mouthCenter,jarvisMouthPose:mouthPose});
      // Model-local coordinates follow the imported skin without UV stretching.
      shader.vertexShader='varying vec3 vJarvisFacePosition;\n'+shader.vertexShader.replace('#include <begin_vertex>','#include <begin_vertex>\nvJarvisFacePosition=position;');
      shader.fragmentShader=declarations+'\n'+shader.fragmentShader.replace('void main() {','void main() {\nfloat jarvisInk=0.0;float jarvisHalo=0.0;');
      const chunk=THREE.ShaderChunk.map_fragment.replace('diffuseColor *= sampledDiffuseColor;',`if(jarvisEyeEnabled>0.5){
        vec2 uv=(vMapUv-jarvisEyeRect.xy)/jarvisEyeRect.zw;
        if(all(greaterThanEqual(uv,vec2(0.0)))&&all(lessThanEqual(uv,vec2(1.0)))){
          vec2 edge=min(uv,1.0-uv);
          sampledDiffuseColor=mix(sampledDiffuseColor,texture2D(jarvisEyeMap,uv),smoothstep(0.0,0.012,min(edge.x,edge.y)));
        }
      }
      sampledDiffuseColor.rgb=jarvisLowerClothes(sampledDiffuseColor.rgb,vJarvisFacePosition);
      sampledDiffuseColor.rgb=jarvisSweatDetail(sampledDiffuseColor.rgb,vJarvisFacePosition);
      diffuseColor *= sampledDiffuseColor;`);
      shader.fragmentShader=shader.fragmentShader.replace('#include <roughnessmap_fragment>','#include <roughnessmap_fragment>\nroughnessFactor=mix(roughnessFactor,max(roughnessFactor,0.88),jarvisSweatCloth(diffuseColor.rgb,vJarvisFacePosition));').replace('#include <normal_fragment_maps>','vec3 jarvisClothBaseNormal=normal;\n#include <normal_fragment_maps>\nnormal=normalize(mix(jarvisClothBaseNormal,normal,1.0-0.30*jarvisSweatCloth(diffuseColor.rgb,vJarvisFacePosition)));').replace('#include <map_fragment>',chunk).replace('#include <opaque_fragment>',`
        #ifdef USE_MAP
        if(jarvisEyeEnabled>0.5){
          vec2 p=vJarvisFacePosition.xy;
          float plane=smoothstep(0.18,0.24,vJarvisFacePosition.z)
            *smoothstep(1.13,1.17,p.y)*(1.0-smoothstep(1.53,1.58,p.y))
            *(1.0-smoothstep(0.29,0.34,abs(p.x)));
          // Remove every baked mark, including detached UV islands of the old eyes.
          // White hood fabric stays outside this dark/saturated surface mask.
          float mask=plane*(1.0-smoothstep(0.18,0.4,diffuseColor.r));
          vec2 left=jarvisEye(p,jarvisEye0,jarvisPose0),right=jarvisEye(p,jarvisEye1,jarvisPose1);
          vec2 lips=jarvisLips(p);
          float mark=max(max(left.x,right.x),lips.x);
          jarvisInk=mark*mask;jarvisHalo=max(max(left.y,right.y),lips.y)*mask;
          vec2 sheenQ=(p-vec2(-0.10,1.45))/vec2(0.32,0.24);
          float sheen=exp(-dot(sheenQ,sheenQ)*2.0);
          outgoingLight=mix(outgoingLight,vec3(0.002,0.003,0.004)+sheen*vec3(0.008,0.009,0.011),mask);
        }
        #endif
        #include <opaque_fragment>`).replace('#include <tonemapping_fragment>','#include <tonemapping_fragment>\ngl_FragColor.rgb+=vec3(0.0,0.055,0.05)*jarvisHalo;gl_FragColor.rgb=mix(gl_FragColor.rgb,vec3(0.0,0.98,0.92),jarvisInk);');
    };m.customProgramCacheKey=()=> 'jarvis-live-face-arch-dot-v5';m.needsUpdate=true;
  }
  const motion=new EyeMotion();
  return {
    update:dt=>{const p=motion.step(dt);eyePose.forEach((u,i)=>u.value.fromArray(p.eyes[i]));mouthPose.value.fromArray(p.mouth);},
    audio:level=>motion.audio(level),
    profile:p=>{faceTex.value=profiles.get(p)||profiles.get('original');balancedPalette.value=p==='balanced'?1:0;},
    auto:on=>motion.setEnabled(on),state:mode=>motion.setMode(mode||'idle'),
    blink:()=>{if(!motion.enabled)motion.setEnabled(true);motion.blink();},
    doubleBlink:()=>{if(!motion.enabled)motion.setEnabled(true);motion.doubleBlink();},
    wink:side=>{if(!motion.enabled)motion.setEnabled(true);motion.wink(side);},
    expression:mode=>{if(!motion.enabled)motion.setEnabled(true);motion.show(mode);},
    demo:()=>{if(!motion.enabled)motion.setEnabled(true);motion.demo();}
  };
}
