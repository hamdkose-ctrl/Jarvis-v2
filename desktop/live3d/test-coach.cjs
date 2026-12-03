'use strict';
const assert=require('node:assert/strict'),{createMascotCoach,TIPS}=require('./mascot-coach.cjs');
const MIN=60000;
for(const fraction of [0,.5,1]){
 let time=0;const coach=createMascotCoach({now:()=>time,random:()=>fraction});
 const due=(30+30*fraction)*MIN;time=due-1;assert.equal(coach.tick(true),null);time=due;assert(coach.tick(true));
 time+=17999;assert(coach.tick(true),'Tip vanished before 18 seconds');time++;assert.equal(coach.tick(true),null);
 time+=30*MIN-1;assert.equal(coach.tick(true),null,'Dismissal replayed a queued tip');
}
let time=0,saved;const coach=createMascotCoach({now:()=>time,random:()=>0,onChange:p=>saved=p});
time=30*MIN;const first=coach.tick(true);assert(first);coach.hold(true);time+=120000;assert.equal(coach.tick(true),first,'Hover did not hold the tip');coach.hold(false);time+=5999;assert.equal(coach.tick(true),first);time++;assert.equal(coach.tick(true),null);
const shown=new Set([first]);for(let i=1;i<TIPS.length;i++){time+=30*MIN;const text=coach.tick(true);assert(text&&!shown.has(text),'Tip repeated before the full set');shown.add(text);coach.dismiss();}
assert.equal(saved.seen.length,TIPS.length);const last=[...shown].at(-1);time+=30*MIN;assert.notEqual(coach.tick(true),last,'Last tip immediately repeated across cycles');
coach.setEnabled(false);time+=24*60*MIN;assert.equal(coach.tick(true),null);assert.equal(saved.enabled,false);const restored=createMascotCoach({now:()=>time,preferences:saved});time+=24*60*MIN;assert.equal(restored.tick(true),null,'Disabled setting lost across restart');
coach.setEnabled(true);time+=30*MIN;assert(coach.tick(true));assert.equal(coach.tick(false),null,'Activity did not interrupt tip');time+=30*MIN;assert.equal(coach.tick(false),null);time+=19999;assert.equal(coach.tick(true),null,'No quiet period after activity');time++;assert(coach.tick(true));coach.dismiss();assert.equal(coach.tick(true),null);
const seen=['files','study'];const resumed=createMascotCoach({now:()=>time,random:()=>0,preferences:{seen}});time+=30*MIN;assert(![TIPS[0].text,TIPS[1].text].includes(resumed.tick(true)),'Read tips repeated on restart');
console.log('PASS: 30–60 minute spacing, 18-second reading time, hover hold, quiet period, no burst/repeats, persisted opt-out and progress');
const fs=require('node:fs'),vm=require('node:vm');
const main=fs.readFileSync(require.resolve('./main.cjs'),'utf8'),start=main.indexOf("  ipcMain.on('demo:coach',"),end=main.indexOf('  if(managed)parentWire=',start);let handler,updates=0,controls=[];
const wc={mainFrame:{}},context={ipcMain:{on:(name,fn)=>handler=fn},speechBubble:{isDestroyed:()=>false,isVisible:()=>true,webContents:wc},lastBubbleText:'Bir ipucu',lastBubbleKind:'tip',coach:{dismiss:()=>controls.push('dismiss'),setEnabled:v=>controls.push(v),hold:v=>controls.push(['hold',v])},updateSpeechBubble:()=>updates++};vm.createContext(context);vm.runInContext(main.slice(start,end),context);
const event={sender:wc,senderFrame:wc.mainFrame};handler({sender:{},senderFrame:{}},'disable');handler({sender:wc,senderFrame:{}},'disable');assert.equal(updates,0);handler(event,'hold','true');assert.equal(updates,0);handler(event,'hold',true);assert.deepEqual(controls.at(-1),['hold',true]);handler(event,'dismiss');handler(event,'disable');assert.deepEqual(controls.slice(-2),['dismiss',false]);context.lastBubbleKind='speech';handler(event,'disable');assert.equal(updates,3);
console.log('PASS: actual caption IPC requires the caption main frame and a visible tip; real speech cannot invoke tip controls');
(async()=>{
 const dir=fs.mkdtempSync(require('node:path').join(require('node:os').tmpdir(),'jarvis-coach-'));
 try{
  const coachFile=require('node:path').join(dir,'mascot-coach.json'),store=vm.createContext({fs:fs.promises,coachFile,coachSave:Promise.resolve(),console});
  vm.runInContext(main.slice(main.indexOf('function saveCoach('),main.indexOf('let stopParent=')),store);
  store.saveCoach({enabled:true,seen:['files']});store.saveCoach({enabled:false,seen:['files','study']});await store.coachSave;
  const preferences=JSON.parse(fs.readFileSync(coachFile,'utf8'));assert.equal(preferences.enabled,false);assert.deepEqual(preferences.seen,['files','study']);assert(!fs.existsSync(coachFile+'.tmp'));
  const reloaded=createMascotCoach({preferences});assert.equal(reloaded.preferences().enabled,false);
  console.log('PASS: actual preference writer serializes updates and atomically restores disabled tips from disk');
 }finally{fs.rmSync(dir,{recursive:true,force:true});}
})().catch(e=>{console.error(e);process.exitCode=1});

let loadTime=0;const loading=createMascotCoach({now:()=>loadTime,random:()=>0});loadTime=30*MIN;assert(loading.tick(true));loadTime+=10000;loading.presented();loadTime+=17999;assert(loading.tick(true),'Window load consumed reading time');loading.presented();loadTime++;assert.equal(loading.tick(true),null,'Timer was restarted every frame');
console.log('PASS: full reading time starts when the actual caption is shown, once per tip');
