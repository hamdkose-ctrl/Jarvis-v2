'use strict';
const {randomUUID}=require('node:crypto');
const OPS=new Set(['snapshot','save','submit','control','verify','artifact','workspace','settings','chat','files','study','daily']);
function createOfficeRPC(write,connected,timeout=12000){
 const pending=new Map();
 function reply(msg){const p=pending.get(msg?.id);if(!p)return;pending.delete(msg.id);clearTimeout(p.timer);p.resolve(msg.ok?{ok:true,data:msg.data}:{ok:false,error:String(msg.error||'İşlem tamamlanamadı.')});}
 function clear(error='JARVIS bağlantısı kesildi.'){for(const [id,p] of pending){clearTimeout(p.timer);p.resolve({ok:false,error});pending.delete(id);}}
 function call(op,args={}){
  if(!OPS.has(op)||!args||typeof args!=='object'||Array.isArray(args))return Promise.resolve({ok:false,error:'Geçersiz ofis işlemi.'});
  if(!connected())return Promise.resolve({ok:false,error:'Gerçek JARVIS motoru bağlı değil.'});
  const speechStop=typeof args.owner==='string'&&!!args.owner&&((op==='study'&&args.action==='stop'&&Object.keys(args).length===2)||(op==='chat'&&args.action==='send'&&args.text==='dur'&&Object.keys(args).length===3));
  if(pending.size&&(!speechStop||[...pending.values()].some(p=>p.speechStop)))return Promise.resolve({ok:false,error:'Önceki ofis isteği sürüyor.'});
  const id=randomUUID().replace(/-/g,'');let line;try{line=JSON.stringify({v:1,kind:'office_request',id,op,args})+'\n';}catch{return Promise.resolve({ok:false,error:'Geçersiz veri.'});}
  if(Buffer.byteLength(line)>131072)return Promise.resolve({ok:false,error:'Ofis isteği çok büyük.'});
  return new Promise(resolve=>{const timer=setTimeout(()=>{pending.delete(id);resolve({ok:false,error:'Ofis yanıtı alınamadı. İşlemi yeniden göndermeden önce görevleri yenile.'});},(op==='daily'&&args.action==='vision_capture'||op==='study'||op==='chat'&&args.action==='upload'||op==='files'&&['list','search','inventory','excel','import_folder','preview'].includes(args.action))?Math.max(timeout,180000):op==='settings'&&args.action==='phone_run'&&args.op==='camera_preview'?5000:op==='settings'&&['run','phone_run'].includes(args.action)?Math.max(timeout,180000):op==='settings'&&args.section==='phone'?Math.max(timeout,30000):timeout);timer.unref?.();pending.set(id,{resolve,timer,speechStop});try{write(line);}catch{clear();}});
 }
 return {call,reply,clear};
}
module.exports={createOfficeRPC};
