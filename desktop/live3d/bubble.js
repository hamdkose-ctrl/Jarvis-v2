'use strict';
const card=document.querySelector('article'),actions=document.getElementById('tip-actions');
window.jarvisCaption.onText((text,kind)=>{
 document.getElementById('caption').textContent=typeof text==='string'?text:'';
 document.getElementById('caption-title').textContent=kind==='tip'?'Jarvis · Küçük Bir İpucu':kind==='reply'?'JARVIS · Yanıt':'JARVIS · Konuşuyor';
 actions.hidden=kind!=='tip';card.classList.toggle('tip',kind==='tip');
});
document.getElementById('tip-dismiss').onclick=()=>window.jarvisCaption.action('dismiss');
document.getElementById('tip-disable').onclick=()=>window.jarvisCaption.action('disable');
card.onmouseenter=()=>{if(!actions.hidden)window.jarvisCaption.action('hold',true);};
card.onmouseleave=()=>{if(!actions.hidden)window.jarvisCaption.action('hold',false);};
