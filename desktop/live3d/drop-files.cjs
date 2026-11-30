'use strict';
const fs=require('node:fs/promises');
const path=require('node:path');
const LIMIT=20*1024*1024;
const TYPES={'.pdf':'application/pdf','.png':'image/png','.jpg':'image/jpeg','.jpeg':'image/jpeg','.webp':'image/webp','.gif':'image/gif','.bmp':'image/bmp','.txt':'text/plain','.md':'text/plain','.csv':'text/plain','.json':'text/plain','.log':'text/plain'};
async function describe(paths){
 const entries=[];
 for(const file of [...new Set(paths)].slice(0,10)){
  if(typeof file!=='string'||!path.isAbsolute(file))continue;
  try{const stat=await fs.stat(file);if(stat.isFile())entries.push({file,name:path.basename(file),size:stat.size,type:TYPES[path.extname(file).toLowerCase()]||''});}catch{}
 }
 return entries;
}
async function previews(entries){
 let remaining=LIMIT;const result=[];
 for(const entry of entries){
  const {file,name,size,type}=entry;const data={name,size,type,bytes:null};
  if(type&&size<=remaining){let handle;try{handle=await fs.open(file,'r');const stat=await handle.stat();if(stat.isFile()&&stat.size<=remaining){const bytes=Buffer.alloc(stat.size);let offset=0;while(offset<bytes.length){const r=await handle.read(bytes,offset,bytes.length-offset,offset);if(!r.bytesRead)break;offset+=r.bytesRead;}if(offset===bytes.length){data.bytes=bytes;data.size=stat.size;remaining-=bytes.length;}}}catch{}finally{if(handle)await handle.close().catch(()=>{});}}
  result.push(data);
 }
 return result;
}
module.exports={describe,previews,LIMIT};
