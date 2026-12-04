'use strict';
// One persistent conversation surface. The engine remains the owner of history,
// user identity and execution; moving between workspace views never resends a turn.
// The chat composer stays editable. Only exact, supported file intents use the
// existing typed file route; arbitrary language still goes through normal chat.
function selectedFileIntent(text,selected,commands){
 const paths=selected.map(f=>f.path);
 if(!paths.length)return null;
 if(text===commands.compare){
  if(paths.length<2)throw Error('Karşılaştırmak için en az iki farklı dosya seç.');
  return {action:'compare',paths};
 }
 if(text===commands.summary||text==='Ekli dosyaları özetle.'){
  if(paths.length===1)return {action:'do',path:paths[0],operation:'ozet'};
  return {action:'workbench',operation:'ozet',paths};
 }
 const tableIntent=(operation,options)=>{
  if(!paths.every(p=>/\.(xlsx|xlsm|csv)$/i.test(p)))return null;
  return {action:'workbench',operation,paths,options:{format:'.xlsx',...options}};
 };
 const columns=value=>{
  const items=value.split(',').map(s=>s.trim());
  if(!items.length||items.length>30||items.some(s=>!s||s.length>200||s.includes('\0')))throw Error('Sütun adlarını virgülle ayırarak yaz.');
  return items;
 };
 if(commands.merge&&text===commands.merge){
  if(paths.length<2)throw Error('Birleştirmek için en az iki dosya seç.');
  const exts=paths.map(p=>(p.split(/[\\/]/).pop()||'').toLowerCase().match(/\.([^.]+)$/)?.[1]||''),pdfs=exts.every(e=>e==='pdf'),tables=exts.every(e=>/^(xlsx|xlsm|csv)$/.test(e));
  if(!pdfs&&!tables)throw Error('Birleştirme için ya hepsi PDF ya hepsi Excel/CSV olmalı.');
  return {action:'workbench',operation:'merge',paths,options:{format:pdfs?'.pdf':'.xlsx'}};
 }
 const dedupe=commands.dedupe?.trim();
 if(dedupe&&text.startsWith(dedupe)){
  const detail=text.slice(dedupe.length).trim();
  return tableIntent('dedupe',detail==='tüm sütunlar'?{}:{columns:columns(detail)});
 }
 const group=commands.group?.trim();
 if(group&&text.startsWith(group)){
  const parts=text.slice(group.length).trim().match(/^(.+?);\s*toplam:\s*(.+)$/i);
  if(!parts)throw Error('Grup sütunlarını ve toplam sütunlarını yaz. Örnek: Malzeme; toplam: Tutar');
  return tableIntent('group_sum',{by:columns(parts[1]),sum:columns(parts[2])});
 }
 for(const key of ['table','extract']){
  const prefix=commands[key]?.trim();
  if(!prefix||!text.startsWith(prefix))continue;
  const detail=text.slice(prefix.length).trim();
  if(!detail)throw Error(key==='table'?'Tablo için sütun adlarını yaz.':'Çıkarılacak bilgileri yaz.');
  const instruction=key==='table'?'Sütunlar: '+detail:detail;
  if(instruction.length>4000||instruction.includes('\0'))throw Error('Belge işlem bilgisi çok uzun veya geçersiz.');
  return {action:'workbench',operation:'table',paths,options:{format:'.xlsx',instruction}};
 }
 if(text.startsWith(commands.convert.trim())){
  const format=text.slice(commands.convert.trim().length).trim().toLocaleLowerCase('tr-TR').replace(/^\./,'').replace(/[.!]$/,'');
  const formats={excel:'excel',xlsx:'excel',word:'word',docx:'word',pdf:'pdf'};
  const operation=Object.hasOwn(formats,format)?formats[format]:null;
  if(!operation)throw Error('Dönüştürmek için hedef biçim olarak Excel, Word veya PDF yaz.');
  if(paths.length!==1)throw Error('Dönüştürmek için tek dosya seç.');
  return {action:'do',path:paths[0],operation};
 }
 return null;
}
// Safe, dependency-free Markdown for assistant replies. Source text is always
// inserted as text nodes; raw HTML in a model/document reply never executes.
const JarvisMarkdown=(()=>{
 const inline=(host,text)=>{
  const pattern=/(\*\*[^*\n]+\*\*|__[^_\n]+__|`[^`\n]+`|\[[^\]\n]+\]\((https?:\/\/[^\s)]+)\))/g;
  let last=0,match;
  while((match=pattern.exec(text))){
   if(match.index>last)host.append(document.createTextNode(text.slice(last,match.index)));
   const token=match[0];
   if((token.startsWith('**')&&token.endsWith('**'))||(token.startsWith('__')&&token.endsWith('__'))){
    const strong=document.createElement('strong');strong.textContent=token.slice(2,-2);host.append(strong);
   }else if(token.startsWith('`')){
    const code=document.createElement('code');code.textContent=token.slice(1,-1);host.append(code);
   }else{
    const link=document.createElement('a');link.textContent=token.slice(1,token.indexOf(']'));link.href=match[2];link.target='_blank';link.rel='noreferrer noopener';host.append(link);
   }
   last=pattern.lastIndex;
  }
  if(last<text.length)host.append(document.createTextNode(text.slice(last)));
 };
 const cells=line=>line.trim().replace(/^\||\|$/g,'').split('|').map(cell=>cell.trim());
 const tableRule=line=>/^\s*\|?\s*:?-{3,}:?\s*(?:\|\s*:?-{3,}:?\s*)+\|?\s*$/.test(line);
 const render=input=>{
  const fragment=document.createDocumentFragment(),lines=String(input??'').replace(/\r/g,'').split('\n');
  let paragraph=[];
  const flush=()=>{if(!paragraph.length)return;const p=document.createElement('p');inline(p,paragraph.join('\n'));fragment.append(p);paragraph=[];};
  for(let i=0;i<lines.length;i++){
   const line=lines[i];
   if(/^\s*```/.test(line)){
    flush();const language=line.trim().slice(3).trim(),body=[];i++;
    while(i<lines.length&&!/^\s*```/.test(lines[i]))body.push(lines[i++]);
    const pre=document.createElement('pre'),code=document.createElement('code');code.textContent=body.join('\n');if(language)code.dataset.language=language;pre.append(code);fragment.append(pre);continue;
   }
   if(!line.trim()){flush();continue;}
   if(line.includes('|')&&tableRule(lines[i+1]||'')){
    flush();const wrap=document.createElement('div');wrap.className='message-table';const table=document.createElement('table');
    const head=document.createElement('thead'),headRow=document.createElement('tr');for(const value of cells(line)){const th=document.createElement('th');th.textContent=value;headRow.append(th);}head.append(headRow);
    const body=document.createElement('tbody');i+=2;
    while(i<lines.length&&lines[i].includes('|')&&lines[i].trim()){const row=document.createElement('tr');for(const value of cells(lines[i])){const td=document.createElement('td');td.textContent=value;row.append(td);}body.append(row);i++;}
    i--;table.append(head,body);wrap.append(table);fragment.append(wrap);continue;
   }
   const heading=/^\s{0,3}(#{1,6})\s+(.+)$/.exec(line);
   if(heading){flush();const h=document.createElement('h'+Math.min(4,heading[1].length));inline(h,heading[2]);fragment.append(h);continue;}
   if(/^\s*(?:[-*+]|\d+[.)])\s+/.test(line)){
    flush();const ordered=/^\s*\d/.test(line),list=document.createElement(ordered?'ol':'ul');
    while(i<lines.length&&/^\s*(?:[-*+]|\d+[.)])\s+/.test(lines[i])){const item=document.createElement('li');inline(item,lines[i].replace(/^\s*(?:[-*+]|\d+[.)])\s+/,''));list.append(item);i++;}
    i--;fragment.append(list);continue;
   }
   if(/^\s*>\s?/.test(line)){flush();const quote=document.createElement('blockquote');inline(quote,line.replace(/^\s*>\s?/,''));fragment.append(quote);continue;}
   if(/^\s*(?:---+|___+|\*\*\*+)\s*$/.test(line)){flush();fragment.append(document.createElement('hr'));continue;}
   paragraph.push(line);
  }
  flush();return fragment;
 };
 return {render};
})();
window.JarvisMarkdown=JarvisMarkdown;
window.JarvisChat={mount(root,api,{selectTool,isBusy,onOwner,onStudy,onStudyMode}={}){
 const toolIcon=path=>`<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="${path}"/></svg>`;
 root.innerHTML=`<header class="conversation-head"><div class="conversation-owner"><small id="conversation-owner">JARVIS · Hazır</small></div><div class="conversation-actions" role="toolbar" aria-label="Sohbet Araçları"><button data-chat="past" aria-pressed="false">${toolIcon('M3 4v5h5M3 9a9 9 0 1 1 0 6M12 7v5l3 2')}Geçmiş</button><button data-chat="files" aria-pressed="false">${toolIcon('M3 7V4h7l3 3h8v13H3z')}Dosya Masası</button><button data-chat-tool="5" aria-pressed="false">Ekran / PC</button><button data-chat-tool="3" aria-pressed="false">Mesajlar</button><button data-chat="reset" title="Geçmişi silmeden yeni sohbet başlat">Yeni Sohbet</button><button data-chat="stop" title="Ön plandaki konuşmayı veya işi durdur">İşi Durdur</button><button data-chat="study" class="study-entry">${toolIcon('m12 3 10 5-10 5L2 8zm-10 9 10 5 10-5M2 16l10 5 10-5')}Çalışma Modu</button></div></header><section class="conversation-history" hidden aria-label="Konuşma Geçmişi"><strong>Konuşma Geçmişi</strong><label>Gün<select id="conversation-day" aria-label="Sohbet Günü"><option value="">Tüm Günler</option></select></label><button data-chat="history-delete" disabled>Günü Sil</button><button data-chat="history-clear">Tüm Geçmişi Sil</button><button data-chat="past">Sohbete Dön</button><small>Günü Sil, seçilen tarihin bütün mesajlarını siler.</small></section><nav class="file-toolbar" aria-label="Dosya İşlemleri" hidden><button data-file-command="compare">${toolIcon('M8 3v18M16 3v18M3 8l5-5 5 5M11 16l5 5 5-5')}Karşılaştır</button><button data-file-command="table">${toolIcon('M3 4h18v16H3zM3 9h18M9 9v11')}Tablo Çıkar</button><button data-file-command="merge">${toolIcon('m3 7 9-5 9 5-9 5zM3 12l9 5 9-5M3 17l9 5 9-5')}Birleştir</button><button data-file-command="convert">${toolIcon('M3 7h18l-4-4M21 17H3l4 4')}Dönüştür</button><details><summary>Diğer İşlemler</summary><div><button data-file-command="extract">Veri Çıkar</button><button data-file-command="dedupe">Tekrarları Ayıkla</button><button data-file-command="group">Grupla</button><button data-file-command="summary">Özetle</button></div></details></nav><div id="conversation-log" class="conversation-log" role="log" aria-live="polite"></div><div id="conversation-recovery" hidden></div><div id="conversation-files" hidden></div><form id="conversation-form"><textarea id="conversation-input" aria-label="Mesaj" placeholder="Jarvis’e yaz…" rows="1" maxlength="12000"></textarea><div class="conversation-compose-actions"><button type="button" data-chat="attach" aria-label="Dosya Ekle" title="Dosya Ekle">${toolIcon('m8 12 6-6a3 3 0 0 1 4 4l-8 8a5 5 0 0 1-7-7l9-9m-6 12 8-8')}</button><button type="button" data-chat="talk" aria-label="Konuş" title="Konuş">${toolIcon('M9 5a3 3 0 0 1 6 0v7a3 3 0 0 1-6 0zM5 10v2a7 7 0 0 0 14 0v-2m-7 9v3m-4 0h8')}</button><button type="submit" class="conversation-send" aria-label="Gönder" title="Gönder">${toolIcon('m2 10 20-8-8 20-3-9-9-3zm9 3L22 2')}</button></div></form><div id="conversation-status" role="status"></div>`;
 const $=s=>root.querySelector(s),log=$('#conversation-log'),input=$('#conversation-input'),status=$('#conversation-status'),files=$('#conversation-files'),recovery=$('#conversation-recovery'),historyTools=$('.conversation-history'),daySelect=$('#conversation-day');
 let previewEpoch=0,drawer=null,fileMode=false,previewImageView=null,previewSplitDispose=null,previewHandle=null;
 const fileCommands={
  compare:'Seçili dosyaları karşılaştır. Benzerlikleri, farkları ve kaynaklarını göster.',
  table:'Seçili dosyalardaki bilgileri tabloya çıkar. Kullanılacak sütunlar: ',
  merge:'Seçili PDF veya Excel/CSV dosyalarını birleştir.',
  convert:'Seçili dosyaları dönüştür. Hedef biçim: ',
  extract:'Seçili dosyalardan şu bilgileri çıkar: ',
  dedupe:'Seçili tablolarda tekrarları ayıkla. Eşleştirme sütunları: ',
  group:'Seçili tabloları grupla. Grup sütunları: ',
  summary:'Seçili dosyaları kaynaklarıyla birlikte özetle.'
 };
 function setFileMode(value){
  fileMode=value;root.classList.toggle('file-desk',value);
  root.querySelector('.file-toolbar').hidden=!value;
  $('[data-chat=files]').setAttribute('aria-pressed',String(value));
  input.placeholder=value?'Dosyalarla Ne Yapmak İstersin?':'Jarvis’e yaz…';
  paintFiles();
 }

 function closePreview(){previewEpoch++;previewImageView?.dispose();previewImageView=null;previewSplitDispose?.();previewSplitDispose=null;previewHandle?.remove();previewHandle=null;drawer?.remove();drawer=null;document.getElementById('workbench').classList.remove('with-preview','preview-focused');}
 let active=false,mode='connecting',motorState='idle',owner='',ownerName='',epoch=0,past=false,attachments=[],readTask=null,busy=false,lastRows='',lastRead=0,checking=false,stopping=false,historyConfirming=false,selectedDay='',filePoll=0;
 const stateNames={idle:'Hazır',listening:'Dinliyor',thinking:'Düşünüyor',working:'Çalışıyor',speaking:'Konuşuyor',greeting:'Hazır'};
 const sayStatus=t=>status.textContent=t||'';
 function paintState(){const connected=mode==='connected';historyTools.hidden=!past;root.classList.toggle('history-open',past);daySelect.disabled=!connected||!owner||busy||checking||historyConfirming;root.querySelector('[data-chat=history-delete]').disabled=!past||!selectedDay||!connected||!owner||busy||checking||historyConfirming;root.querySelector('[data-chat=history-clear]').disabled=!past||!connected||!owner||busy||checking||historyConfirming;$('#conversation-owner').textContent=(ownerName||'JARVIS')+' · '+(connected?(stateNames[motorState]||'Hazır'):'Motor Bağlı Değil');root.querySelectorAll('[data-chat=reset],[data-chat=past],[data-chat=attach],.conversation-send').forEach(b=>b.disabled=!connected||!owner||busy||checking);$('[data-chat=stop]').disabled=!connected||!owner||checking||stopping;$('[data-chat=talk]').disabled=!connected;files.querySelectorAll('button,input').forEach(b=>b.disabled=!connected||!owner||busy||checking);log.querySelectorAll('[data-output-action]').forEach(b=>b.disabled=!connected||!owner||busy||checking);}
 function hint(text){log.replaceChildren();const el=document.createElement('p');el.className='conversation-hint';el.textContent=text;log.append(el);lastRows='';}
 function fileButton(label,fn){const b=document.createElement('button');b.type='button';b.textContent=label;b.disabled=busy||checking||!owner||mode!=='connected';b.onclick=fn;return b;}
 async function openOutput(who,rid,path,reveal){
  if(mode!=='connected'||!owner||owner!==who){sayStatus('Etkin kullanıcı değişti; çıktıyı yeniden aç.');return;}
  try{
   const r=await api.request({action:'open_result',owner:who,rid,path,reveal:!!reveal});
   if(!r.ok)throw Error(r.error||'Çıktı doğrulanamadı.');
   sayStatus(reveal?'Çıktı klasörde gösterildi.':'Çıktı açıldı.');
  }catch(e){sayStatus(String(e.message||e));}
 }
 async function pollFileResult(rid,who,stamp,token){
  for(let attempt=0;attempt<150;attempt++){
   await new Promise(resolve=>setTimeout(resolve,2000));
   if(token!==filePoll||owner!==who||epoch!==stamp||mode!=='connected')return;
   try{
    const r=await api.request({action:'result',owner:who,rid});
    if(!r.ok||token!==filePoll||owner!==who||epoch!==stamp)continue;
    const state=r.data?.state,outputs=Array.isArray(r.data?.outputs)?r.data.outputs:[],replies=Array.isArray(r.data?.replies)?r.data.replies:[];
    if(state==='done'){sayStatus(outputs.length?('Hazır · '+outputs.length+' çıktı sohbette.'):(replies.length?'Yanıt hazır.':'Dosya işlemi tamamlandı.'));void refresh(true);return;}
    if(state==='cancelled'){sayStatus('Dosya işlemi iptal edildi.');void refresh(true);return;}
    if(state==='queued'||state==='running')sayStatus('Dosya işlemi sürüyor…');
   }catch{if(token===filePoll&&stamp===epoch)sayStatus('İşlem durumu okunamadı; sonucu sohbet geçmişinden izleyebilirsin.');return;}
  }
  if(token===filePoll&&stamp===epoch)sayStatus('Dosya işlemi sürüyor; sonucu sohbet geçmişinden izleyebilirsin.');
 }
 function paintFiles(){
  files.replaceChildren();files.hidden=!fileMode&&!attachments.length;
  if(fileMode){
   const heading=document.createElement('h2');heading.textContent='Eklenen Dosyalar'+(attachments.length?' · '+attachments.length:'');
   const add=fileButton('＋ Dosya Ekle',()=>action('upload'));files.append(heading,add);
   if(!attachments.length){const empty=document.createElement('p');empty.className='muted';empty.textContent='Birlikte incelemek istediğin dosyaları ekle.';files.append(empty);}
  }
  attachments.forEach((f,i)=>{
   const chip=document.createElement('div');chip.className='attachment-chip';
   const mark=document.createElement('input');mark.type='checkbox';mark.checked=f.selected!==false;
   mark.setAttribute('aria-label',f.name+' dosyasını işleme dahil et');mark.disabled=busy||checking;
   mark.onchange=()=>{f.selected=mark.checked;};
   const type=document.createElement('span');type.className='file-type';type.textContent=f.name.split('.').pop().slice(0,5).toUpperCase();
   const name=fileButton(f.name,()=>preview(f));name.title=f.name+' · Önizle';
   const remove=fileButton('×',()=>{attachments.splice(i,1);closePreview();paintFiles();});remove.setAttribute('aria-label',f.name+' ekini kaldır');
   chip.append(mark,type,name,remove);files.append(chip);
  });
  if(attachments.length){
   const actions=document.createElement('div');actions.className='attachment-options';
   actions.append(fileButton('Özetle',()=>{input.value='Ekli dosyaları özetle.';input.focus();}),fileButton('Soru Sor',()=>{input.placeholder='Ekli dosya hakkında sorunu yaz…';input.focus();}),fileButton('Çalış',()=>{
    const selected=attachments.filter(f=>f.selected!==false);
    if(selected.length!==1){sayStatus('Çalışmak için tek kaynak seç.');return;}
    void transferStudy(selected[0]);
   }));files.append(actions);
  }
 }
 async function transferStudy(file){
  if(!active||!owner||checking||busy||mode!=='connected'||!onStudy)return;
  const who=owner,stamp=epoch;busy=true;paintState();
  try{
   if(readTask)await readTask;
   if(!active||owner!==who||epoch!==stamp||checking||mode!=='connected')return;
   await onStudy(file,who);
  }catch(e){if(stamp===epoch&&owner===who)sayStatus(String(e.message||e));}
  finally{busy=false;paintState();void refresh();}
 }
 async function preview(file){
  closePreview();if(!active||!owner||checking||mode!=='connected'||busy)return;const who=owner,stamp=epoch,ticket=previewEpoch;
  const host=document.getElementById('workbench'),box=document.createElement('aside');box.className='attachment-preview';box.setAttribute('aria-label','Dosya Önizlemesi');
  const heading=document.createElement('div');heading.className='preview-heading';const name=document.createElement('strong');name.textContent=file.name;name.title=file.name;
  let focusFit='page';const focus=fileButton('Belgeyi Büyüt',()=>{const value=!host.classList.contains('preview-focused');host.classList.toggle('preview-focused',value);if(value){focusFit=fit.value;fit.value='width';}else fit.value=focusFit;previewImageView?.setMode(fit.value);focus.textContent=value?'Sohbetle Birlikte':'Belgeyi Büyüt';focus.setAttribute('aria-pressed',String(value));previewImageView?.fit();});focus.setAttribute('aria-pressed','false');
  heading.append(name,focus,fileButton('Kapat',closePreview));
  const bar=document.createElement('div');bar.className='preview-view';const fit=document.createElement('select');fit.setAttribute('aria-label','Önizleme Görünümü');for(const [value,label] of [['page','Sayfaya Sığdır'],['width','Genişliğe Sığdır']]){const option=document.createElement('option');option.value=value;option.textContent=label;fit.append(option);}fit.onchange=()=>previewImageView?.setMode(fit.value);
  const zoomValue=document.createElement('span');const zoomBy=step=>{if(!previewImageView)return;previewImageView.setZoom(previewImageView.percent+step);if(!fit.querySelector('[value=custom]')){const option=document.createElement('option');option.value='custom';option.textContent='Özel Yakınlaştırma';fit.append(option);}fit.value='custom';};
  const less=fileButton('−',()=>zoomBy(-25)),more=fileButton('+',()=>zoomBy(25));less.setAttribute('aria-label','Önizlemeyi Uzaklaştır');more.setAttribute('aria-label','Önizlemeyi Yakınlaştır');bar.append(fit,less,zoomValue,more);
  const content=document.createElement('div');content.className='preview-content';content.textContent='Önizleme Hazırlanıyor…';box.append(heading,bar,content);
  const handle=document.createElement('div');handle.className='workspace-divider';handle.setAttribute('aria-label','Sohbet ve Belge Genişliği');host.classList.add('with-preview');host.append(handle,box);drawer=box;previewHandle=handle;
  previewSplitDispose=window.JarvisWorkspaceRoom?.split(host,handle,{key:'chat',initial:.52,min:.35,max:.7});
  try{const r=await api.request({action:'preview',owner:who,path:file.path});if(stamp!==epoch||ticket!==previewEpoch||owner!==who||!active||mode!=='connected')return;if(!r.ok||r.data?.owner!==who)throw Error(r.error||'Önizleme doğrulanamadı.');
   if(typeof r.data.image==='string'&&r.data.image.length<29000000&&/^data:image\/(webp|png|jpeg);base64,[A-Za-z0-9+/=]+$/.test(r.data.image)){
    const wrap=document.createElement('div');wrap.className='document-image-wrap';const img=document.createElement('img');img.alt=file.name;img.src=r.data.image;wrap.append(img);content.replaceChildren(wrap);previewImageView=window.JarvisWorkspaceRoom?.image(img,content,{mode:fit.value,onChange:({percent})=>zoomValue.textContent=Math.round(percent)+'%'});
   }else content.textContent='Bu Dosya Türünde Görsel Önizleme Yok. Sorunu Sohbetten Yazabilirsin.';
  }catch(e){if(stamp===epoch&&ticket===previewEpoch)content.textContent=String(e.message||e);}
 }

 function setRecovery(text){recovery.replaceChildren();recovery.hidden=!text;if(!text)return;const p=document.createElement('span');p.textContent='Maskottan Gelen Metin: '+text;const b=document.createElement('button');b.type='button';b.textContent='Taslağa Al';b.onclick=()=>{input.value=input.value?input.value+'\n'+text:text;input.focus();setRecovery('');};recovery.append(p,b);}
 function clearOwner(message){if(historyConfirming)window.JarvisDesign.dismissDialog();filePoll++;selectedDay='';closePreview();epoch++;checking=false;root.classList.remove('checking-owner');owner='';ownerName='';past=false;$('[data-chat=past][aria-pressed]').setAttribute('aria-pressed','false');attachments=[];setFileMode(false);input.value='';setRecovery('');paintFiles();hint(message);paintState();}
 function mergeFiles(picked){const list=attachments.slice();for(const item of picked||[])if(typeof item?.path==='string'&&typeof item.name==='string'&&!list.some(x=>x.path===item.path))list.push({path:item.path,name:item.name});attachments=list.slice(0,10);if(picked?.length)setFileMode(true);else paintFiles();if(list.length>10)sayStatus('En Fazla 10 Ek Tutulabilir.');}
 api.onDrop?.(async result=>{
  if(!result?.ok){sayStatus(result?.error||'Dosyalar eklenemedi.');return;}
  if(!owner||checking)await refresh(true);
  if(!owner){sayStatus('Dosyalar yüklendi; sohbet sahibi doğrulanamadı.');return;}
  if(result.data?.owner!==owner){clearOwner('Etkin Kullanıcı Değişti.');return;}
  const files=Array.isArray(result.data?.files)?result.data.files:[];
  mergeFiles(files);
  sayStatus(files.length?('Dosyalar Eklendi · '+files.length):'Dosya Seçilmedi.');
 });
 function paintRows(rows,limited){const days=[...new Set(rows.map(row=>String(row.ts||'').slice(0,10)).filter(day=>/^\d{4}-\d{2}-\d{2}$/.test(day)))].sort().reverse();
  if(daySelect.dataset.days!==days.join(',')){daySelect.dataset.days=days.join(',');daySelect.replaceChildren();for(const day of ['',...days]){const option=document.createElement('option');option.value=day;option.textContent=day?new Date(day+'T12:00:00').toLocaleDateString('tr-TR',{day:'numeric',month:'long',year:'numeric'}):'Tüm Günler';daySelect.append(option);}if(!days.includes(selectedDay))selectedDay='';daySelect.value=selectedDay;paintState();}
  if(past&&selectedDay)rows=rows.filter(row=>String(row.ts||'').slice(0,10)===selectedDay);
  const signature=JSON.stringify([owner,past,selectedDay,rows,limited]);if(signature===lastRows)return;const bottom=log.scrollHeight-log.scrollTop-log.clientHeight<50,previous=log.scrollTop;log.replaceChildren();if(limited){const el=document.createElement('p');el.className='conversation-hint';el.textContent='Son Kayıtlar Gösteriliyor.';log.append(el);}if(!rows.length)hint(past?'Geçmişte Kayıt Yok.':'Yeni Mesajını Yaz Veya Konuş.');for(const row of rows){if(!['user','assistant','system'].includes(row.role))continue;const el=document.createElement('article');el.className='conversation-message '+row.role;const name=document.createElement('small');name.textContent=(row.role==='user'?'Sen':row.role==='system'?'Sistem':'JARVIS')+(row.ts?' · '+row.ts.slice(11,16):'');const text=document.createElement('div');text.className='message-text';try{text.append(JarvisMarkdown.render(row.text));}catch{text.textContent=String(row.text||'');}el.append(name,text);if(row.role==='assistant'){const links=[...new Set((String(row.text||'').match(/https:\/\/[^\s<>"']+/g)||[]).map(x=>x.replace(/[),.;]+$/,'')))].slice(0,12);if(links.length){const sources=document.createElement('details'),heading=document.createElement('summary');heading.textContent='Kaynaklar ('+links.length+')';sources.append(heading);for(const url of links){try{const address=new URL(url);const link=fileButton(address.hostname,()=>api.studyLink?.(url));link.title=url;sources.append(link);}catch{}}el.append(sources);}}if(row.role==='user'||row.role==='assistant'){const paths=[...String(row.text||'').matchAll(/"((?:[A-Za-z]:\\|\/)[^"\r\n]+)"/g)].slice(0,10);for(const match of paths){const path=match[1],label=path.split(/[\\/]/).pop();el.append(fileButton('▤ '+label,()=>preview({path,name:label})));}}if(row.role==='assistant'&&row.source==='dosyalar'&&/^[a-f0-9]{32}$/.test(row.rid||'')&&Array.isArray(row.outputs)){const who=owner;for(const output of row.outputs){if(typeof output?.name!=='string'||typeof output.path!=='string')continue;const item=document.createElement('div');item.className='attachment-options';const open=fileButton('▤ '+output.name,()=>openOutput(who,row.rid,output.path));const reveal=fileButton('Klasörde Göster',()=>openOutput(who,row.rid,output.path,true));open.dataset.outputAction='open';reveal.dataset.outputAction='reveal';item.append(open,reveal);el.append(item);}}log.append(el);}lastRows=signature;log.scrollTop=bottom||!previous?log.scrollHeight:previous;}
 async function refresh(force=false){if(readTask)return readTask;if(!active||mode!=='connected'||document.hidden||busy||(!force&&isBusy?.()))return false;const stamp=epoch,view=past;lastRead=Date.now();readTask=(async()=>{try{const r=await api.chat({action:'read',past:view});if(stamp!==epoch||mode!=='connected'||view!==past)return false;if(!r.ok){if(/kullanıcı değişti/i.test(r.error))clearOwner('Etkin Kullanıcı Değişti.');if(!/isteği sürüyor/i.test(r.error)){sayStatus(r.error);if(!owner)hint(r.error);}return false;}const d=r.data;if(typeof d?.owner!=='string'||!Array.isArray(d.rows))throw Error('Sohbet Yanıtı Geçersiz.');if(owner&&owner!==d.owner)clearOwner('Etkin Kullanıcı Değişti.');owner=d.owner;ownerName=d.name||'JARVIS';if(checking)sayStatus('Hazır.');checking=false;root.classList.remove('checking-owner');onOwner?.(owner);paintState();paintRows(d.rows,d.limited);return true;}catch(e){if(stamp===epoch)sayStatus(String(e.message||e));return false;}})();try{return await readTask;}finally{readTask=null;}}
 async function stopForeground(){
  if(!active||!owner||checking||stopping||mode!=='connected')return;
  const who=owner,stamp=epoch;stopping=true;paintState();
  try{const r=await api.chat({action:'send',owner:who,text:'dur'});
   if(stamp!==epoch||owner!==who||mode!=='connected')return;
   if(!r.ok||r.data?.owner!==who)throw Error(r.error||'Durdurma isteği doğrulanamadı.');
   sayStatus('Durdurma isteği motora iletildi.');
  }catch(e){if(stamp===epoch&&owner===who)sayStatus(String(e.message||e));}
  finally{stopping=false;paintState();void refresh();}
 }
 async function action(kind,text,fileIntent=null){if(busy||!owner||checking||mode!=='connected')return false;const who=owner,stamp=epoch;if(readTask)await readTask;if(busy||owner!==who||epoch!==stamp||checking||mode!=='connected')return false;const pollToken=kind==='file'?++filePoll:filePoll;busy=true;paintState();paintFiles();try{const r=kind==='upload'?await api.chatPick(who):kind==='file'?await api.request({...fileIntent,owner:who}):await api.chat({action:kind,owner:who,...(kind==='send'?{text}:{})});if(stamp!==epoch||mode!=='connected'||owner!==who)return false;if(!r.ok){if(/kullanıcı değişti/i.test(r.error))clearOwner('Etkin Kullanıcı Değişti.');sayStatus(r.error);return false;}if(r.data?.owner!==who){clearOwner('Etkin Kullanıcı Değişti.');return false;}if(kind==='upload'){mergeFiles(r.data.files);sayStatus(r.data.files?.length?'Dosyalar Eklendi.':'Dosya Seçilmedi.');}if(kind==='reset'){past=false;$('[data-chat=past][aria-pressed]').setAttribute('aria-pressed','false');hint('Yeni Sohbet Başladı.');sayStatus('Geçmiş Silinmedi.');}if(kind==='file'){if(typeof r.data.rid!=='string'||!/^[a-f0-9]{32}$/.test(r.data.rid)){sayStatus('Dosya isteği doğrulanamadı; tekrar göndermeden önce sohbeti kontrol et.');return false;}sayStatus('Dosya işlemi başlatıldı…');void pollFileResult(r.data.rid,who,stamp,pollToken);}if(kind==='send'||kind==='file'){input.placeholder=fileMode?'Dosyalarla Ne Yapmak İstersin?':'Jarvis’e yaz…';}if(kind==='send')sayStatus(r.data.queued?'Mesaj Motora İletildi.':'Komut Motor Tarafından İşlendi.');return true;}catch(e){if(stamp===epoch)sayStatus(String(e.message||e));return false;}finally{busy=false;paintState();paintFiles();void refresh();}}

 async function removeHistory(kind){
  if(!active||!past||!owner||checking||busy||historyConfirming||mode!=='connected')return;
  const who=owner,stamp=epoch,day=selectedDay,all=kind==='history-clear';let ownsBusy=false;
  if(!all&&!/^\d{4}-\d{2}-\d{2}$/.test(day))return;
  historyConfirming=true;paintState();
  try{
   const label=all?'bütün konuşma geçmişi':day+' tarihinin bütün konuşma kayıtları';
   if(!await window.JarvisDesign.confirm((ownerName||'Etkin Kullanıcı')+' için '+label+' kalıcı olarak silinsin mi? Bu işlem geri alınamaz.'))return;
   if(readTask)await readTask;
   if(stamp!==epoch||owner!==who||!active||!past||day!==selectedDay||mode!=='connected'||busy)return;
   busy=true;ownsBusy=true;paintState();
   const r=await api.chat({action:kind,owner:who,confirmed:true,...(!all?{day}:{})});
   if(stamp!==epoch||owner!==who||mode!=='connected'||!active)return;
   if(!r.ok){if(/kullanıcı değişti/i.test(r.error))clearOwner('Etkin Kullanıcı Değişti.');throw Error(r.error||'Geçmiş Silinemedi.');}
   if(r.data?.owner!==who){clearOwner('Etkin Kullanıcı Değişti.');return;}
   if(r.data.success!==true)throw Error(r.data.message||'Geçmiş Silinemedi.');
   selectedDay='';daySelect.value='';lastRows='';closePreview();sayStatus(all?'Tüm Konuşma Geçmişi Silindi.':'Seçili Günün Konuşmaları Silindi.');
  }catch(e){if(stamp===epoch)sayStatus(String(e.message||e));}
  finally{historyConfirming=false;if(ownsBusy)busy=false;paintState();if(stamp===epoch&&owner===who&&active&&mode==='connected')void refresh(true);}
 }
 daySelect.onchange=()=>{if(busy||checking||historyConfirming)return;selectedDay=daySelect.value;lastRows='';void refresh(true);};
 function setActive(value,tab=null){if(!value){if(historyConfirming)window.JarvisDesign.dismissDialog();closePreview();}const was=active;active=value;root.hidden=!value;root.querySelectorAll('[data-chat-tool]').forEach(b=>{b.setAttribute('aria-pressed',String(Number(b.dataset.chatTool)===tab));b.classList.toggle('active',Number(b.dataset.chatTool)===tab);});if(value&&!was){if(!owner)hint(mode==='connected'?'Sohbet Yükleniyor…':'JARVIS Motoru Bağlı Değil. Normal Başlatıcıdan Aç.');else if(mode==='connected'){checking=true;root.classList.add('checking-owner');sayStatus('Etkin Kullanıcı Doğrulanıyor…');}void refresh(true);}paintState();}
 function setState(info){if(!info)return;const before=mode;mode=info.mode;motorState=info.state;if(before==='connected'&&mode!=='connected')clearOwner('JARVIS Bağlantısı Kesildi.');if(mode==='connected'&&before!==mode){sayStatus('Bağlandı.');void refresh();}else if(mode!=='connected'&&!owner)hint('JARVIS Motoru Bağlı Değil. Normal Başlatıcıdan Aç.');paintState();}
 async function incoming(data){if(data?.attachment){const d=data.attachment;if(!owner||checking)await refresh(true);if(owner===d.owner){mergeFiles(d.files);sayStatus('Dosyalar Sohbete Eklendi.');input.focus();}else sayStatus('Ekler Alınamadı; Etkin Kullanıcı Doğrulanamadı.');}if(!data?.quick)return;const q=data.quick;if(q.action==='draft'||q.action==='pick'){if(q.text){if(input.value&&input.value!==q.text)setRecovery(q.text);else input.value=q.text;}if(q.action==='pick'){if(!owner||checking)await refresh(true);if(owner)await action('upload');else sayStatus('Dosya Eklemek İçin Motor Bağlantısı Gerekli.');}input.focus();return;}}
 root.addEventListener('click',async e=>{const button=e.target.closest('button');if(!button)return;if(button.dataset.chatTool!==undefined){closePreview();selectTool?.(Number(button.dataset.chatTool));return;}if(button.dataset.fileCommand){
  if(busy||checking||mode!=='connected')return;
  if(!attachments.some(f=>f.selected!==false)){sayStatus('Önce işleme dahil edilecek dosyaları seç.');return;}
  const command=button.dataset.fileCommand;input.value=fileCommands[command]||'';if(command==='dedupe')input.value+='tüm sütunlar';if(command==='group')input.value+='; toplam: ';input.focus();if(command==='group'){const at=fileCommands.group.length;input.setSelectionRange(at,at);}
  button.closest('details')?.removeAttribute('open');return;
 }const kind=button.dataset.chat;if(kind==='history-clear'||kind==='history-delete'){await removeHistory(kind);return;}if(kind==='study'){onStudyMode?.();return;}if(kind==='files'){closePreview();setFileMode(!fileMode);return;}if(kind==='past'){if(busy)return;if(historyConfirming)window.JarvisDesign.dismissDialog();past=!past;selectedDay='';historyTools.hidden=!past;root.classList.toggle('history-open',past);$('[data-chat=past][aria-pressed]').setAttribute('aria-pressed',String(past));hint('Sohbet Yükleniyor…');if(readTask)await readTask;await refresh(true);}else if(kind==='reset'){const who=owner,stamp=epoch;if(await window.JarvisDesign.confirm('Yeni Sohbet Başlasın Mı? Geçmiş Silinmez.')&&who===owner&&stamp===epoch&&active)await action('reset');}else if(kind==='stop')await stopForeground();else if(kind==='attach')await action('upload');else if(kind==='talk'){const r=await api.talk();sayStatus(r.ok?'Konuşma İsteği JARVIS’e İletildi.':r.error);}});
 const form=$('#conversation-form');form.addEventListener('submit',async e=>{e.preventDefault();if(busy)return;const draft=input.value,selected=attachments.filter(f=>f.selected!==false),text=draft.trim();if(!text&&!selected.length)return;const value=selected.length?selected.map(f=>'"'+f.path+'"').join(' ')+' '+(text||'dosyalarını kapsamlı analiz et'):text;if(value.length>12000){sayStatus('Mesaj Ve Eklerin Toplamı Çok Uzun.');return;}let intent;try{intent=selectedFileIntent(text,selected,fileCommands);}catch(err){const message=String(err.message||err);const sent=await action('send',value);if(sent&&input.value===draft)input.value='';sayStatus(sent?message+' Mesaj sohbete gönderildi.':message);return;}if(await action(intent?'file':'send',value,intent)){if(input.value===draft)input.value='';if(!fileMode)attachments=attachments.filter(x=>!selected.includes(x));paintFiles();}});
 input.addEventListener('keydown',e=>{if(e.key==='Enter'&&!e.shiftKey&&!e.isComposing){e.preventDefault();form.requestSubmit();}});
 setInterval(()=>{if(active&&!document.hidden&&mode==='connected'&&!busy&&!isBusy?.()&&Date.now()-lastRead>=(past||motorState==='idle'?3000:1500))void refresh();},750);
 hint('JARVIS Motoru Bağlı Değil.');paintState();return {setActive,setState,incoming,refresh,disconnect:()=>{mode='offline';clearOwner('JARVIS Bağlantısı Kesildi.');},observeOwner:who=>{if(owner&&who!==owner)clearOwner('Etkin Kullanıcı Değişti.');},get busy(){return busy||!!readTask;}};
}};
