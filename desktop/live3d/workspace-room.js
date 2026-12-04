'use strict';
// Screen layout only. Preferences contain proportions, never source/user content.
(function(root){
 const clamp=(value,min,max)=>Math.max(min,Math.min(max,value));
 function pageSize(width,height,naturalWidth,naturalHeight,mode='page',zoom=100){
  if(![width,height,naturalWidth,naturalHeight].every(v=>Number.isFinite(v)&&v>0))return null;
  const ratio=naturalWidth/naturalHeight;
  const w=mode==='page'?Math.min(width,height*ratio):mode==='width'?width:width*clamp(zoom,20,300)/100;
  return {width:w,height:w/ratio,percent:w/width*100};
 }
 function split(host,handle,{key,initial=.6,min=.32,max=.76,onChange=()=>{}}={}){
  const pref='jarvis.workspace.split.'+key;let share=initial,held=false;
  try{const saved=Number(root.localStorage.getItem(pref));if(Number.isFinite(saved)&&saved>=min&&saved<=max)share=saved;}catch{}
  const apply=value=>{share=clamp(value,min,max);host.style.setProperty('--pane-share',(share*100)+'%');handle.setAttribute('aria-valuenow',String(Math.round(share*100)));onChange();};
  handle.setAttribute('role','separator');handle.setAttribute('aria-orientation','vertical');handle.setAttribute('aria-valuemin',String(Math.round(min*100)));handle.setAttribute('aria-valuemax',String(Math.round(max*100)));handle.tabIndex=0;
  const save=()=>{try{root.localStorage.setItem(pref,String(share));}catch{}};
  handle.onpointerdown=e=>{if(e.button!==0)return;held=true;handle.setPointerCapture(e.pointerId);e.preventDefault();};
  handle.onpointermove=e=>{if(!held)return;const r=host.getBoundingClientRect();if(r.width>0)apply((e.clientX-r.left)/r.width);};
  handle.onpointerup=handle.onpointercancel=()=>{if(held){held=false;save();}};
  handle.onkeydown=e=>{const value=e.key==='ArrowLeft'?share-.03:e.key==='ArrowRight'?share+.03:e.key==='Home'?initial:e.key==='End'?max:null;if(value===null)return;e.preventDefault();apply(value);save();};
  handle.ondblclick=()=>{apply(initial);save();};apply(share);
  return ()=>{handle.onpointerdown=handle.onpointermove=handle.onpointerup=handle.onpointercancel=handle.onkeydown=handle.ondblclick=null;};
 }
 function image(img,host,{mode='page',zoom=100,position=null,onChange=()=>{}}={}){
  let stopped=false,percent=100,pendingPosition=position;
  const fit=()=>{if(stopped||!img.isConnected||!host.isConnected)return;const c=root.getComputedStyle(host),number=k=>parseFloat(c[k])||0;
   const size=pageSize(host.clientWidth-number('paddingLeft')-number('paddingRight'),host.clientHeight-number('paddingTop')-number('paddingBottom'),img.naturalWidth,img.naturalHeight,mode,zoom);if(!size)return;
   img.style.width=size.width+'px';img.style.height='auto';img.parentElement.style.width=size.width+'px';percent=size.percent;
   if(pendingPosition){host.scrollLeft=pendingPosition.x*size.width;host.scrollTop=pendingPosition.y*size.height;pendingPosition=null;}
   onChange({mode,percent});
  };
  const observer=new root.ResizeObserver(fit);observer.observe(host);img.addEventListener('load',fit);fit();
  return {fit,get percent(){return percent;},get position(){const r=img.getBoundingClientRect();return {x:host.scrollLeft/Math.max(1,r.width),y:host.scrollTop/Math.max(1,r.height)};},setMode(value){mode=value;fit();},setZoom(value){const r=img.getBoundingClientRect(),x=(host.scrollLeft+host.clientWidth/2)/Math.max(1,r.width),y=(host.scrollTop+host.clientHeight/2)/Math.max(1,r.height);mode='custom';zoom=clamp(value,20,300);fit();const next=img.getBoundingClientRect();host.scrollLeft=x*next.width-host.clientWidth/2;host.scrollTop=y*next.height-host.clientHeight/2;},dispose(){stopped=true;observer.disconnect();img.removeEventListener('load',fit);}};
 }
 const api={pageSize,split,image};if(typeof module==='object'&&module.exports)module.exports=api;else root.JarvisWorkspaceRoom=api;
})(typeof window==='undefined'?globalThis:window);
