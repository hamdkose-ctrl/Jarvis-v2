'use strict';
// Appearance only: no user content, credentials or engine state in this store.
(()=>{
 const palettes={indigo:'İndigo',ocean:'Okyanus',violet:'Ametist',ember:'Mercan',forest:'Zümrüt'};
 const key='jarvis.design.palette.v1';
 const titleCase=text=>String(text??'').replace(/(^|[\s/–—-])(\p{L})/gu,(_all,space,letter)=>space+letter.toLocaleUpperCase('tr-TR'));

 function read(){try{const v=localStorage.getItem(key);return Object.hasOwn(palettes,v)?v:'ocean';}catch{return 'ocean';}}
 function apply(v){const value=Object.hasOwn(palettes,v)?v:'ocean';document.documentElement.dataset.palette=value;
  document.querySelectorAll('[data-palette-choice]').forEach(b=>b.setAttribute('aria-pressed',String(b.dataset.paletteChoice===value)));
  window.dispatchEvent(new CustomEvent('jarvis-palette',{detail:value}));return value;
 }
 function choose(v){if(!Object.hasOwn(palettes,v))return;apply(v);try{localStorage.setItem(key,v);}catch{document.querySelector('#palette-status')?.replaceChildren(document.createTextNode('Renk bu oturumda uygulandı; kalıcı kaydedilemedi.'));}}
 function controls(){const box=document.createElement('div');box.className='palette-options';box.setAttribute('aria-label','Arayüz rengi');for(const [id,name] of Object.entries(palettes)){const b=document.createElement('button');b.type='button';b.dataset.paletteChoice=id;b.title=name;b.setAttribute('aria-label',name+' renk paleti');b.setAttribute('aria-pressed',String(read()===id));const dot=document.createElement('i');dot.className='palette-dot';b.append(dot,document.createTextNode(name));b.onclick=()=>choose(id);box.append(b);}return box;}
 const icons={phone:'M7 3h10v18H7zM10 17h4',network:'M9 8l6 8M15 8l-6 8M12 2a3 3 0 1 0 0 6 3 3 0 0 0 0-6M5 16a3 3 0 1 0 0 6 3 3 0 0 0 0-6m14 0a3 3 0 1 0 0 6 3 3 0 0 0 0-6',server:'M4 4h16v6H4zm0 10h16v6H4zM7 7h1m-1 10h1',scope:'m12 2 8 4v6c0 6-8 10-8 10S4 18 4 12V6zM8 12l3 3 5-6',pair:'M3 3h6v6H3zm12 0h6v6h-6zM3 15h6v6H3zm12 0h2v2h-2m6-2v6h-6m0-2h2',notify:'M5 16h14l-2-3V8a5 5 0 0 0-10 0v5zM10 20h4',camera:'M3 7h4l2-3h6l2 3h4v14H3zM12 10a4 4 0 1 0 0 8 4 4 0 0 0 0-8'};
 function iconNode(name){const ns='http://www.w3.org/2000/svg',svg=document.createElementNS(ns,'svg'),path=document.createElementNS(ns,'path');svg.setAttribute('viewBox','0 0 24 24');svg.setAttribute('aria-hidden','true');path.setAttribute('d',icons[name]||icons.phone);svg.append(path);return svg;}
 window.JarvisDesign={palettes,read,choose,controls,titleCase,iconNode};apply(read());
 window.addEventListener('storage',e=>{if(e.key===key)apply(read());});window.addEventListener('focus',()=>apply(read()));
 document.addEventListener('DOMContentLoaded',()=>{
  const host=document.querySelector('body>header');
  if(host){const wrap=document.createElement('details');wrap.className='palette-menu';const summary=document.createElement('summary');summary.textContent='Renk';summary.setAttribute('aria-label','Renk seçenekleri');wrap.append(summary,controls());host.append(wrap);
   document.addEventListener('pointerdown',e=>{if(wrap.open&&!wrap.contains(e.target))wrap.open=false;});document.addEventListener('keydown',e=>{if(e.key==='Escape')wrap.open=false;});}
  // Close only navigation disclosures, never a form while the user is typing.
  const menus='.workspace-nav,.conversation-more,.source-menu,.study-history,.palette-menu,.file-toolbar details';
  document.addEventListener('toggle',e=>{if(e.target.matches?.(menus)&&e.target.open)document.querySelectorAll(menus).forEach(d=>{if(d!==e.target)d.open=false;});},true);
  document.addEventListener('click',e=>{if(e.target.closest('button'))e.target.closest(menus)?.removeAttribute('open');});
  document.addEventListener('pointerdown',e=>{document.querySelectorAll(menus).forEach(d=>{if(d.open&&!d.contains(e.target))d.open=false;});});
  document.addEventListener('keydown',e=>{if(e.key==='Escape')document.querySelectorAll(menus).forEach(d=>d.open=false);});
  apply(read());
 });
})();
