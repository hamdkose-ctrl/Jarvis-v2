// PHONE_V49_CAMERA: explicit local browser sharing, no audio, no background capture.
(()=>{
 const button=$('tool-live-camera'),stopButton=$('live-camera-stop'),video=$('live-camera-video'),status=$('live-camera-status'),panel=$('live-camera-panel');
 let stream=null,session=null,token='',timer=null,epoch=0,inflight=null;
 const setStatus=s=>{status.textContent=s;};
 function post(op,sid,key,jpeg){const body={op,session:sid};if(jpeg!==undefined)body.jpeg=jpeg;
  const controller=new AbortController(),deadline=setTimeout(()=>controller.abort(),4500);
  return fetch('/api/live-camera',{method:'POST',headers:{'X-Token':key,'Content-Type':'application/json'},body:JSON.stringify(body),keepalive:op==='stop',signal:controller.signal}).then(r=>{if(!r.ok)throw Error('Kamera bağlantısı reddedildi.');return r.json();}).finally(()=>clearTimeout(deadline));}
 function stop(message='Kamera paylaşımı kapalı.'){
  ++epoch;clearTimeout(timer);timer=null;const sid=session,key=token,pending=inflight;session=null;token='';
  if(stream)stream.getTracks().forEach(t=>t.stop());stream=null;video.srcObject=null;button.disabled=false;stopButton.disabled=true;setStatus(message);
  if(sid){post('stop',sid,key).catch(()=>{});if(pending)pending.catch(()=>{}).then(()=>post('stop',sid,key)).catch(()=>{});}
 }
 async function tick(ticket){if(ticket!==epoch||!stream||!session)return;
  try{if(document.hidden||localStorage.jk!==token)throw Error('Kamera paylaşımı durduruldu.');
   if(video.readyState>=2&&video.videoWidth&&video.videoHeight){const c=document.createElement('canvas'),scale=Math.min(1,480/Math.max(video.videoWidth,video.videoHeight));c.width=Math.max(1,Math.round(video.videoWidth*scale));c.height=Math.max(1,Math.round(video.videoHeight*scale));c.getContext('2d').drawImage(video,0,0,c.width,c.height);const jpg=c.toDataURL('image/jpeg',0.55).split(',')[1];inflight=post('frame',session,token,jpg);await inflight;if(ticket!==epoch)return;inflight=null;setStatus('Kamera paylaşılıyor · JARVIS önizlemesi açık olabilir.');}
   if(ticket===epoch)timer=setTimeout(()=>tick(ticket),1000);
  }catch(e){if(ticket===epoch)stop('Kamera paylaşımı kesildi. Yeniden başlatabilirsin.');}
 }
 button.onclick=async()=>{if(stream||button.disabled)return;panel.hidden=false;$('tools').close();button.disabled=true;stopButton.disabled=false;const ticket=++epoch;
  try{if(!isSecureContext||!navigator.mediaDevices?.getUserMedia||!localStorage.jk)throw Error('HTTPS ve telefon eşleştirmesi gerekli.');
   const acquired=await navigator.mediaDevices.getUserMedia({video:{facingMode:{ideal:'environment'},width:{ideal:640},height:{ideal:480}},audio:false});if(ticket!==epoch||document.hidden){acquired.getTracks().forEach(t=>t.stop());if(ticket===epoch)stop();return;}
   stream=acquired;video.srcObject=stream;video.muted=true;await video.play();if(ticket!==epoch)return;
   session=Array.from(crypto.getRandomValues(new Uint8Array(16)),b=>b.toString(16).padStart(2,'0')).join('');token=localStorage.jk;
   stream.getVideoTracks().forEach(t=>t.addEventListener('ended',()=>{if(ticket===epoch)stop();},{once:true}));
   inflight=post('start',session,token);await inflight;if(ticket!==epoch)return;inflight=null;await tick(ticket);
  }catch(e){if(ticket===epoch)stop('Kamera başlatılamadı: '+String(e.message||e));}
 };
 stopButton.onclick=()=>stop();addEventListener('pagehide',()=>stop());document.addEventListener('visibilitychange',()=>{if(document.hidden)stop();});
})();
