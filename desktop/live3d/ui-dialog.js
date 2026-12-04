'use strict';
// One themed, asynchronous prompt per surface. Losing the surface cancels it.
(()=>{
 let active=null;
 const design=window.JarvisDesign;
 function dismiss(){active?.cancel();}
 function ask({title='Jarvis',message='',detail='',buttons=['Tamam'],cancelId=buttons.length-1}={}){
  dismiss();
  const labels=buttons.slice(0,4).map(String);if(!labels.length)labels.push('Tamam');
  const cancel=Number.isInteger(cancelId)&&cancelId>=0&&cancelId<labels.length?cancelId:labels.length-1;
  return new Promise(resolve=>{
   const dialog=document.createElement('dialog');dialog.className='jarvis-dialog';dialog.setAttribute('aria-labelledby','jarvis-dialog-title');dialog.setAttribute('aria-describedby','jarvis-dialog-message');
   const heading=document.createElement('header'),mark=document.createElement('img'),name=document.createElement('h2');mark.src=new URL('assets/jarvis-mark.svg',new URL('.',document.querySelector('script[src$="ui-dialog.js"]').src)).href;mark.alt='';name.id='jarvis-dialog-title';name.textContent=String(title).slice(0,90);heading.append(mark,name);
   const body=document.createElement('div');body.className='jarvis-dialog-body';const text=document.createElement('p');text.id='jarvis-dialog-message';text.textContent=String(message).slice(0,12000);body.append(text);if(detail){const more=document.createElement('p');more.className='jarvis-dialog-detail';more.textContent=String(detail).slice(0,12000);body.append(more);}
   const footer=document.createElement('footer'),previous=document.activeElement;let settled=false;
   function finish(value){if(settled)return;settled=true;if(active?.node===dialog)active=null;dialog.close();dialog.remove();resolve(value);if(!document.hidden&&document.hasFocus()&&previous?.isConnected)previous.focus();}
   const controls=labels.map((label,index)=>{const button=document.createElement('button');button.type='button';button.className='action'+(index===0?' primary':'');button.textContent=label.slice(0,80);button.onclick=()=>finish(index);footer.append(button);return button;});
   dialog.addEventListener('cancel',e=>{e.preventDefault();finish(cancel);});dialog.addEventListener('close',()=>finish(cancel));dialog.addEventListener('click',e=>{if(e.target===dialog){const r=dialog.getBoundingClientRect();if(e.clientX<r.left||e.clientX>r.right||e.clientY<r.top||e.clientY>r.bottom)finish(cancel);}});
   dialog.append(heading,body,footer);document.body.append(dialog);active={node:dialog,cancel:()=>finish(cancel)};dialog.showModal();controls[cancel].focus();
  });
 }
 Object.assign(design,{ask,confirm:async message=>(await ask({title:'İşlemi Onayla',message,buttons:['Onayla','Vazgeç'],cancelId:1}))===0,dismissDialog:dismiss});
 const api=window.desktopDemo||window.jarvisPhone||window.jarvisSettings||window.jarvisOffice||window.workspaceDemo;
 api?.onHidden?.(dismiss);api?.onOpen?.(dismiss);api?.onJarvisState?.(s=>{if(s.mode==='offline'||s.mode==='connecting')dismiss();});api?.onDisconnected?.(dismiss);api?.onDisconnect?.(dismiss);
 api?.onNotice?.(async request=>{const response=await ask(request);api.noticeAnswer(request.id,response);});
 document.addEventListener('visibilitychange',()=>{if(document.hidden)dismiss();});window.addEventListener('blur',dismiss);window.addEventListener('pagehide',dismiss);
})();
