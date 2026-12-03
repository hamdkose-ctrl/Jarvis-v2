'use strict';
// Local onboarding only: no model, speech, tool call or conversation storage.
const MINUTE=60000;
const TIPS=Object.freeze([
 {id:'files',text:'Bir dosya ekleyip ne yapmak istediğini yazabilirsin. Özetleme, karşılaştırma ve tablo işlemlerini Dosya Masası’ndan da seçebilirsin.'},
 {id:'study',text:'Bir konuyu birlikte çalışabiliriz. Çalışma Modu’na kaynak ekleyip Anlat, Soru Çöz veya Kendimi Dene seçeneklerini kullanabilirsin.'},
 {id:'experts',text:'Ekip’te bir uzman seçerek görevini ve durumunu görebilirsin. Her uzmanın yeteneklerini kendi ayarlarından düzenleyebilirsin.'},
 {id:'daily',text:'Günlük’te bugünün programını ve yapılacaklarını birlikte görebilirsin. Ekle düğmesinden etkinlik, görev veya not oluşturabilirsin.'},
 {id:'screen',text:'Ekran ve PC alanından bir görüntüyü birlikte inceleyebiliriz. İnceleme açıkken paylaşımı aynı alandan kapatabilirsin.'},
 {id:'phone',text:'Telefon alanından eşleştirmeyi başlatabilirsin. Bağlantı kurulduğunda bildirim ve kamera seçenekleri görünür.'},
 {id:'messages',text:'Mesajlar alanında alıcıyı seçip cevap taslağını düzenleyebilirsin. Mesajı göndermek için ayrıca onay vermen gerekir.'},
 {id:'history',text:'Sohbet’te Geçmiş düğmesiyle önceki konuşmalarına dönebilirsin. Dosya ekleri de ilgili konuşmayla birlikte bulunur.'},
 {id:'voice',text:'Ses ve mikrofonu masaüstü menüsünden ayrı ayrı açıp kapatabilirsin. Mikrofon cihazını Ses ve Görünüm’den seçebilirsin.'},
 {id:'appearance',text:'Ses ve Görünüm’den arayüz rengini ve benim boyutumu değiştirebilirsin. Beni sürükleyerek masaüstünde başka bir yere taşıyabilirsin.'}
]);
function createMascotCoach({now=Date.now,random=Math.random,preferences={},onChange=()=>{}}={}){
 let enabled=preferences.enabled!==false,seen=new Set((Array.isArray(preferences.seen)?preferences.seen:[]).filter(id=>TIPS.some(t=>t.id===id))),last=[...seen].at(-1)||'',active=null,quietUntil=0,held=false;
 const delay=()=>30*MINUTE+Math.min(1,Math.max(0,random()))*30*MINUTE;
 let due=now()+delay();
 const snapshot=()=>({enabled,seen:[...seen]});
 function dismiss(){if(!active)return;active=null;held=false;due=now()+delay();}
 return {
  preferences:snapshot,
  setEnabled(value){if(typeof value!=='boolean')return;enabled=value;active=null;held=false;due=now()+delay();onChange(snapshot());},
  dismiss,
  presented(){if(active&&!active.presented){active.until=now()+active.reading;active.presented=true;}},
  hold(value){if(!active)return;held=value===true;if(!held)active.until=Math.max(active.until,now()+6000);},
  tick(eligible){
   const time=now();
   if(!eligible){quietUntil=time+20000;dismiss();return null;}
   if(!enabled)return null;
   if(active){if(!held&&time>=active.until){dismiss();return null;}return active.text;}
   if(time<due||time<quietUntil)return null;
   let options=TIPS.filter(t=>!seen.has(t.id));
   if(!options.length){seen.clear();options=TIPS.filter(t=>t.id!==last);}
   const tip=options[Math.min(options.length-1,Math.floor(Math.max(0,random())*options.length))];
   seen.add(tip.id);last=tip.id;
   const reading=Math.min(30000,Math.max(18000,5000+tip.text.split(/\s+/).length*500));
   active={text:tip.text,reading,presented:false,until:time+reading};onChange(snapshot());return active.text;
  }
 };
}
module.exports={createMascotCoach,TIPS};
