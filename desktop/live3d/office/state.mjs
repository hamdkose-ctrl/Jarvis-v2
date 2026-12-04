// Presentation only. Never infer a successful result from animation.
export const manager='genel-mudur';
export const visualId=id=>'uzman-'+id;
export const labels={running:'Çalışıyor',queued:'Sırada',pending:'Bekliyor',planning:'Planlanıyor',approval:'Onay bekliyor',question:'Yanıt bekliyor',done:'Tamamlandı',failed:'Başarısız',blocked:'Engellendi',cancelled:'İptal edildi',paused:'Duraklatıldı',interrupted:'Kesildi',stopping:'İptal bekleniyor',incomplete:'Eksik',review:'Kontrol gerekiyor',unavailable:'Kullanılamıyor'};
export const title=s=>labels[s]||s||'Bilinmiyor';
const stepState=s=>({running:'calisiyor',done:'bitti',failed:'hata',cancelled:'durduruldu'}[s]||'sirada');
const jobState=s=>({running:'calisiyor',queued:'sirada',pending:'sirada',done:'bitti',failed:'hata',cancelled:'durduruldu'}[s]||'bosta');
const active=new Set(['running','queued','pending','planning','stopping']);
export const jobKey=j=>j.kind+':'+j.id;
export function roster(members){return [{id:manager,rol:'JARVIS',kisa:'JARVIS',ekip:''},...members.map(m=>({id:visualId(m.id),rol:m.name,kisa:m.name,ekip:m.id==='research'||m.id==='finance'||m.id==='social'||m.id==='store'?'Araştırma ve iş':'Üretim ve operasyon'}))];}
export function project(jobs,members){
 const visible=id=>!id||id==='jarvis'||id==='genel-mudur'?manager:visualId(id);
 const states=new Map([[manager,{state:'bosta',label:'Hazır',rank:0}],...members.map(m=>[visualId(m.id),{state:'bosta',label:m.enabled===false?'Devre dışı':'Hazır',rank:0}])]);
 const set=(id,state,label,rank)=>{if(states.has(id)&&rank>states.get(id).rank)states.set(id,{state,label,rank});};
 const mapped=[];
 for(const j of jobs){const key=jobKey(j),steps=(j.steps||[]).map(s=>({id:s.id,birim:visible(s.specialist?.id),durum:stepState(s.state==='running'&&j.state!=='running'?'pending':s.state)}));
   const running=j.steps?.filter(s=>s.state==='running')||[];
   if(j.state==='running'&&!running.length)set(manager,/model planı bekleniyor/i.test(j.question||'')?'planlaniyor':'calisiyor',j.question||'Görev yürütülüyor',4);
   if(j.state==='planning')set(manager,'planlaniyor','Plan yapıyor',4);
   if(j.state==='queued')set(manager,'bosta','Sırada',1);
   if(j.preferred_specialist&&['queued','pending','planning'].includes(j.state))set(visible(j.preferred_specialist),'bosta','Sırada',1);
   for(const s of j.steps||[]){const id=visible(s.specialist?.id);if(s.state==='running'&&j.state==='running')set(id,'calisiyor',s.tool||'Görev yürütüyor',5);else if(active.has(j.state)&&['queued','pending'].includes(s.state))set(id,'bosta','Sırada',1);else if(['approval','question','paused','blocked','review'].includes(s.state))set(id,'bosta',title(s.state),2);else if(s.state==='failed'&&active.has(j.state))set(id,'hata','Adım başarısız',3);}
   // Keep real task/step identities; no fake verification or approval stage.
   mapped.push({id:key,hedef:'otomatik',durum:jobState(j.state),adimlar:steps});
 }
 return {states,mapped};
}
export function initializeHistory(scene,jobs){
 // Original gecmis() marks queued steps as seen as well; leave those eligible for a later real start.
 scene.gecmis(jobs);
 for(const j of jobs)(j.adimlar||[]).forEach((s,i)=>{if(s.durum==='sirada')scene.gorulen.delete(`${j.id}-${s.id??i}`);});
}
export function validTime(s){return /^(?:[01]\d|2[0-3]):[0-5]\d$/.test(s);}
export function acceptanceSummary(jobs,llm){
 const rows=Array.isArray(jobs)?jobs:[], terminal=new Set(['done','failed','cancelled','interrupted']);
 const state=j=>j&&typeof j.state==='string'?j.state:'';
 const shape=j=>({id:jobKey(j),request:String(j.request||'Görev').slice(0,180),state:state(j),steps:(j.steps||[]).length,
   artifacts:(j.steps||[]).reduce((n,s)=>n+(Array.isArray(s.artifacts)?s.artifacts.length:0),0)});
 const counts={total:rows.length,active:0,pending:0,done:0,failed:0};
 for(const j of rows){const s=state(j);if(active.has(s))counts.active++;if(s==='approval'||s==='question')counts.pending++;if(s==='done')counts.done++;if(s==='failed')counts.failed++;}
 return {counts,
   llm:{up:!!llm?.ollama_up,model:String(llm?.local_model||llm?.ollama_model||'')},
   pending:rows.filter(j=>['approval','question'].includes(state(j))).map(shape),
   recent:rows.filter(j=>terminal.has(state(j))).slice(0,6).map(shape)};
}
