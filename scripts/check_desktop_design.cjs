// Optional browser regression: requires Playwright and a Chromium installation. No live model or messages are sent.
const {chromium}=require('playwright'),http=require('node:http'),fs=require('node:fs'),path=require('node:path'),assert=require('node:assert/strict');
const dir=path.resolve(process.env.JARVIS_DESKTOP_PREVIEW||path.join(__dirname,'../desktop/live3d')),out=path.resolve(process.env.JARVIS_DESKTOP_SCREENSHOTS||path.join(require('node:os').tmpdir(),'jarvis-design-smoke'));fs.mkdirSync(out,{recursive:true});
const errors=[];let count=0;
const mime={'.html':'text/html','.js':'application/javascript','.mjs':'application/javascript','.css':'text/css','.svg':'image/svg+xml','.ttf':'font/ttf','.png':'image/png','.glb':'model/gltf-binary'};
const server=http.createServer((req,res)=>{const f=path.resolve(dir,'.'+decodeURIComponent(req.url.split('?')[0]));if(!f.startsWith(dir+'/')||!fs.existsSync(f)||fs.statSync(f).isDirectory()){res.writeHead(404);return res.end();}res.setHeader('Content-Type',mime[path.extname(f)]||'application/octet-stream');fs.createReadStream(f).pipe(res);});
function init(){
 const cb={};window.testUI={cb,calls:[],owner:'alice',sent:[],delayPreview:false,releasePreview:null};const t=window.testUI,good=data=>({ok:true,data});const on=k=>fn=>{cb[k]=fn;};
 t.previewImage=()=>{const c=document.createElement('canvas');c.width=560;c.height=740;const x=c.getContext('2d');x.fillStyle='#f4f3ff';x.fillRect(0,0,560,740);x.fillStyle='#9c63e9';x.fillRect(40,42,70,8);x.fillStyle='#202642';x.font='bold 28px sans-serif';x.fillText('Araştırma Özeti',40,105);x.fillStyle='#6b7290';x.font='17px sans-serif';x.fillText('Örnek belge • Arayüz testi',40,139);x.fillStyle='#d4d8e8';for(let i=0;i<8;i++)x.fillRect(40,185+i*25,i%3===0?350:470,8);for(let i=0;i<4;i++){x.fillStyle=['#8460d8','#ab80ee','#39cbbb','#547adb'][i];x.fillRect(70+i*105,570-i*35,58,80+i*35);}x.fillStyle='#6b7290';x.font='15px sans-serif';x.fillText('Bu sayfa yalnızca test verisidir.',40,690);return c.toDataURL('image/png');};
 const rows=[{role:'user',ts:'2026-12-02T09:15:00',text:'"C:\\Jarvis\\Araştırma Özeti.pdf" Bu dosyayı özetle.'},{role:'assistant',ts:'2026-12-02T09:15:02',text:'Belge üç ana noktayı ele alıyor:\n• Kullanıcının işini kolaylaştırmak\n• Kaynakları birlikte incelemek\n• Ekip görevlerini tek yerden takip etmek'}];
 const today=new Date().toLocaleDateString('sv-SE');
 const daily={events:[{id:1,title:'Ekip Toplantısı',when:today+' 11:00'},{id:2,title:'Tasarım Değerlendirmesi',when:today+' 14:00'}],tasks:[{id:3,text:'Sunum notlarını düzenle',done:false},{id:4,text:'Çalışma kaynağını ekle',done:false}],notes:[{id:5,title:'Proje Notu',text:'Örnek kullanıcı arayüzü verisi',ts:today}],contacts:{Deneme:'905000000000'}};
 const study={mode:'teacher',modes:{teacher:'Öğretmen Modu',math:'Matematik Modu'},docs:[{id:7,title:'Fizik • Dalgalar'}]};
 const phone={owner:t.owner,name:'Arayüz Testi',scope:'secure',running:true,connected:true,https:{active:true},tailscale:{state:'running'},camera_ready:true,web_ready:true};
 window.workspaceDemo={onState:on('state'),onOpen:on('open'),onDisconnect:on('disconnect'),
 chat:async q=>{t.calls.push(q);if(q.action==='read')return good({owner:t.owner,name:'Arayüz Testi',rows});if(q.action==='send')t.sent.push(q);return good({owner:t.owner,queued:true});},
 chatPick:async()=>good({owner:t.owner,files:[{name:'Araştırma Özeti.pdf',path:'C:\\Jarvis\\Araştırma Özeti.pdf'}]}),
 request:async q=>{t.calls.push(q);if(t.delayPreview)await new Promise(r=>t.releasePreview=r);return good({owner:t.owner,image:t.previewImage()});},
 study:async q=>{t.calls.push(q);if(q.action==='read')return good({owner:t.owner,result:{status:study,overview:{wrong:{active:[],due:[]},mock:{},courses:[],today:{readiness:0}}}});if(q.action==='quiz')return good({owner:t.owner,result:{id:'q1',attempt_id:'a1',course:'Matematik',topic:'Yüzdeler',text:'800 TL olan bir ürüne %15 indirim uygulanıyor. İndirimli fiyat kaç TL olur?',options:{A:'640 TL',B:'680 TL',C:'720 TL',D:'785 TL'}}});if(q.action==='answer')return good({owner:t.owner,result:{answer:'B',correct:q.choice==='B'}});if(q.action==='ask'&&q.question.startsWith('Cevabı vermeden'))return good({owner:t.owner,result:{text:'Önce 800 TL’nin %10’unu bul. Bu miktarın yarısı da %5’lik indirimi verir.'}});if(q.action==='preview')return good({owner:t.owner,result:{page:1,pages:3,text:'Soru 3\nBir dalganın hızı, dalga boyu ve frekansı arasındaki ilişki nedir?\nA) v = f / λ\nB) v = λ / f\nC) v = λ · f'}});return good({owner:t.owner,result:{text:'Dalga hızı, dalga boyu ile frekansın çarpımıdır:\nv = λ · f\nÖnce dalga boyunu, sonra frekansı belirleyelim.'}});},
 daily:async q=>{t.calls.push(q);if(q.action==='read')return good({owner:t.owner,name:'Arayüz Testi',result:daily});if(q.action==='vision_read'||q.action==='vision_preview')return good({owner:t.owner,result:{mode:'off'}});return good({owner:t.owner,result:{queued:true}});},
 pick:async()=>({ok:true,cancelled:true}),talk:async()=>good({}),route:async()=>good({}),studyLink:async()=>good({})};
 window.jarvisSettings={onConnected:on('settingsConnected'),onDisconnected:on('settingsDisconnected'),local:async()=>good({connected:false,size:.7,top:true}),request:async()=>({ok:false,error:'Arayüz testi; motor bağlantısı yok.'})};
 window.jarvisPhone={onDisconnected:on('phoneDisconnected'),request:async q=>{t.calls.push(q);return good(q.action==='read'?phone:{...phone,ntfy_on:true});}};
 window.jarvisOffice={onDisconnected:on('officeDisconnected'),request:async()=>({ok:false,error:'Arayüz testi; motor bağlantısı yok.'}),map:()=>{},download:async()=>({ok:false})};
}
(async()=>{
 await new Promise(r=>server.listen(0,'127.0.0.1',r));const base='http://127.0.0.1:'+server.address().port;
 const browser=await chromium.launch({...(process.env.CHROMIUM_PATH?{executablePath:process.env.CHROMIUM_PATH}:{}),headless:true,args:['--no-sandbox','--use-angle=swiftshader','--enable-unsafe-swiftshader']});
 try{const ctx=await browser.newContext({viewport:{width:1100,height:760},locale:'tr-TR',timezoneId:'Europe/Istanbul'});await ctx.addInitScript(init);const page=await ctx.newPage();page.on('pageerror',e=>errors.push(e.message));
 async function ok(test,label){assert(await test,label);count++;console.log('PASS',label);}
 async function open(route){await page.goto(base+route);await page.evaluate(()=>testUI.cb.state?.({mode:'connected',state:'idle'}));await page.waitForTimeout(130);}
 async function shot(name){await page.screenshot({path:path.join(out,name+'.png')});}
 await open('/workspace.html?view=chat');await page.locator('.conversation-message.assistant').waitFor();
 await ok(page.locator('.conversation-message.assistant p').evaluate(e=>getComputedStyle(e).textTransform==='none'),'conversation content is not title-cased');await ok(page.locator('[data-view=files]').count().then(n=>n===0),'no separate filesystem navigation');
 const second=await ctx.newPage();await second.goto(base+'/settings.html');
 for(const palette of ['ocean','violet','ember','forest','indigo']){await page.evaluate(x=>JarvisDesign.choose(x),palette);await second.waitForFunction(x=>document.documentElement.dataset.palette===x,palette);await ok(second.evaluate(x=>JarvisDesign.read()===x,palette),'palette '+palette+' syncs across windows');}
 await page.reload();await ok(page.evaluate(()=>document.documentElement.dataset.palette==='indigo'),'palette survives reload');await page.evaluate(()=>testUI.cb.state({mode:'connected',state:'idle'}));
 await page.evaluate(()=>JarvisDesign.choose('ocean'));await page.locator('[data-chat=attach]').click();await page.getByRole('button',{name:'Özetle',exact:true}).click();await ok(page.locator('#conversation-input').inputValue().then(x=>x==='Ekli dosyaları özetle.'),'attachment action prepares a draft');await ok(page.evaluate(()=>testUI.sent.length===0),'attachment action never sends without user submit');
 await page.getByRole('button',{name:'Araştırma Özeti.pdf',exact:true}).click();await page.locator('.attachment-preview img').waitFor();await ok(page.locator('.attachment-preview').isVisible(),'owner-bound file preview opens on demand');await shot('14-sohbet-ekler-ornek-veri');
 await page.getByRole('button',{name:'Kapat',exact:true}).click();await page.getByRole('button',{name:'Çalış',exact:true}).click();await page.locator('.study-mode').waitFor();await page.waitForTimeout(300);
 await ok(page.locator('#app.study>.study-sheet').count().then(n=>n===1),'study uses a single reading surface');await ok(page.locator('#app.study>.nav').count().then(n=>n===0),'study has no permanent eight-tab sidebar');await ok(page.evaluate(()=>testUI.calls.some(x=>x.action==='add'&&x.path.endsWith('pdf'))),'chat attachment imports into existing study owner');await page.locator('#question').fill('Bu soruyu açıkla');await page.locator('#study-form').evaluate(f=>f.requestSubmit());await page.waitForTimeout(200);await ok(page.locator('.answer').innerText().then(x=>x.includes('Dalga hızı')),'study answer uses the existing API');await shot('15-calisma-ornek-veri');
 await page.getByRole('button',{name:'Geçmiş ve İlerleme',exact:true}).count().then(async()=>{await page.locator('.study-shortcuts summary').click();});await page.locator('[data-section="2"]').click();await ok(page.locator('.study-sheet h2').innerText().then(t=>t==='Yanlışlarım'),'wrong-answer history remains reachable');
 await page.locator('[data-section="1"]').click();
 await page.locator('[data-sa=quiz]').click();
 const check=page.locator('[data-sa=quiz-answer]');
 await ok(check.isDisabled(),'answer requires an explicit choice');
 await page.locator('[data-sa=quiz-hint]').click();
 await page.getByText(/Önce 800 TL/).waitFor();
 await page.locator('input[name=quiz-choice][value=B]').check();
 await shot('04-soru-coz');
 await check.click();
 await ok(page.locator('.quiz-card [role=status]').innerText().then(text=>text.includes('Doğru.')),'selected answer checked by question and attempt');
 await page.locator('[data-section="3"]').click();
 await ok(page.locator('[data-sa=mock-start]').count().then(n=>n===3),'mock exam entry reachable');
 await open('/workspace.html?view=daily');await ok(page.locator('.daily-grid').innerText().then(t=>t.includes('Ekip Toplantısı')&&t.includes('Sunum notlarını')),'agenda and tasks appear together');await shot('05-gunluk');await page.locator('.daily-create>summary').click();await page.locator('#daily-create-kind').selectOption('task');await page.locator('#daily-task').fill('Yeni test görevi');await page.getByRole('button',{name:'Görev Ekle',exact:true}).click();await page.waitForTimeout(100);await ok(page.evaluate(()=>testUI.calls.some(x=>x.action==='task_add'&&x.text==='Yeni test görevi')),'single Add form uses existing task owner');await shot('16-gunluk-ornek-veri');
 await open('/workspace.html?view=chat');await page.getByRole('button',{name:'Ekran / PC',exact:true}).click();await page.waitForTimeout(150);const widths=await page.evaluate(()=>[document.querySelector('#chat-pane').getBoundingClientRect().width,document.querySelector('#app').getBoundingClientRect().width]);await ok(Promise.resolve(widths[0]>widths[1]*1.5),'context drawer leaves majority of space for conversation');await page.getByRole('button',{name:/^Paylaşımı kapat$/i}).waitFor();await shot('07-ekran-pc');await page.locator('[data-close-tool]').click();await ok(page.locator('#app').isHidden(),'context drawer closes with one action');
 await page.locator('[data-chat-tool="3"]').click();await page.locator('#daily-recipient').selectOption('Deneme');await page.locator('#daily-message').fill('Toplantı notlarını paylaşabilir misin?');await shot('08-mesajlar');await page.locator('[data-close-tool]').click();
 await page.locator('[data-chat=attach]').click();await page.evaluate(()=>testUI.delayPreview=true);await page.getByRole('button',{name:'Araştırma Özeti.pdf',exact:true}).click();await page.waitForTimeout(80);await page.evaluate(()=>{testUI.cb.disconnect();testUI.owner='bob';testUI.releasePreview?.();});await page.waitForTimeout(100);await ok(page.locator('.attachment-preview').count().then(n=>n===0),'disconnect discards late preview');await ok(page.locator('#conversation-files').isHidden(),'disconnect clears previous owner attachments');
 for(const size of [740,1100]){await page.setViewportSize({width:size,height:760});await open('/workspace.html?view=study');await ok(page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),'study fits width '+size);}
 await page.setViewportSize({width:1100,height:760});await open('/settings.html');await page.getByRole('button',{name:/^Ses ve Görünüm$/i}).click();await ok(page.locator('#content .palette-options button').count().then(n=>n===5),'five palette choices in settings');await shot('17-ayarlar-renkler');
 await open('/phone.html');await ok(page.locator('.phone-advanced').isVisible(),'technical phone settings are a disclosure');await ok(page.locator('.phone-advanced').evaluate(x=>!x.open),'phone advanced settings collapsed by default');await ok(page.locator('.pair h2').innerText().then(t=>t==='Telefonu Bağla'),'pairing is the primary phone card');await shot('18-telefon-ornek-veri');
 await open('/workspace.html?view=chat');
 await page.locator('[data-chat=attach]').click();
 await page.evaluate(()=>testUI.cb.open({kind:'chat',attachment:{owner:testUI.owner,files:[{name:'Şubat.xlsx',path:'C:\\Jarvis\\Şubat.xlsx'},{name:'Mart.xlsx',path:'C:\\Jarvis\\Mart.xlsx'}]}}));
 await page.getByRole('button',{name:'Şubat.xlsx',exact:true}).waitFor();
 await ok(page.locator('#conversation-files input[type=checkbox]').count().then(n=>n===3),'file desk keeps multiple attachments in one owner');
 await page.locator('[data-file-command=compare]').click();
 await ok(page.locator('#conversation-input').inputValue().then(x=>x.includes('karşılaştır')),'file operation prepares an editable draft');
 await ok(page.evaluate(()=>testUI.sent.length===0),'file operation waits for explicit submit');
 await page.getByLabel('Mart.xlsx dosyasını işleme dahil et').uncheck();
 await page.locator('#conversation-form').evaluate(f=>f.requestSubmit());
 await page.waitForFunction(()=>testUI.sent.length===1);
 await ok(page.evaluate(()=>testUI.sent[0].text.includes('Şubat.xlsx')&&!testUI.sent[0].text.includes('Mart.xlsx')),'unselected attachment is excluded from the engine command');
 await ok(page.locator('#conversation-files input[type=checkbox]').count().then(n=>n===3),'file desk retains files for a follow-up command');
 await ok(page.locator('#conversation-files').evaluate(e=>Array.from(e.querySelectorAll('.attachment-chip')).every(c=>c.getBoundingClientRect().right<=e.getBoundingClientRect().right)),'file cards stay within the vertical rail');
 await shot('19-dosya-masasi');
 for(const size of [740,1360]){await page.setViewportSize({width:size,height:850});await ok(page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),'file desk fits width '+size);}
 await page.setViewportSize({width:1100,height:760});
 await open('/office/index.html');await ok(page.locator('.office-tabs>button:not([data-tab=new])').count().then(n=>n===3),'office has three main tabs');await ok(page.locator('#tab-activity #activity').count().then(n=>n===1),'live activity retained in History');await ok(page.locator('#edit').textContent().then(t=>t==='Yetenekler ve Ayarlar'),'per-expert settings remain available');await ok(page.locator('#edit').evaluate(e=>getComputedStyle(e).textTransform==='capitalize'),'office controls use requested title case');await ok(page.locator('.brand').evaluate(e=>getComputedStyle(e).fontFamily.includes('Segoe UI')),'office heading font matches the shared UI');
 await page.locator('#scene-open').click();await page.locator('#office[data-ready=true]').waitFor({timeout:90000});await page.locator('#pause').click();await shot('06-ekip');
 await ok(Promise.resolve(errors.length===0),'no browser JavaScript errors: '+errors.join('; '));
 fs.writeFileSync(path.join(out,'browser-results.json'),JSON.stringify({passed:count,errors},null,2));console.log('ALL PASS',count);
 }finally{await browser.close();server.close();}
})().catch(e=>{console.error(e);server.close();process.exitCode=1;});
