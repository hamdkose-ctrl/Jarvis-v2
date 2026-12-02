export const groups = [
  {
    "label": "Bekleme ve duruş",
    "motions": [
      {
        "id": "idle",
        "label": "Nefes alarak bekleme",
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
        "label": "Ayakta duruş",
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
      }
    ]
  },
  {
    "label": "Selamlama",
    "motions": [
      {
        "id": "wave",
        "label": "Selamlama 1",
        "once": true,
        "file": "wave.fbx"
      },
      {
        "id": "wave_alt",
        "label": "Selamlama 2",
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
        "label": "Konuşma 1",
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
        "label": "Kol hareketi",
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
      }
    ]
  },
  {
    "label": "Dans ve müzik",
    "motions": [
      {
        "id": "hiphop",
        "label": "Hip hop dansı",
        "once": true,
        "file": "hiphop.fbx"
      },
      {
        "id": "breakdance_uprock",
        "label": "Breakdance – Uprock",
        "once": true,
        "file": "breakdance_uprock.fbx"
      },
      {
        "id": "breakdance_ending",
        "label": "Breakdance – Bitiş",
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
      }
    ]
  }
];
export const motions = groups.flatMap(group => group.motions);
export const names = Object.fromEntries(motions.map(m => [m.id,m.label]));
export const oneShot = new Set(motions.filter(m=>m.once).map(m=>m.id));

// Presentation-only selection from the engine's authoritative state. No goals,
// emotion inference, model calls or additional worker are owned here.
export const stateFace = state => ({listening:'listening',thinking:'thinking',working:'working',speaking:'speaking'}[state] || 'idle');
const stateMotion = {idle:'idle',listening:'standing',thinking:'standing',working:'work',greeting:'wave'};
export class LiveMotion {
  constructor(random=Math.random){this.random=random;this.mode='demo';this.state=null;this.motion=null;this.lastTalk='talk2';this.elapsed=0;this.limit=0;this.idleVisits=0;}
  choose(motion){this.motion=motion;this.elapsed=0;this.limit=this.state==='idle'?(motion==='idle'?30+25*this.random():4+2*this.random()):0;return motion;}
  receive(mode,state){
    if(mode===this.mode&&state===this.state)return null;
    const before=this.mode;this.mode=mode;this.state=state;
    if(mode==='demo')return before==='demo'?null:this.choose('idle');
    if(mode!=='connected')return this.choose('idle');
    if(state==='speaking'){this.lastTalk=this.lastTalk==='talk'?'talk2':'talk';return this.choose(this.lastTalk);}
    return this.choose(stateMotion[state]||'idle');
  }
  tick(dt){
    if(this.mode!=='connected')return null;
    this.elapsed+=Math.max(0,Math.min(.1,Number.isFinite(dt)?dt:0));
    if(this.state==='idle'&&this.elapsed>=this.limit){if(this.motion==='idle'){this.idleVisits++;return this.choose(this.idleVisits%3===0?'wave_alt':'standing');}return this.choose('idle');}
    return null;
  }
  loop(id){
    // Change only at a clip boundary, never on every PCM envelope frame.
    if(this.mode!=='connected'||this.state!=='speaking'||id!==this.motion||this.elapsed<10)return null;
    this.lastTalk=id==='talk'?'talk2':'talk';return this.choose(this.lastTalk);
  }
  finished(id){
    if(this.mode==='connected'&&this.state==='idle'&&id==='wave_alt'&&this.motion===id)return this.choose('idle');
    if(this.mode==='connected'&&this.state==='greeting'&&this.motion===id&&id==='wave')return this.choose('idle');
    return null;
  }
}
