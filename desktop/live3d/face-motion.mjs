// Centered facial expression controller. No gaze offsets, no body decisions.
const smooth=t=>{t=Math.max(0,Math.min(1,t));return t*t*(3-2*t);};
const neutral=[1,1,0,0]; // opening, width, tilt (local radians), arch (expression units)
export const EXPRESSIONS={
 idle:[neutral,neutral], speaking:[[.92,1,0,0],[.92,1,0,0]],
 listening:[[1,1.04,0,0],[1,1.04,0,0]],
 thinking:[[.53,1,-.10,0],[.53,1,.10,0]],
 working:[[.78,1,-.05,0],[.78,1,.05,0]],
 happy:[[.25,1.10,0,-11],[.25,1.10,0,-11]],
 sad:[[.64,.98,-.34,0],[.64,.98,.34,0]],
 surprised:[[1,.70,0,0],[1,.70,0,0]],
 sleepy:[[.30,1,0,0],[.30,1,0,0]],
 shy:[[.70,.98,.12,0],[.70,.98,-.12,0]],
};
// Shape controls independent of the model atlas; the renderer maps them to model space.
export const MOUTHS={idle:[55,7,0],speaking:[55,0,0],listening:[52,0,0],thinking:[44,-1,0],working:[48,0,0],happy:[65,14,3],sad:[51,-13,0],surprised:[28,0,31],sleepy:[39,0,0],shy:[42,7,0]};
export function mouthPose(mode,time,level=0){
 const p=[...(MOUTHS[mode]||MOUTHS.idle)];
 if(mode==='speaking'){
  const v=Number.isFinite(level)?Math.max(0,Math.min(1,level)):0;
  p[0]=55-9*v;p[2]=18*v;
 }
 return p;
}
const copy=p=>p.map(e=>[...e]);
const pulse=t=>t<0?1:t<.065?1-.97*smooth(t/.065):t<.13?.03:t<.24?.03+.97*smooth((t-.13)/.11):1;
export class EyeMotion{
 constructor(random=Math.random){this.random=random;this.mode='idle';this.enabled=true;this.time=0;this.blinks=[];this.demoQueue=[];this.override=null;this.from=copy(EXPRESSIONS.idle);this.to=copy(EXPRESSIONS.idle);this.changedAt=-1;this.mouthFrom=[...MOUTHS.idle];this.mouthMode='idle';this.audioTarget=0;this.audioLevel=0;this.audioAt=-Infinity;this.schedule();}
 schedule(){this.nextBlink=this.time+ (this.mode==='speaking'?2.4:3.1)+this.random()*2.6;}
 audio(level){this.audioTarget=Number.isFinite(level)?Math.max(0,Math.min(1,level)):0;this.audioAt=this.time;if(!this.audioTarget)this.audioLevel=0;}
 setEnabled(on){this.enabled=!!on;this.blinks=[];this.demoQueue=[];this.override=null;this.from=copy(EXPRESSIONS.idle);this.to=copy(EXPRESSIONS.idle);this.changedAt=-1;this.mouthFrom=[...MOUTHS.idle];this.mouthMode='idle';this.audio(0);this.schedule();if(on)this.transition(this.mode);}
 shape(){const f=smooth((this.time-this.changedAt)/.24);if(f===1)return copy(this.to);return this.to.map((eye,i)=>eye.map((v,j)=>this.from[i][j]+(v-this.from[i][j])*f));}
 mouth(){const f=smooth((this.time-this.changedAt)/.24);return mouthPose(this.mouthMode,this.time,this.audioLevel).map((v,i)=>this.mouthFrom[i]+(v-this.mouthFrom[i])*f);}
 transition(mode){this.mouthFrom=this.mouth();this.mouthMode=mode;this.from=this.shape();this.to=copy(EXPRESSIONS[mode]||EXPRESSIONS.idle);this.changedAt=this.time;}
 setMode(mode='idle'){const next=Object.hasOwn(EXPRESSIONS,mode)?mode:'idle';if(next===this.mode)return;this.mode=next;this.override=null;this.demoQueue=[];if(next!=='speaking')this.audio(0);if(this.enabled)this.transition(next);}
 blink(side='both'){this.blinks=[{at:this.time,side}];this.schedule();}
 doubleBlink(){this.blinks=[{at:this.time,side:'both'},{at:this.time+.34,side:'both'}];this.schedule();}
 wink(side='left'){this.blink(side==='right'?'right':'left');}
 show(mode,seconds=2.8){if(!Object.hasOwn(EXPRESSIONS,mode))return;this.demoQueue=[];this.override={mode,until:this.time+seconds};this.transition(mode);this.nextBlink=this.time+seconds+.4;}
 demo(){this.doubleBlink();this.blinks.push({at:this.time+.75,side:'left'},{at:this.time+1.15,side:'right'});this.override={mode:'idle',until:this.time+1.6};this.transition('idle');this.demoQueue=['happy','sad','surprised','thinking','sleepy','shy','speaking'];this.nextBlink=this.time+15;}
 step(dt){
  if(!this.enabled)return {eyes:copy(EXPRESSIONS.idle),mouth:[...MOUTHS.idle],x:0,y:0};
  const elapsed=Math.max(0,Math.min(.1,Number.isFinite(dt)?dt:0));this.time+=elapsed;
  if(this.time-this.audioAt>.20){this.audioTarget=0;this.audioLevel=0;}
  this.audioLevel+=(this.audioTarget-this.audioLevel)*(1-Math.exp(-elapsed/.025));
  if(this.override&&this.time>=this.override.until){
   const next=this.demoQueue.shift();if(next){this.override={mode:next,until:this.time+1.6};this.transition(next);}
   else{this.override=null;this.transition(this.mode);this.schedule();}
  }
  if(!this.override&&this.time>=this.nextBlink){if(this.random()<.12)this.doubleBlink();else this.blink();}
  this.blinks=this.blinks.filter(b=>this.time-b.at<=.24);
  const eyes=this.shape().map((e,i)=>{let b=1;for(const p of this.blinks){if(p.side==='both'||p.side===(i===0?'left':'right'))b=Math.min(b,pulse(this.time-p.at));}return [Math.max(.03,e[0]*b),e[1],e[2],e[3]*b];});
  return {eyes,mouth:this.mouth(),x:0,y:0};
 }
}
// Only a presentation mapping from already selected body motions.
export function expressionForMotion(id){return ({talk:'speaking',talk2:'speaking',standing:'thinking',work:'thinking',texting:'thinking',happy:'happy',agree:'happy',sad:'sad',bashful:'shy',surprised:'surprised',yell:'surprised',offensive:'thinking'})[id]||'idle';}
