'use strict';
window.jarvisCaption.onText((text,kind)=>{document.getElementById('caption').textContent=typeof text==='string'?text:'';document.getElementById('caption-title').textContent=kind==='reply'?'JARVIS · Yanıt':'JARVIS · Konuşuyor';});
