'use strict';
const {createHash}=require('node:crypto');
async function collectArtifact(args,call,connected){
 let total=0,digest='',offset=0,parts=[];
 do{
  if(!connected())throw Error('Ofis bağlantısı kesildi.');
  const r=await call('artifact',{...args,offset});if(!r?.ok)throw Error(r?.error||'Teslim okunamadı.');const p=r.data;
  if(!p||p.owner!==args.owner||p.name!==args.name||p.offset!==offset||!Number.isInteger(p.total)||p.total<4||p.total>22369624||p.total%4||!/^[a-f0-9]{64}$/.test(p.digest)||typeof p.part!=='string'||p.part.length!==Math.min(1000000,p.total-offset)||!/^[A-Za-z0-9+/]+={0,2}$/.test(p.part))throw Error('Teslim bölümü geçersiz.');
  if(offset===0){total=p.total;digest=p.digest;}else if(p.total!==total||p.digest!==digest)throw Error('Teslim değişti.');
  parts.push(p.part);offset+=p.part.length;
 }while(offset<total);
 const encoded=parts.join('');if(createHash('sha256').update(encoded,'ascii').digest('hex')!==digest)throw Error('Teslim özeti uyuşmuyor.');
 const bytes=Buffer.from(encoded,'base64');if(!bytes.length||bytes.toString('base64')!==encoded)throw Error('Teslim kodlaması geçersiz.');return {bytes,digest};
}
module.exports={collectArtifact};
