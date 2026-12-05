// Real production DOM; transport/provider responses are controlled fixtures.
// This is not physical Windows or live-model acceptance.
const {chromium}=require('playwright'),http=require('node:http'),fs=require('node:fs'),path=require('node:path'),assert=require('node:assert/strict');
const dir=path.resolve(__dirname,'../desktop/live3d'),out=process.env.JARVIS_DESKTOP_SCREENSHOTS||'/tmp/jarvis-study-review';fs.mkdirSync(out,{recursive:true});
const server=http.createServer((req,res)=>{const f=path.resolve(dir,'.'+decodeURIComponent(req.url.split('?')[0]));if(!f.startsWith(dir+'/')||!fs.existsSync(f)||fs.statSync(f).isDirectory()){res.writeHead(404);return res.end();}res.setHeader('Content-Type',({'.html':'text/html','.js':'text/javascript','.css':'text/css','.svg':'image/svg+xml','.ttf':'font/ttf'})[path.extname(f)]||'application/octet-stream');fs.createReadStream(f).pipe(res);});
function init(){
 const cb={},t=window.testUI={cb,calls:[],sent:[],mode:'teacher',revision:0,hocaVersion:0,failMath:false,owner:'alice'};
 const good=result=>({ok:true,data:{owner:t.owner,result}});
 const canvas=document.createElement('canvas');canvas.width=800;canvas.height=1100;const x=canvas.getContext('2d');x.fillStyle='white';x.fillRect(0,0,800,1100);x.fillStyle='#163b55';x.font='32px sans-serif';x.fillText('Hücre Bölünmesi',40,80);x.font='20px sans-serif';for(let i=0;i<26;i++)x.fillText('Örnek kaynak metni ve açıklaması. '+i,40,145+i*32);t.image=canvas.toDataURL();
 const preview=page=>({image:t.image,image_id:'page-'+(page||1),source_page:true,page:page||1,pages:12,name:'Biyoloji.pdf'});
 window.workspaceDemo={onState:f=>cb.state=f,onOpen:f=>cb.open=f,onDisconnect:f=>cb.disconnect=f,present(){},
  chat:async q=>{t.calls.push(q);if(q.action==='send')t.sent.push(q.text);return {ok:true,data:{owner:t.owner,rows:[],queued:true}};},
  chatPick:async()=>({ok:true,data:{owner:t.owner,files:[{name:'Biyoloji.pdf',path:'C:\\Jarvis\\Biyoloji.pdf'}]}}),
  request:async()=>({ok:true,data:{owner:t.owner,image:t.image}}),pick:async()=>({ok:true,data:{files:[{path:'C:\\Jarvis\\math.png',name:'math.png'}]}}),
  studyLink:async url=>{t.calls.push({action:'link',url});return {ok:true};},
  study:async q=>{t.calls.push(q);if(q.action==='read'){if(t.holdRead)await new Promise(r=>t.releaseRead=r);return good({status:{mode:t.mode,modes:{teacher:'Öğretmen Modu',source:'Kaynaktan Çalış',math:'Matematik Modu'},docs:[{id:7,title:'Biyoloji.pdf'}],math_attachment:t.revision?'math.png':'',math_revision:t.revision},overview:{hoca:{enabled:true,courses:[],lesson:{topic:'Hücre',step:1,total:3,text:('Uzun anlatım. '.repeat(600))+t.hocaVersion,question:'Bir hücre kaç hücre olur?'}},wrong:{active:[],due:[]},mock:{},courses:[],today:{},plan:{cfg:{minutes:60,time:'20:00',days:[0,1]},days:[]}}});}
   if(q.action==='mode'){t.mode=q.mode;return good({});}if(q.action==='preview'||q.action==='math_preview')return good(preview(q.page));
   if(q.action==='math_attach'){t.revision++;return good({name:'math.png',revision:t.revision});}if(q.action==='math_clear'){t.revision=0;return good(true);}if(q.action==='math'&&t.failMath)return {ok:false,error:'Uygun görsel sağlayıcı yok. Kaynak korundu.'};
   if(q.action==='add')return good({doc_id:7});if(q.action==='ask'||q.action==='math')return good({text:'Kaynağa bağlı açıklama.',topic:'Hücre'});
   if(q.action==='media')return good({images:[],videos:[{id:'abcdefghijk',title:'Hücre Videosu',url:'https://www.youtube.com/watch?v=abcdefghijk'}]});return good({});},
  daily:async()=>good({}),talk:async()=>({ok:true}),route:async()=>({ok:true})};
}
(async()=>{await new Promise(r=>server.listen(0,'127.0.0.1',r));const base='http://127.0.0.1:'+server.address().port;const browser=await chromium.launch({executablePath:process.env.CHROMIUM_PATH||'/usr/bin/chromium',headless:true,args:['--no-sandbox']});let checks=0;const errors=[];
try{const context=await browser.newContext({viewport:{width:1280,height:840}});await context.addInitScript(init);const page=await context.newPage();page.on('pageerror',e=>errors.push(e.message));const ok=async(value,label)=>{assert(await value,label);checks++;console.log('PASS',label);};
await page.goto(base+'/workspace.html?view=study');await page.evaluate(()=>testUI.cb.state({mode:'connected',state:'idle',owner:'alice'}));await page.locator('#mode').waitFor();
await page.locator('.study-history>summary').click();await page.locator('[data-section="7"]').click();await page.locator('#hoca-topic').waitFor();
await page.locator('.section-body').evaluate(e=>{e.scrollTop=360;window.oldSection=e;});await page.waitForTimeout(3200);
await ok(page.locator('.section-body').evaluate(e=>e===window.oldSection&&e.scrollTop>=350),'unchanged Hoca polling retains the actual DOM and reading position');
await page.locator('#hoca-topic').fill('Mitoz');await page.locator('#hoca-topic').focus();await page.evaluate(()=>{testUI.hocaVersion++;document.querySelector('.section-body').scrollTop=240;});await page.waitForTimeout(3200);
await ok(page.locator('#hoca-topic').inputValue().then(v=>v==='Mitoz'),'changed Hoca polling preserves draft');
await ok(page.locator('#hoca-topic').evaluate(e=>document.activeElement===e),'changed Hoca polling preserves keyboard focus');
await ok(page.locator('.section-body').evaluate(e=>e.scrollTop>=230),'changed Hoca polling preserves scroll');
// A real view round trip must preserve the pending draft and reading place.
await page.locator('[data-view=chat]').first().evaluate(e=>e.click());await page.getByLabel('Mesaj',{exact:true}).waitFor();
await page.getByLabel('Mesaj',{exact:true}).fill('Bugünkü hava durumunu araştır.');await page.locator('#conversation-form').evaluate(e=>e.requestSubmit());await page.waitForFunction(()=>testUI.sent.length===1);
await page.locator('[data-view=study]').first().evaluate(e=>e.click());await page.locator('#hoca-topic').waitFor();
await ok(page.locator('#hoca-topic').inputValue().then(v=>v==='Mitoz'),'independent research round trip preserves Hoca form draft');
await ok(page.locator('.section-body').evaluate(e=>e.scrollTop>=230),'independent research round trip restores Hoca reading place');
await page.locator('[data-section="0"]').click();await page.getByLabel('Kaynak',{exact:true}).selectOption('7');await page.locator('#study-img').waitFor();
const image=await page.locator('#study-img').boundingBox();await page.mouse.move(image.x+30,image.y+40);await page.mouse.down();await page.mouse.move(image.x+160,image.y+170,{steps:5});
await ok(page.locator('.study-region').evaluate(e=>e.getBoundingClientRect().width>80),'selection is visible before releasing the pointer');await page.mouse.up();
await ok(page.getByRole('button',{name:'Seçimi Temizle',exact:true}).isVisible(),'clear selection is directly visible');await page.keyboard.press('Escape');await ok(page.locator('.study-region').count().then(n=>n===0),'Escape clears region');
await page.getByLabel('Çalışma sorusu').fill('Anlat');await page.locator('#study-form').evaluate(e=>e.requestSubmit());await page.waitForFunction(()=>testUI.calls.some(c=>c.action==='ask'));
await page.locator('.study-helpers>details>summary').click();await page.getByRole('button',{name:'Anlatmaya Devam Et',exact:true}).click();await page.waitForTimeout(100);
await ok(page.evaluate(()=>testUI.calls.filter(c=>c.action==='ask').at(-1).selection.page===1),'continue retains current page');await page.getByRole('button',{name:'Sonraki Sayfayı Anlat',exact:true}).click();await page.waitForTimeout(100);
await ok(page.evaluate(()=>testUI.calls.filter(c=>c.action==='ask').at(-1).selection.page===2),'next-page action advances explicitly');
await page.locator('[data-sa=zoom-in]').click();await page.waitForTimeout(100);
const scaleBefore=await page.locator('#study-img').evaluate(e=>e.getBoundingClientRect().width);
await page.locator('.docscroll').evaluate(e=>e.scrollTop=180);const scrollBefore=await page.locator('.docscroll').evaluate(e=>e.scrollTop);assert(scrollBefore>100);
await page.locator('[data-view=chat]').first().evaluate(e=>e.click());await page.getByLabel('Mesaj',{exact:true}).waitFor();
await page.locator('[data-view=study]').first().evaluate(e=>e.click());await page.locator('#study-img').waitFor();await page.waitForTimeout(150);
await ok(page.evaluate(()=>testUI.calls.filter(c=>c.action==='preview').at(-1).page===2),'return from chat preserves PDF page');
await ok(page.locator('#study-img').evaluate((e,width)=>Math.abs(e.getBoundingClientRect().width-width)<2,scaleBefore),'return and preview refresh preserve PDF zoom');
await ok(page.locator('.docscroll').evaluate((e,top)=>Math.abs(e.scrollTop-top)<3,scrollBefore),'return and preview refresh preserve PDF reading offset');
await page.getByRole('button',{name:'Yeni Soru',exact:true}).click();await page.waitForTimeout(100);await ok(page.getByLabel('Kaynak',{exact:true}).inputValue().then(v=>v==='0'),'new question resets source without requiring text');
await page.getByLabel('Çalışma sorusu').fill('Hücre');await page.locator('#study-form').evaluate(e=>e.requestSubmit());await page.waitForTimeout(100);if(!await page.locator('.study-helpers>details').evaluate(e=>e.open))await page.locator('.study-helpers>details>summary').click();await page.getByRole('button',{name:'Görsel ve Video Kaynakları',exact:true}).click();await page.waitForTimeout(100);
await ok(page.locator('.study-source .study-video-row').isVisible(),'media occupies left source pane');
await page.evaluate(()=>{testUI.holdRead=true;window.dispatchEvent(new Event('focus'));});await page.waitForFunction(()=>!!testUI.releaseRead);await page.getByRole('button',{name:'YouTube’da aç',exact:true}).click();
await ok(page.evaluate(()=>testUI.calls.some(c=>c.action==='link')),'first link click survives concurrent study refresh');await page.evaluate(()=>{testUI.holdRead=false;testUI.releaseRead();});await page.waitForTimeout(100);
await page.evaluate(()=>{window.YT={Player:function(slot,options){this.destroy=()=>{};queueMicrotask(()=>options.events.onError({data:150}));}};});await page.getByRole('button',{name:'Burada oynat',exact:true}).click();
await ok(page.locator('#study-video-player').innerText().then(v=>v.includes('izin vermiyor')),'provider embed denial displays external fallback');
await page.screenshot({path:path.join(out,'calisma-kaynak-ve-medya.png')});
await page.getByLabel('Çalışma Türü',{exact:true}).selectOption('math');await page.waitForTimeout(100);await page.evaluate(()=>testUI.failMath=true);await page.locator('.study-mode [data-sa=math-add]').click();await page.waitForTimeout(150);
await ok(page.locator('#study-img').isVisible(),'math source survives failed initial model analysis');await ok(page.locator('.answer').innerText().then(v=>v.includes('sağlayıcı')),'math analysis failure is visible');await page.getByRole('button',{name:'Yeni Soru',exact:true}).click();await page.waitForTimeout(100);
await ok(page.evaluate(()=>testUI.revision===0),'new math question clears backend attachment');
// Returning from study must not silently prefix the old file to unrelated chat.
await page.goto(base+'/workspace.html?view=chat');await page.evaluate(()=>testUI.cb.state({mode:'connected',state:'idle',owner:'alice'}));await page.locator('[data-chat=attach]').click();await page.getByRole('button',{name:'Çalış',exact:true}).click();await page.locator('[data-view=chat]').first().evaluate(e=>e.click());await page.waitForTimeout(100);await page.getByLabel('Mesaj',{exact:true}).fill('Güncel deprem bilgisini araştır.');await page.locator('#conversation-form').evaluate(e=>e.requestSubmit());await page.waitForFunction(()=>testUI.sent.length===1);
await ok(page.evaluate(()=>testUI.sent[0]==='Güncel deprem bilgisini araştır.'),'independent research reaches chat without old study file prefix');await ok(page.locator('.attachment-chip').count().then(n=>n===1),'study transfer preserves available file');
await page.locator('[data-view=study]').first().evaluate(e=>e.click());await page.getByLabel('Çalışma Türü',{exact:true}).waitFor();await page.locator('[data-section="7"]').evaluate(e=>e.click());await page.locator('#hoca-topic').fill('Private Alice draft');
await page.locator('[data-view=chat]').first().evaluate(e=>e.click());await page.evaluate(()=>{testUI.owner='bob';testUI.cb.state({mode:'connected',state:'idle',owner:'bob'});});
await page.locator('[data-view=study]').first().evaluate(e=>e.click());await page.locator('#hoca-topic').waitFor();
await ok(page.locator('#hoca-topic').inputValue().then(v=>v===''),'profile change cannot restore the previous owner Hoca draft');
assert.deepEqual(errors,[]);console.log('CHECKS',checks);
}finally{await browser.close();server.close();}})().catch(e=>{console.error(e);server.close();process.exitCode=1;});
