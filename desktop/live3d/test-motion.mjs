import assert from 'node:assert/strict';
import {LiveMotion,stateFace,names,oneShot,danceMotions} from './motion-catalog.mjs';
let seed=9203;
const random=()=>{seed=(1664525*seed+1013904223)>>>0;return seed/4294967296;};
const m=new LiveMotion(random);
const transitions=[];
function record(id){if(id){assert(Object.hasOwn(names,id),id);assert.notEqual(id,transitions.at(-1),'Immediate repeat');transitions.push(id);}}
record(m.receive('connected','idle'));
const dances=[];
for(let i=0;i<12000;i++){
 const previous=m.motion;record(m.tick(.1));
 if(danceMotions.has(m.motion)&&previous!==m.motion)dances.push({id:m.motion,at:m.clock});
 // Simulate clip completion or a loop boundary, not a timer cutting a pose.
 if(m.elapsed>=6&&oneShot.has(m.motion))record(m.finished(m.motion));
 else if(m.elapsed>=14)record(m.loop(m.motion));
}
assert(transitions.length>40);assert(new Set(transitions).size>=10);
assert(dances.length>=4&&dances.length<=12,JSON.stringify(dances));
for(let i=1;i<dances.length;i++){assert(dances[i].at-dances[i-1].at>=99);assert.notEqual(dances[i].id,dances[i-1].id);}
assert(new Set(dances.map(x=>x.id)).size>=3);
console.log('PASS: twenty-minute idle simulation varies gestures, avoids immediate repeats, spaces and shuffles dances.');
for(const state of ['speaking','listening','thinking','working']){
 record(m.receive('connected',state));const visited=new Set([m.motion]);
 for(let i=0;i<2000;i++){
  assert.equal(m.receive('connected',state),null,'Repeated motor/audio frame restarted a clip');
  record(m.tick(.1));
  if(m.elapsed>=6&&oneShot.has(m.motion))record(m.finished(m.motion));else if(m.elapsed>=14)record(m.loop(m.motion));
  assert(!danceMotions.has(m.motion),state);visited.add(m.motion);
 }
 assert(visited.size>=3,state+' lacks variation');
 assert.equal(stateFace(state),state);
}
console.log('PASS: active states have distinct variation, preserve stable audio frames and preempt dances.');
const cue=new LiveMotion(()=>.4);cue.receive('connected','speaking');cue.present();for(let i=0;i<20;i++)assert.equal(cue.tick(.1),null);assert.notEqual(cue.motion,'raise_hand');
assert.equal(cue.receive('connected','idle'),'raise_hand');assert.equal(cue.receive('connected','idle'),null);assert.equal(cue.tick(.1),null);assert(cue.finished('raise_hand'));
cue.present();assert.equal(cue.tick(.1),'raise_hand');assert(cue.receive('connected','listening'));assert.notEqual(cue.motion,'raise_hand');assert.equal(cue.finished('raise_hand'),null);
cue.receive('offline','idle');cue.present();for(let i=0;i<200;i++)assert.equal(cue.tick(.1),null);
console.log('PASS: page cue waits for speaking to finish, plays once, yields to listening and clears offline.');
const recover=new LiveMotion(()=>.4);const failed=recover.receive('connected','speaking');recover.failed(failed,'idle');for(let i=0;i<20;i++)recover.tick(.1);assert.notEqual(recover.loop('idle'),failed);assert(recover.disabled.has(failed));
const done=new LiveMotion(()=>.4);done.receive('connected','working');assert.equal(done.receive('connected','idle'),'victory');assert(done.finished('victory'));
const greet=new LiveMotion(()=>.2);const hello=greet.receive('connected','greeting');assert(['wave','wave_alt'].includes(hello));assert.equal(greet.finished(hello),'idle');assert.equal(greet.receive('connected','greeting'),null);
console.log('PASS: failed clips are excluded, completion reaction and single greeting return to rest.');
