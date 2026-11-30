import assert from 'node:assert/strict';
import {EyeMotion,eyeTransform,EYES,eyeBasis,EXPRESSIONS,expressionForMotion,MOUTHS,mouthPose} from './face-motion.mjs';
const m=new EyeMotion(()=>.5);m.nextBlink=Infinity;
const sample=n=>Array.from({length:n},()=>m.step(1/30));
const closed=(p,i)=>p.eyes[i][0]<.08;
assert.deepEqual(m.step(0),{eyes:[[1,1,0,0],[1,1,0,0]],mouth:MOUTHS.idle,x:0,y:0});
m.blink();let p=sample(12);assert(p.filter(x=>closed(x,0)&&closed(x,1)).length>=2);assert.equal(p.at(-1).eyes[0][0],1);
m.doubleBlink();p=sample(25);let pulses=0,was=false;for(const x of p){if(closed(x,0)&&!was){pulses++;was=true;}if(x.eyes[0][0]>.9)was=false;}assert.equal(pulses,2);
for(const [side,i] of [['left',0],['right',1]]){m.wink(side);p=sample(12);assert(p.some(x=>closed(x,i)));assert(p.every(x=>x.eyes[1-i][0]===1));}
for(const mode of ['happy','sad','surprised','thinking','sleepy','shy','speaking']){m.show(mode);p=sample(12);assert.deepEqual(p.at(-1).eyes,EXPRESSIONS[mode]);p=sample(95);assert.deepEqual(p.at(-1).eyes,EXPRESSIONS.idle);}
m.setMode('happy');assert.deepEqual(sample(12).at(-1).eyes,EXPRESSIONS.happy);m.setMode('idle');assert.deepEqual(sample(12).at(-1).eyes,EXPRESSIONS.idle);
m.demo();p=sample(430);for(const mode of ['happy','sad','surprised','thinking','sleepy','shy','speaking'])assert(p.some(x=>JSON.stringify(x.eyes)===JSON.stringify(EXPRESSIONS[mode])),mode);assert(p.every(x=>x.x===0&&x.y===0));
m.setEnabled(false);assert.deepEqual(m.step(.1).eyes,EXPRESSIONS.idle);m.setEnabled(true);m.setMode('speaking');assert(sample(1800).every(x=>x.x===0&&x.y===0));assert(m.blinks.length<=2);
for(const [a,w,r] of [[1,1,0],[.03,1,0],[.65,.98,.34]]){const t=eyeTransform(a,w,r);assert(Math.abs(t.a*t.d-t.b*t.c-a*w)<1e-9);assert.equal(t.dx,0);assert.equal(t.dy,0);}
assert.equal(expressionForMotion('happy'),'happy');assert.equal(expressionForMotion('sad'),'sad');assert.equal(expressionForMotion('idle'),'idle');
console.log('PASS: centered eyes, single/double blink, both winks, seven expressions, demo, auto mode, neutral reset, transform.');

for(const eye of EYES){const {h,v}=eyeBasis(eye);assert(Math.abs(h[0]*v[0]+h[1]*v[1])<1e-10);for(const [open,width,tilt] of [[1,1,0],[.03,1,0],[.64,.98,.34]]){const t=eyeTransform(open,width,tilt,eye);assert(Math.abs(t.a*t.d-t.b*t.c-open*width*eye.widthScale)<1e-9);assert.equal(t.dx,0);assert.equal(t.dy,0);}}
assert(Math.abs(.06877*EYES[0].widthScale-.06681*EYES[1].widthScale)<.0001);
console.log('PASS: per-eye axes, equalized rest-mesh widths and fixed centers.');

const face=new EyeMotion(()=>.5);face.nextBlink=Infinity;
for(const mode of ['happy','sad','surprised','thinking','sleepy','shy']){face.show(mode);for(let i=0;i<12;i++)face.step(1/30);assert.deepEqual(face.mouth(),MOUTHS[mode]);for(let i=0;i<100;i++)face.step(1/30);assert.deepEqual(face.mouth(),MOUTHS.idle);}
face.setMode('speaking');for(let i=0;i<12;i++)face.step(1/30);assert.equal(face.mouth()[2],0);
for(let i=0;i<12;i++){face.audio(.8);face.step(1/30);}assert(face.mouth()[2]>14&&face.mouth()[2]<15);
face.audio(0);assert.equal(face.step(1/30).mouth[2],0);
for(let i=0;i<12;i++){face.audio(1);face.step(1/30);}assert(face.mouth()[2]>17);
for(let i=0;i<9;i++)face.step(1/30);assert.equal(face.mouth()[2],0);
face.setMode('idle');for(let i=0;i<12;i++)face.step(1/30);assert.deepEqual(face.mouth(),MOUTHS.idle);
face.setEnabled(false);assert.deepEqual(face.step(.1).mouth,MOUTHS.idle);assert(mouthPose('sad',0)[1]<0&&mouthPose('happy',0)[1]>0);
console.log('PASS: real envelope opening, silence, stale timeout, neutral reset and fixed mode.');

const distinct=new EyeMotion(()=>.5);distinct.nextBlink=Infinity;
for(const mode of ['listening','thinking','working']){distinct.setMode(mode);for(let i=0;i<12;i++)distinct.step(1/30);assert.deepEqual(distinct.shape(),EXPRESSIONS[mode]);assert.deepEqual(distinct.mouth(),MOUTHS[mode]);assert.equal(distinct.step(0).x,0);assert.equal(distinct.step(0).y,0);}
assert.notDeepEqual(EXPRESSIONS.listening,EXPRESSIONS.thinking);assert.notDeepEqual(EXPRESSIONS.working,EXPRESSIONS.thinking);
console.log('PASS: distinct centered listening/thinking/working expressions.');
