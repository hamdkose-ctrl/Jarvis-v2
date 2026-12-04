import assert from 'node:assert/strict';
import {LiveMotion,stateFace,names,oneShot,danceMotions,pageMotion} from './motion-catalog.mjs';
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
const cue=new LiveMotion(()=>.4);cue.receive('connected','speaking');cue.choose('talk');cue.present();for(let i=0;i<20;i++)assert.equal(cue.tick(.1),null);assert.notEqual(cue.motion,pageMotion);
assert.equal(cue.receive('connected','idle'),pageMotion);assert.equal(cue.receive('connected','idle'),null);assert.equal(cue.tick(.1),null);assert(cue.finished(pageMotion));
cue.present();assert.equal(cue.tick(.1),pageMotion);assert(cue.receive('connected','listening'));assert.notEqual(cue.motion,pageMotion);assert.equal(cue.finished(pageMotion),null);
cue.receive('offline','idle');cue.present();for(let i=0;i<200;i++)assert.equal(cue.tick(.1),null);
console.log('PASS: page cue waits for speaking to finish, plays once, yields to listening and clears offline.');
const recover=new LiveMotion(()=>.4);const failed=recover.receive('connected','speaking');recover.failed(failed,'idle');for(let i=0;i<20;i++)recover.tick(.1);assert.notEqual(recover.loop('idle'),failed);assert(recover.disabled.has(failed));
const done=new LiveMotion(()=>.4);done.receive('connected','working');assert.equal(done.receive('connected','idle'),'victory');assert(done.finished('victory'));
const greet=new LiveMotion(()=>.2);const hello=greet.receive('connected','greeting');assert(['wave','wave_alt'].includes(hello));assert.equal(greet.finished(hello),'idle');assert.equal(greet.receive('connected','greeting'),null);
console.log('PASS: failed clips are excluded, completion reaction and single greeting return to rest.');

// Supplied gestures must settle before another expressive action is selected.
for(const id of ['walk','pockets','gesture','wave','victory',...danceMotions]){
 const flow=new LiveMotion(()=>.4);flow.receive('connected','idle');flow.choose(id);
 const rest=flow.finished(id);assert(['idle','standing'].includes(rest),id+' did not return to rest');
 for(let i=0;i<170;i++)assert.equal(flow.tick(.1),null,'Quiet pause was skipped after '+id);
}
const speaker=new LiveMotion(()=>.4);speaker.receive('connected','speaking');speaker.choose('point');
assert(['talk','talk2'].includes(speaker.finished('point')),'Speaking gestures chained without a sustained speaking clip');
for(const state of ['listening','thinking','working']){
 const flow=new LiveMotion(random);flow.receive('connected',state);
 for(let i=0;i<600;i++){
  flow.tick(.1);
  if(oneShot.has(flow.motion)&&flow.elapsed>=6)flow.finished(flow.motion);
  else if(flow.elapsed>=14)flow.loop(flow.motion);
  assert(!['raise_hand','shift','point_sweep','gesture','texting'].includes(flow.motion),state+' selected an unrelated gesture');
  if(state!=='thinking')assert.notEqual(flow.motion,'pockets');
  if(state!=='idle')assert.notEqual(flow.motion,'look_around');
 }
}
console.log('PASS: expressive clips settle into quiet/speaking motion; listening, thinking and work avoid unrelated gestures.');

// Presenting a page settles briefly, then resumes a supplied ambient clip.
const presenter=new LiveMotion(()=>.4);presenter.receive('connected','idle');presenter.present();
assert.equal(presenter.tick(.1),pageMotion);assert.equal(presenter.finished(pageMotion),'idle');
let resumed=null;for(let i=0;i<60;i++){const next=presenter.tick(.1);if(next){resumed=next;break;}}
assert(['look_around','pockets','walk'].includes(resumed),'Page cue settled into a prolonged still pose');
const interrupted=new LiveMotion(()=>.4);interrupted.receive('connected','idle');interrupted.present();interrupted.tick(.1);interrupted.finished(pageMotion);interrupted.receive('connected','listening');
for(let i=0;i<100;i++)assert.equal(interrupted.tick(.1),null,'Page follow-up interrupted listening');
console.log('PASS: page presentation returns to natural source motion and yields to active listening');

// An open tool holds one authored presentation, then yields to actual engine activity.
const docked=new LiveMotion(()=>.4);docked.receive('connected','idle');docked.present(true);
assert.equal(docked.tick(.1),pageMotion);assert.equal(docked.finished(pageMotion),null);
for(let i=0;i<12000;i++)assert.equal(docked.tick(.1),null,'Docked cue repeated or danced');
assert(docked.receive('connected','listening'));assert.notEqual(docked.motion,pageMotion);
assert.equal(docked.receive('connected','idle'),pageMotion);
assert.equal(docked.dismissPresentation(),'idle');assert.equal(docked.pageOpen,false);
assert.equal(docked.finished(pageMotion),null);
console.log('PASS: docked source gesture holds without repeats, yields to listening and clears on close');
