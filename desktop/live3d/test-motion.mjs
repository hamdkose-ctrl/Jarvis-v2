import assert from 'node:assert/strict';
import {LiveMotion,stateFace,names} from './motion-catalog.mjs';
const m=new LiveMotion(()=>0);
const step=(n)=>{let changed=[];for(let i=0;i<n;i++){let next=m.tick(.05);if(next)changed.push(next);}return changed;};
assert.equal(m.receive('connecting','idle'),'idle');assert.equal(m.receive('connecting','idle'),null);
assert.equal(m.receive('connected','idle'),'idle');
assert.deepEqual(step(601),['standing']);
assert.equal(m.receive('connected','listening'),'standing');assert.equal(stateFace('listening'),'listening');assert.equal(stateFace('thinking'),'thinking');assert.equal(stateFace('working'),'working');
assert.deepEqual(step(2000),[]);
assert.equal(m.receive('connected','thinking'),'standing');assert.equal(m.receive('connected','working'),'work');assert.deepEqual(step(2000),[]);
assert.equal(m.receive('connected','speaking'),'talk');
for(let i=0;i<300;i++){assert.equal(m.receive('connected','speaking'),null);m.tick(.05);}
assert.equal(m.loop('talk'),'talk2');assert.equal(m.loop('talk'),null);assert.equal(m.loop('talk2'),null);
assert.equal(m.receive('connected','listening'),'standing');assert.equal(m.loop('talk2'),null);
assert.equal(m.receive('connected','speaking'),'talk');assert.equal(m.receive('offline','idle'),'idle');assert.deepEqual(step(2000),[]);assert.equal(m.receive('offline','idle'),null);
assert.equal(m.receive('connected','greeting'),'wave');assert.equal(m.finished('wave'),'idle');assert.equal(m.receive('connected','greeting'),null);assert.equal(m.finished('wave'),null);
assert.equal(m.receive('connected','idle'),'idle');assert.deepEqual(step(601),['standing']);assert.deepEqual(step(81),['idle']);
assert.equal(m.receive('connected','working'),'work');assert.equal(m.finished('wave'),null);assert.equal(m.receive('demo','idle'),'idle');assert.deepEqual(step(2000),[]);
for(const state of ['idle','listening','thinking','working','speaking','greeting']){m.receive('offline','idle');assert(Object.hasOwn(names,m.receive('connected',state)));}
console.log('PASS: state priority, idle variation, stable PCM frames, talk alternation, greeting, disconnect, demo isolation');
