// Optional browser regression: requires Playwright and a Chromium installation. No live model or messages are sent.
const {chromium}=require('playwright'),http=require('node:http'),fs=require('node:fs'),path=require('node:path'),assert=require('node:assert/strict');
const dir=path.resolve(process.env.JARVIS_DESKTOP_PREVIEW||path.join(__dirname,'../desktop/live3d')),out=path.resolve(process.env.JARVIS_DESKTOP_SCREENSHOTS||path.join(require('node:os').tmpdir(),'jarvis-design-smoke'));fs.mkdirSync(out,{recursive:true});
const errors=[];let count=0;
const mime={'.html':'text/html','.js':'application/javascript','.mjs':'application/javascript','.css':'text/css','.svg':'image/svg+xml','.ttf':'font/ttf','.png':'image/png','.glb':'model/gltf-binary'};
const server=http.createServer((req,res)=>{const f=path.resolve(dir,'.'+decodeURIComponent(req.url.split('?')[0]));if(!f.startsWith(dir+'/')||!fs.existsSync(f)||fs.statSync(f).isDirectory()){res.writeHead(404);return res.end();}res.setHeader('Content-Type',mime[path.extname(f)]||'application/octet-stream');fs.createReadStream(f).pipe(res);});
function init(){
 const cb={},owner='alice',good=result=>({ok:true,data:{owner,result}});
 const t=window.testUI={cb,calls:[],sent:[]};
 t.previewImage=()=>{const c=document.createElement('canvas');c.width=560;c.height=740;const x=c.getContext('2d');x.fillStyle='#f4f3ff';x.fillRect(0,0,560,740);x.fillStyle='#9c63e9';x.fillRect(40,42,70,8);x.fillStyle='#202642';x.font='bold 28px sans-serif';x.fillText('Araştırma Özeti',40,105);x.fillStyle='#6b7290';x.font='17px sans-serif';x.fillText('Örnek belge • Arayüz testi',40,139);x.fillStyle='#d4d8e8';for(let i=0;i<8;i++)x.fillRect(40,185+i*25,i%3===0?350:470,8);for(let i=0;i<4;i++){x.fillStyle=['#8460d8','#ab80ee','#39cbbb','#547adb'][i];x.fillRect(70+i*105,570-i*35,58,80+i*35);}x.fillStyle='#6b7290';x.font='15px sans-serif';x.fillText('Bu sayfa yalnızca test verisidir.',40,690);return c.toDataURL('image/png');};
 window.workspaceDemo={onState:fn=>cb.state=fn,onOpen:fn=>cb.open=fn,onDisconnect:fn=>cb.disconnect=fn,
  chat:async q=>{t.calls.push(q);if(q.action==='send')t.sent.push(q);return {ok:true,data:{owner,rows:[{role:'user',text:'Bu dosyayı inceleyelim.'},{role:'assistant',text:'Belgeyi birlikte inceleyebiliriz.'},{role:'assistant',text:'Uzun Yanıt. '.repeat(180)+'YANITIN SONU'}],queued:true}};},
  chatPick:async()=>({ok:true,data:{owner,files:[{name:'Araştırma Özeti.pdf',path:'C:\\Jarvis\\Araştırma Özeti.pdf'}]}}),
  request:async q=>{t.calls.push(q);return {ok:true,data:{owner,image:t.previewImage()}};},
  study:async q=>{t.calls.push(q);if(q.action==='read')return good({status:{mode:'teacher',modes:{teacher:'Öğretmen Modu'},docs:[{id:7,title:'Fizik • Dalgalar'}]},overview:{wrong:{active:[],due:[]},mock:{},courses:[],today:{}}});if(q.action==='preview')return good({image:t.previewImage(),image_id:'page-'+(q.page||1),page:q.page||1,pages:168});return good({text:'Dalga hızı, dalga boyu ile frekansın çarpımıdır.'});},
  daily:async q=>{t.calls.push(q);return good(q.action==='read'?{events:[],tasks:[],notes:[],contacts:{}}:q.action==='vision_read'?{mode:'off'}:{});},
  pick:async()=>({ok:true,cancelled:true}),talk:async()=>good({}),route:async()=>good({}),studyLink:async()=>good({})};
}
(async()=>{
 await new Promise(r=>server.listen(0,'127.0.0.1',r));const base='http://127.0.0.1:'+server.address().port;
 const browser=await chromium.launch({executablePath:process.env.CHROMIUM_PATH||'/usr/bin/chromium',headless:true,args:['--no-sandbox']});
 try{
 const ctx=await browser.newContext({viewport:{width:1280,height:840},locale:'tr-TR'});await ctx.addInitScript(init);
 const page=await ctx.newPage();page.on('pageerror',e=>errors.push(e.message));
 async function ok(test,label){assert(await test,label);count++;console.log('PASS',label);}
 async function open(route){await page.goto(base+route);await page.evaluate(()=>testUI.cb.state({mode:'connected',state:'idle'}));}
 async function pause(){await page.waitForTimeout(100);}
 await open('/workspace.html?view=study');await page.getByLabel('Kaynak',{exact:true}).selectOption('7');await page.locator('#study-img').waitFor();await pause();
 await ok(page.evaluate(()=>{const i=document.querySelector('#study-img').getBoundingClientRect(),d=document.querySelector('#doc').getBoundingClientRect();return i.height<=d.height&&i.width<=d.width&&i.top>=d.top&&i.bottom<=d.bottom;}),'portrait page fits completely');
 const original=await page.locator('.study-source').boundingBox();
 await ok(Promise.resolve(original.width>720),'source owns most of the wider workspace');
 await page.screenshot({path:path.join(out,'calisma-genis-okuma.png')});
 await page.evaluate(()=>window.keptImage=document.querySelector('#study-img'));
 const divider=page.getByRole('separator',{name:'Belge ve Anlatım Genişliği'});await divider.focus();await page.keyboard.press('ArrowRight');await pause();
 await ok(page.locator('.study-source').evaluate((e,w)=>e.getBoundingClientRect().width>w,original.width),'divider increases source width with keyboard');
 const b=await divider.boundingBox();await page.mouse.move(b.x+4,b.y+b.height/2);await page.mouse.down();await page.mouse.move(1030,b.y+b.height/2,{steps:6});await page.mouse.up();await pause();
 await ok(page.locator('.study-source').evaluate(e=>e.getBoundingClientRect().width>850),'divider drags without replacing the source');
 await page.getByLabel('Sayfa Görünümü').selectOption('width');await pause();
 await ok(page.locator('#doc').evaluate(e=>e.scrollHeight>e.clientHeight),'width fit permits readable vertical scrolling');
 await page.locator('#doc').evaluate(e=>e.scrollTop=130);await page.getByLabel('Yakınlaştır',{exact:true}).click();await pause();
 await ok(page.evaluate(()=>window.keptImage===document.querySelector('#study-img')),'zoom preserves the document DOM and selection surface');
 await ok(page.locator('#doc').evaluate(e=>e.scrollTop>130),'zoom retains reading position');
 await page.getByRole('button',{name:'Belgeyi Büyüt',exact:true}).click();await pause();
 await ok(page.locator('.study-coach').isHidden(),'document focus removes explanation panel');
 await ok(page.locator('.study-source').evaluate(e=>e.getBoundingClientRect().width>1200),'document focus uses full available width');
 await page.screenshot({path:path.join(out,'calisma-belge-odagi.png')});
 await page.getByRole('button',{name:'İki Alan',exact:true}).click();await pause();
 await ok(page.locator('.study-coach').isVisible(),'focus returns to explanation and document');

 await page.getByLabel('Sayfa Görünümü').selectOption('width');await pause();
 await page.locator('#doc').evaluate(e=>e.scrollTop=160);
 const selectedImage=await page.locator('#study-img').boundingBox();
 await page.mouse.move(selectedImage.x+80,Math.max(selectedImage.y+180,220));await page.mouse.down();await page.mouse.move(selectedImage.x+230,Math.max(selectedImage.y+280,320),{steps:4});await page.mouse.up();
 await page.locator('.study-region').waitFor();
 await page.getByLabel('Çalışma sorusu').fill('Seçtiğim kısmı açıkla.');await page.locator('#study-form').evaluate(e=>e.requestSubmit());await page.waitForFunction(()=>testUI.calls.some(q=>q.action==='ask'));
 await page.getByLabel('Çalışma sorusu').waitFor({state:'visible'});await pause();
 await ok(page.locator('#doc').evaluate(e=>e.scrollTop>=150),'explanation keeps the document reading position');
 await ok(page.locator('.study-region').count().then(n=>n===1),'explanation keeps the selected source region');
 await page.locator('.study-helpers>details>summary').click();await page.getByRole('button',{name:'Seçili Alanı Anlat',exact:true}).click();await pause();
 await ok(page.evaluate(()=>testUI.calls.some(q=>q.action==='ask'&&q.selection?.image_id==='page-1'&&q.selection.box.every(x=>x>=0&&x<=1))),'selection stays bound to the source with normalized coordinates');
 await page.getByLabel('Sonraki sayfa',{exact:true}).click();await page.waitForFunction(()=>document.querySelector('.docbar').textContent.includes('Sayfa 2 / 168'));
 await ok(page.evaluate(()=>testUI.calls.some(c=>c.action==='preview'&&c.page===2)),'page navigation still requests the selected document');
 for(const width of [740,1100,1280]){await page.setViewportSize({width,height:width===740?520:840});await pause();await ok(page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),'study fits viewport '+width);await ok(page.locator('#study-form').evaluate(e=>e.getBoundingClientRect().bottom<=innerHeight),'study composer stays accessible '+width);}
 await open('/workspace.html?view=chat');await page.locator('.conversation-message.assistant').first().waitFor();
 await ok(page.locator('#conversation-log').innerText().then(t=>t.includes('YANITIN SONU')),'long responses remain readable in full');
 await page.locator('[data-chat=attach]').click();await page.getByRole('button',{name:'Araştırma Özeti.pdf',exact:true}).click();await page.locator('.attachment-preview img').waitFor();await pause();
 await ok(page.locator('.attachment-preview').evaluate(e=>e.getBoundingClientRect().width>550),'chat preview opens as a large reading pane');
 await ok(page.locator('.preview-content').evaluate(e=>e.querySelector('img').getBoundingClientRect().height<=e.clientHeight),'chat document page fits completely');
 await page.screenshot({path:path.join(out,'sohbet-belge-yan-yana.png')});
 const chatDivider=page.getByRole('separator',{name:'Sohbet ve Belge Genişliği'});await chatDivider.focus();await page.keyboard.press('ArrowLeft');await pause();
 await page.getByRole('button',{name:'Belgeyi Büyüt',exact:true}).click();await pause();
 await ok(page.locator('#chat-pane').isHidden(),'chat document focus hides conversation temporarily');
 await page.getByRole('button',{name:'Sohbetle Birlikte',exact:true}).click();await pause();
 await page.getByLabel('Mesaj',{exact:true}).fill('Bu belgedeki önemli noktaları açıkla.');await page.locator('#conversation-form').evaluate(e=>e.requestSubmit());await page.waitForFunction(()=>testUI.sent.length===1);
 await ok(page.locator('.attachment-preview').isVisible(),'asking about the document keeps its reading pane open');
 await page.getByRole('button',{name:'Kapat',exact:true}).click();await ok(page.locator('.file-toolbar').isVisible(),'closing preview restores full file desk');
 await page.locator('[data-chat-tool="5"]').click();await page.locator('#workbench.with-tool #app').waitFor();await page.getByRole('button',{name:'Araştırma Özeti.pdf',exact:true}).click();await page.locator('.attachment-preview img').waitFor();await ok(page.locator('#app').isHidden(),'file preview temporarily replaces context tool');await page.getByRole('button',{name:'Kapat',exact:true}).click();await ok(page.locator('#app').isVisible(),'closing file preview restores the context tool');
 assert.deepEqual(errors,[]);console.log('CHECKS',count);
 }finally{await browser.close();server.close();}
})().catch(e=>{console.error(e);server.close();process.exitCode=1;});
