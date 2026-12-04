import assert from 'node:assert/strict';
import fs from 'node:fs';
import {repairZipperSkin,ZIPPER_REST} from './garment-skin.mjs';
// Read the real GLB geometry/weights, with only the Three object wrappers substituted.
const bytes=fs.readFileSync(new URL('./assets/model_glb.glb',import.meta.url));
const length=bytes.readUInt32LE(12),gltf=JSON.parse(bytes.subarray(20,20+length)),binary=bytes.subarray(28+length);
function attribute(key){const id=gltf.meshes[0].primitives[0].attributes[key],a=gltf.accessors[id],v=gltf.bufferViews[a.bufferView],size=Number(a.type.at(-1)),Type=({5126:Float32Array,5123:Uint16Array,5121:Uint8Array})[a.componentType],start=(v.byteOffset||0)+(a.byteOffset||0),data=new Type(binary.buffer.slice(binary.byteOffset+start,binary.byteOffset+start+a.count*size*Type.BYTES_PER_ELEMENT));return wrap(data,size);}
function wrap(data,size){return {array:data,count:data.length/size,getX:i=>data[i*size],getY:i=>data[i*size+1],getZ:i=>data[i*size+2],setXYZW(i,...values){data.set(values,i*size);},clone(){return wrap(data.slice(),size);}};}
function geometry(attributes){return {attributes,clone(){return geometry(Object.fromEntries(Object.entries(attributes).map(([k,v])=>[k,v.clone()])));}};}
const original=geometry({position:attribute('POSITION'),skinIndex:attribute('JOINTS_0'),skinWeight:attribute('WEIGHTS_0')}),bones=gltf.skins[0].joints.map(i=>({name:gltf.nodes[i].name}));
const mesh={isSkinnedMesh:true,geometry:original,skeleton:{bones}},model={traverse:fn=>fn(mesh)},spine=bones.findIndex(b=>b.name==='Spine2'),hips=bones.findIndex(b=>b.name==='Hips');
let hipWeight=0;for(const [i] of ZIPPER_REST)for(let k=0;k<4;k++)if(original.attributes.skinIndex.array[i*4+k]===hips)hipWeight+=original.attributes.skinWeight.array[i*4+k];
assert(hipWeight/ZIPPER_REST.length>.8,'Fixture must reproduce the detached pull binding');
assert.equal(repairZipperSkin(model),141);
assert.notEqual(mesh.geometry,original);
const changed=new Set(ZIPPER_REST.map(([i])=>i));
for(let i=0;i<original.attributes.position.count;i++){
 assert.deepEqual([...mesh.geometry.attributes.position.array.slice(i*3,i*3+3)],[...original.attributes.position.array.slice(i*3,i*3+3)]);
 for(const field of ['skinIndex','skinWeight'])assert.deepEqual([...mesh.geometry.attributes[field].array.slice(i*4,i*4+4)],changed.has(i)?field==='skinIndex'?[spine,0,0,0]:[1,0,0,0]:[...original.attributes[field].array.slice(i*4,i*4+4)]);
}
assert(hipWeight>100,'Source weights must remain untouched');
const bad=geometry({position:attribute('POSITION'),skinIndex:attribute('JOINTS_0'),skinWeight:attribute('WEIGHTS_0')});bad.attributes.position.array[ZIPPER_REST[0][0]*3]+=.01;mesh.geometry=bad;
assert.throws(()=>repairZipperSkin(model),/kaynak köşesi/);assert.equal(mesh.geometry,bad,'Mismatched source cannot be partially modified');
console.log('PASS: actual GLB pull binding, 141 rigid chest vertices, untouched source/shape/body weights and mismatch fence');
