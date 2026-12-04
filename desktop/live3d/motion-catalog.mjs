export const groups = [
  {
    "label": "Bekleme ve duruş",
    "motions": [
      {
        "id": "idle",
        "label": "Nefes Alarak Bekleme",
        "once": false,
        "file": "idle.fbx"
      },
      {
        "id": "rest",
        "label": "Sabit duruş",
        "once": false,
        "file": null
      },
      {
        "id": "standing",
        "label": "Rahat Duruş",
        "once": false,
        "file": "standing.fbx"
      },
      {
        "id": "briefcase",
        "label": "Çantalı duruş",
        "once": false,
        "file": "briefcase.fbx"
      },
      {
        "id": "offensive",
        "label": "Sert duruş",
        "once": false,
        "file": "offensive.fbx"
      },
      {
        "id": "look_around",
        "label": "Etrafına Bakınma",
        "once": false,
        "file": "look_around.fbx"
      },
      {
        "id": "holding",
        "label": "Dikkatli Bekleyiş",
        "once": false,
        "file": "holding.fbx"
      },
      {
        "id": "walk",
        "label": "Yürüme",
        "once": true,
        "repetitions": 3,
        "file": "walk.fbx"
      },
      {
        "id": "drunk",
        "label": "Abartılı Sallanma",
        "once": false,
        "file": "drunk.fbx"
      }
    ]
  },
  {
    "label": "Selamlama",
    "motions": [
      {
        "id": "wave",
        "label": "Kısa Selamlama",
        "once": true,
        "repetitions": 3,
        "file": "wave.fbx"
      },
      {
        "id": "wave_alt",
        "label": "El Sallama",
        "once": true,
        "file": "wave_alt.fbx"
      }
    ]
  },
  {
    "label": "Konuşma ve çalışma",
    "motions": [
      {
        "id": "talk",
        "label": "Konuşma",
        "once": false,
        "file": "talk.fbx"
      },
      {
        "id": "talk2",
        "label": "Konuşma 2",
        "once": false,
        "file": "talk2.fbx"
      },
      {
        "id": "work",
        "label": "Dosya arama / çalışma",
        "once": false,
        "file": "work.fbx"
      },
      {
        "id": "texting",
        "label": "Telefonda yazma",
        "once": false,
        "file": "texting.fbx"
      },
      {
        "id": "fax",
        "label": "Belgeyle Çalışma",
        "once": false,
        "file": "fax.fbx"
      },
      {
        "id": "code",
        "label": "İşleme Odaklanma",
        "once": false,
        "file": "code.fbx"
      }
    ]
  },
  {
    "label": "Tepkiler ve jestler",
    "motions": [
      {
        "id": "happy",
        "label": "Mutlu",
        "once": false,
        "file": "happy.fbx"
      },
      {
        "id": "sad",
        "label": "Üzgün",
        "once": false,
        "file": "sad.fbx"
      },
      {
        "id": "agree",
        "label": "Onaylama",
        "once": true,
        "file": "agree.fbx"
      },
      {
        "id": "gesture",
        "label": "Alanı Göster",
        "once": true,
        "file": "gesture.fbx"
      },
      {
        "id": "bashful",
        "label": "Utangaç",
        "once": true,
        "file": "bashful.fbx"
      },
      {
        "id": "shrug",
        "label": "Omuz silkme",
        "once": true,
        "file": "shrug.fbx"
      },
      {
        "id": "surprised",
        "label": "Şaşırma",
        "once": true,
        "file": "surprised.fbx"
      },
      {
        "id": "yell",
        "label": "Bağırma",
        "once": true,
        "file": "yell.fbx"
      },
      {
        "id": "raise_hand",
        "label": "El Kaldırma",
        "once": true,
        "file": "raise_hand.fbx"
      },
      {
        "id": "point",
        "label": "İşaret Etme",
        "once": true,
        "file": "point.fbx"
      },
      {
        "id": "point_sweep",
        "label": "Yön Gösterme",
        "once": true,
        "file": "point_sweep.fbx"
      },
      {
        "id": "shift",
        "label": "El Ve Duruş Jesti",
        "once": true,
        "file": "shift.fbx"
      },
      {
        "id": "pockets",
        "label": "Ceplerini Yoklama",
        "once": true,
        "file": "pockets.fbx"
      },
      {
        "id": "victory",
        "label": "Başarı Tepkisi",
        "once": true,
        "file": "victory.fbx"
      },
      {
        "id": "whatever",
        "label": "Küçük Tepki",
        "once": true,
        "file": "whatever.fbx"
      },
      {
        "id": "excited",
        "label": "Heyecan",
        "once": true,
        "file": "excited.fbx"
      }
    ]
  },
  {
    "label": "Dans ve müzik",
    "motions": [
      {
        "id": "hiphop",
        "label": "Hip Hop Dansı",
        "once": true,
        "file": "hiphop.fbx"
      },
      {
        "id": "breakdance_uprock",
        "label": "Breakdance Uprock",
        "once": true,
        "file": "breakdance_uprock.fbx"
      },
      {
        "id": "breakdance_ending",
        "label": "Breakdance Bitişi",
        "once": true,
        "file": "breakdance_ending.fbx"
      },
      {
        "id": "music",
        "label": "Müzik dinleme 1",
        "once": false,
        "file": "music.fbx"
      },
      {
        "id": "music2",
        "label": "Müzik dinleme 2",
        "once": false,
        "file": "music2.fbx"
      },
      {
        "id": "hiphop_wave",
        "label": "Dalgalı Hip Hop",
        "once": true,
        "file": "hiphop_wave.fbx"
      }
    ]
  }
];
export const motions = groups.flatMap(group => group.motions);
export const names = Object.fromEntries(motions.map(m => [m.id,m.label]));
export const oneShot = new Set(motions.filter(m=>m.once).map(m=>m.id));
export const repetitions = Object.fromEntries(motions.map(m=>[m.id,m.repetitions||1]));

// Motion selection is presentation only. Engine state always takes precedence.
export const stateFace = state => ({listening:'listening',thinking:'thinking',working:'working',speaking:'speaking'}[state] || 'idle');
export const pageHoldSeconds = 1.1; // Open-palm presentation frame in the supplied 3.4-second Arm Gesture clip.
export const pageMotion = 'gesture'; // Supplied Arm Gesture.fbx, open hand toward the left pane.
export const danceMotions = new Set(['hiphop','hiphop_wave','breakdance_uprock','breakdance_ending']);
const pools = {
 idle:['idle','standing','look_around','holding','pockets','walk'],
 ambient:['look_around','pockets','walk'],
 listening:['idle','standing','holding'],
 thinking:['standing','holding','pockets'],
 working:['work','code','fax'],
 speaking:['talk','talk2','gesture','point'],
 greeting:['wave','wave_alt'],
 dance:[...danceMotions]
};

export class LiveMotion {
 constructor(random=Math.random){
  this.random=random;this.mode='demo';this.state=null;this.motion=null;
  this.elapsed=0;this.clock=0;this.limit=0;this.nextDance=this.range(90,150);
  this.recent=[];this.bags=new Map();this.lastPicks=new Map();this.disabled=new Set();
  this.pageOpen=false;this.pagePending=false;this.pageShowing=false;this.idleFollowup=false;this.previousState=null;
 }
 range(min,max){return min+(max-min)*this.random();}
 pick(group,continuous=false){
  const candidates=pools[group].filter(id=>!this.disabled.has(id)&&(!continuous||!oneShot.has(id)));
  const key=group+(continuous?':continuous':'');
  let bag=this.bags.get(key)||[];
  bag=bag.filter(id=>candidates.includes(id)&&id!==this.motion&&id!==this.lastPicks.get(group));
  if(!bag.length){
   bag=candidates.filter(id=>id!==this.motion&&id!==this.lastPicks.get(group));
   for(let i=bag.length-1;i>0;i--){const j=Math.floor(this.random()*(i+1));[bag[i],bag[j]]=[bag[j],bag[i]];}
  }
  const fresh=bag.findIndex(id=>!this.recent.includes(id));
  const next=bag.splice(fresh>=0?fresh:0,1)[0]||null;
  this.bags.set(key,bag);if(next)this.lastPicks.set(group,next);return next;
 }
 choose(id){
  if(!id||id===this.motion)return null;
  this.motion=id;this.elapsed=0;this.recent.push(id);this.recent=this.recent.slice(-3);
  const quiet=['idle','standing','holding'].includes(id);
  this.limit=this.state==='idle'?this.range(quiet?18:7,quiet?32:13):this.range(7,14);
  if(danceMotions.has(id))this.nextDance=this.clock+this.range(100,180);
  return id;
 }
 receive(mode,state){
  if(mode===this.mode&&state===this.state)return null;
  const before=this.state;this.mode=mode;this.previousState=before;this.state=state;this.pageShowing=false;this.idleFollowup=false;
  if(mode!=='connected'){this.pagePending=false;return this.choose('idle');}
  if(state==='idle'&&this.pageOpen)return this.takePresentation();
  if(state==='idle'&&before==='working')return this.choose('victory');
  if(state==='idle'&&this.pagePending)return this.takePresentation();
  return this.choose(this.pick(pools[state]?state:'idle'));
 }
 present(hold=false){this.pageOpen=hold;if(this.mode==='connected'&&!this.pageShowing)this.pagePending=true;}
 dismissPresentation(){const showing=this.pageShowing;this.pageOpen=false;this.pagePending=false;this.pageShowing=false;this.idleFollowup=false;return showing&&this.state==='idle'?this.choose('idle'):null;}
 takePresentation(){this.pagePending=false;this.pageShowing=true;this.idleFollowup=false;return this.choose(this.disabled.has(pageMotion)?'idle':pageMotion);}
 tick(dt){
  if(this.mode!=='connected')return null;
  const elapsed=Math.max(0,Math.min(.1,Number.isFinite(dt)?dt:0));
  this.elapsed+=elapsed;this.clock+=elapsed;
  if(this.state==='idle'&&(this.pagePending||this.pageOpen&&!this.pageShowing))return this.takePresentation();
  if(oneShot.has(this.motion))return null;
  if(this.state==='idle'&&this.elapsed>=this.limit){
   if(this.idleFollowup){this.idleFollowup=false;return this.choose(this.pick('ambient')||this.pick('idle'));}
   if(this.clock>=this.nextDance)return this.choose(this.pick('dance'));
   return this.choose(this.pick('idle'));
  }
  return null;
 }
 loop(id){
  if(this.mode!=='connected'||id!==this.motion||this.elapsed<Math.min(this.limit,this.state==='speaking'?2:6))return null;
  if(['speaking','listening','thinking','working'].includes(this.state))return this.choose(this.pick(this.state));
  return null;
 }
 finished(id){
  if(this.mode!=='connected'||id!==this.motion||!oneShot.has(id))return null;
  if(this.state==='greeting')return this.choose('idle');
  if(this.state==='idle'&&id===pageMotion&&this.pageShowing&&this.pageOpen)return null;
  if(this.state==='idle'&&id===pageMotion&&this.pageShowing){this.pageShowing=false;this.idleFollowup=true;const next=this.choose('idle');this.limit=this.range(3,5);return next;}
  if(this.state==='idle')return this.choose(danceMotions.has(id)?'standing':'idle');
  // Finish a gesture into sustained motion before choosing another gesture.
  return this.choose(this.pick(pools[this.state]?this.state:'idle',true));
 }
 failed(id,playing){
  this.disabled.add(id);this.motion=playing;this.elapsed=0;this.limit=2;this.pageShowing=this.pageOpen&&id===pageMotion;this.idleFollowup=false;
 }
}
