'use strict';
const net=require('node:net');
function connectParent(env=process.env){
 const port=Number(env.JARVIS_MASCOT_PORT),token=env.JARVIS_MASCOT_TOKEN;
 delete env.JARVIS_MASCOT_PORT;delete env.JARVIS_MASCOT_TOKEN;
 if(!Number.isInteger(port)||port<1||port>65535||!/^[0-9a-f]{64}$/.test(token||''))return Promise.reject(Error('JARVIS IPC bilgisi eksik.'));
 return new Promise((resolve,reject)=>{
  const wire=net.createConnection({host:'127.0.0.1',port});
  const timer=setTimeout(()=>{wire.destroy();reject(Error('JARVIS IPC baglanti zaman asimi.'));},5000);
  wire.on('error',err=>{clearTimeout(timer);reject(err);wire.destroy();});
  wire.once('connect',()=>{clearTimeout(timer);wire.write(token+'\n');resolve(wire);});
 });
}
const STATES=new Set(['idle','listening','thinking','working','speaking','greeting']);
const normalize=s=>STATES.has(s)?s:'idle';
function attachParent(input,publish,ended,officeReply=()=>{},revealChat=()=>{}){
 let buffer='',closed=false,timer;
 const close=()=>{if(closed)return;closed=true;clearTimeout(timer);publish({mode:'offline',state:'idle'});ended();};
 function arm(){clearTimeout(timer);timer=setTimeout(()=>{if(!closed)publish({mode:'offline',state:'idle'});},3500);timer.unref?.();}
 publish({mode:'connecting',state:'idle'});arm();input.setEncoding('utf8');
 input.on('data',chunk=>{if(closed)return;buffer+=chunk;let i;while((i=buffer.indexOf('\n'))>=0){const line=buffer.slice(0,i);buffer=buffer.slice(i+1);if(line.length>2097152){close();return;}try{const msg=JSON.parse(line);if(msg?.v===1&&msg.kind==='office_reply'){officeReply(msg);continue;}if(msg?.v===1&&msg.kind==='reveal_chat'){revealChat();continue;}if(msg?.v!==1||msg.kind!=='state'||typeof msg.state!=='string')continue;const state={mode:'connected',state:normalize(msg.state),mouthLevel:0};if(typeof msg.owner==='string'&&msg.owner.length>0&&msg.owner.length<=128)state.owner=msg.owner;if(state.state==='speaking'&&typeof msg.mouthLevel==='number'&&Number.isFinite(msg.mouthLevel))state.mouthLevel=Math.max(0,Math.min(1,msg.mouthLevel));if(state.state==='speaking'&&typeof msg.speech?.id==='string'&&msg.speech.id.length<=200&&typeof msg.speech?.text==='string'&&msg.speech.text.trim())state.speech={id:msg.speech.id,text:msg.speech.text.slice(0,361)};if(typeof msg.reply?.id==='string'&&msg.reply.id.length<=200&&typeof msg.reply?.text==='string'&&msg.reply.text.trim())state.reply={id:msg.reply.id,text:msg.reply.text.slice(0,361)};for(const flag of ['micEnabled','soundEnabled'])if(typeof msg[flag]==='boolean')state[flag]=msg[flag];if(typeof msg.visible==='boolean')state.visible=msg.visible;publish(state);arm();}catch{}}if(buffer.length>2097152)close();});
 input.once('end',close);input.once('error',close);input.once('close',close);input.resume();return close;
}
module.exports={attachParent,connectParent};
