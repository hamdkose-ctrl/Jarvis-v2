const assert=require('node:assert/strict');const {PassThrough}=require('node:stream');const {attachParent}=require('./parent-state.cjs');const input=new PassThrough();let events=[],ends=0;attachParent(input,s=>events.push(s),()=>ends++);input.write('{"v":1,"kind":"state","state":"speak');input.write('ing"}\n');assert.deepEqual(events.at(-1),{mode:'connected',state:'speaking',mouthLevel:0});input.write('{"v":1,"kind":"state","state":"working","private":"hidden"}\n');assert.deepEqual(events.at(-1),{mode:'connected',state:'working',mouthLevel:0});input.write('{"kind":"command","state":"speaking"}\n');assert.equal(events.at(-1).state,'working');input.write('{"v":1,"kind":"state","state":"speaking","mouthLevel":0.7}\n');assert.equal(events.at(-1).mouthLevel,.7);input.write('{"v":1,"kind":"state","state":"idle","mouthLevel":1}\n');assert.equal(events.at(-1).mouthLevel,0);input.write('{"v":1,"kind":"state","state":"speaking","mouthLevel":9}\n');assert.equal(events.at(-1).mouthLevel,1);input.write(JSON.stringify({v:1,kind:'state',state:'speaking',speech:{id:'r1',text:'Gerçek konuşma'}})+'\n');assert.deepEqual(events.at(-1).speech,{id:'r1',text:'Gerçek konuşma'});input.write(JSON.stringify({v:1,kind:'state',state:'idle',speech:{id:'r1',text:'Gizli'}})+'\n');assert.equal(events.at(-1).speech,undefined);input.write(JSON.stringify({v:1,kind:'state',state:'speaking',speech:{id:'r2',text:'a'.repeat(1000)}})+'\n');assert.equal(events.at(-1).speech.text.length,361);input.write(JSON.stringify({v:1,kind:'state',state:'idle',reply:{id:'reply-1',text:'Sessiz yanıt'}})+'\n');assert.deepEqual(events.at(-1).reply,{id:'reply-1',text:'Sessiz yanıt'});assert.equal(events.at(-1).mouthLevel,0);input.write(JSON.stringify({v:1,kind:'state',state:'idle',reply:{id:'x',text:'a'.repeat(600)}})+'\n');assert.equal(events.at(-1).reply.text.length,361);input.write(JSON.stringify({v:1,kind:'state',state:'idle'})+'\n');assert.equal(events.at(-1).reply,undefined);input.write(JSON.stringify({v:1,kind:'state',state:'idle',micEnabled:false,soundEnabled:true})+'\n');assert.equal(events.at(-1).micEnabled,false);assert.equal(events.at(-1).soundEnabled,true);input.write(JSON.stringify({v:1,kind:'state',state:'idle',micEnabled:'yes',soundEnabled:1})+'\n');assert.equal(events.at(-1).micEnabled,undefined);assert.equal(events.at(-1).soundEnabled,undefined);input.write(JSON.stringify({v:1,kind:'state',state:'idle',owner:'bob'})+'\n');assert.equal(events.at(-1).owner,'bob');input.end();input.on('end',()=>{assert.equal(ends,1);assert.equal(events.at(-1).mode,'offline');console.log('PASS: partial parent frames, state, invalid event, EOF');});

const net=require('node:net'),{connectParent}=require('./parent-state.cjs');
(async()=>{
 const token='a'.repeat(64),server=net.createServer();
 await new Promise((resolve,reject)=>{server.once('error',reject);server.listen(0,'127.0.0.1',resolve);});
 const accepted=new Promise(resolve=>server.once('connection',resolve));
 const env={JARVIS_MASCOT_PORT:String(server.address().port),JARVIS_MASCOT_TOKEN:token};
 const wire=await connectParent(env),peer=await accepted;
 try{
  assert.equal(env.JARVIS_MASCOT_TOKEN,undefined);
  let data='';
  for await(const chunk of peer){data+=chunk.toString();if(data.includes('\n'))break;}
  assert.equal(data,token+'\n');
 }finally{wire.destroy();peer.destroy();await new Promise(resolve=>server.close(resolve));}
 await assert.rejects(connectParent({}),/IPC/);
 console.log('PASS: real authenticated loopback transport');
})().catch(e=>{console.error(e);process.exitCode=1;});
