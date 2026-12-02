'use strict';
// Appearance only: no user content, credentials or engine state in this store.
(()=>{
 const palettes={indigo:'İndigo',ocean:'Okyanus',violet:'Ametist',ember:'Mercan',forest:'Zümrüt'};
 const key='jarvis.design.palette.v1';
 const titleCase=text=>String(text??'').replace(/(^|[\s/–—-])(\p{L})/gu,(_all,space,letter)=>space+letter.toLocaleUpperCase('tr-TR'));

 function read(){try{const v=localStorage.getItem(key);return Object.hasOwn(palettes,v)?v:'indigo';}catch{return 'indigo';}}
 function apply(v){const value=Object.hasOwn(palettes,v)?v:'indigo';document.documentElement.dataset.palette=value;
  document.querySelectorAll('[data-palette-choice]').forEach(b=>b.setAttribute('aria-pressed',String(b.dataset.paletteChoice===value)));
  window.dispatchEvent(new CustomEvent('jarvis-palette',{detail:value}));return value;
 }
 function choose(v){if(!Object.hasOwn(palettes,v))return;apply(v);try{localStorage.setItem(key,v);}catch{document.querySelector('#palette-status')?.replaceChildren(document.createTextNode('Renk bu oturumda uygulandı; kalıcı kaydedilemedi.'));}}
 function controls(){const box=document.createElement('div');box.className='palette-options';box.setAttribute('aria-label','Arayüz rengi');for(const [id,name] of Object.entries(palettes)){const b=document.createElement('button');b.type='button';b.dataset.paletteChoice=id;b.title=name;b.setAttribute('aria-label',name+' renk paleti');b.setAttribute('aria-pressed',String(read()===id));const dot=document.createElement('i');dot.className='palette-dot';b.append(dot,document.createTextNode(name));b.onclick=()=>choose(id);box.append(b);}return box;}
 window.JarvisDesign={palettes,read,choose,controls,titleCase};apply(read());
 window.addEventListener('storage',e=>{if(e.key===key)apply(read());});window.addEventListener('focus',()=>apply(read()));
 document.addEventListener('DOMContentLoaded',()=>{
  const host=document.querySelector('body>header')||document.querySelector('.hud-scene');
  if(host){const wrap=document.createElement('details');wrap.className='palette-menu';const summary=document.createElement('summary');summary.textContent='Renk';summary.setAttribute('aria-label','Renk seçenekleri');wrap.append(summary,controls());host.append(wrap);
   document.addEventListener('pointerdown',e=>{if(wrap.open&&!wrap.contains(e.target))wrap.open=false;});document.addEventListener('keydown',e=>{if(e.key==='Escape')wrap.open=false;});}
  apply(read());
 });
})();
