const {app,BrowserWindow,Menu,ipcMain,protocol,screen,dialog,shell}=require('electron');
const path=require('node:path');const fs=require('node:fs/promises');
protocol.registerSchemesAsPrivileged([{scheme:'jarvisdemo',privileges:{standard:true,secure:true,supportFetchAPI:true,corsEnabled:true}}]);
const {attachParent,connectParent}=require('./parent-state.cjs');
const {createOfficeRPC}=require('./office-rpc.cjs');
const managed=process.argv.includes('--jarvis-parent');
const {createMascotCoach}=require('./mascot-coach.cjs');
let coach=createMascotCoach(),coachTimer=null,coachFile='',coachSave=Promise.resolve();
function saveCoach(preferences){if(!coachFile)return;coachSave=coachSave.catch(()=>{}).then(()=>fs.writeFile(coachFile+'.tmp',JSON.stringify(preferences)+'\n','utf8').then(()=>fs.rename(coachFile+'.tmp',coachFile))).catch(()=>{console.warn('Maskot ipucu tercihi kaydedilemedi.');});}

let stopParent=null,visualReady=false,captureBusy=false,revealPending=false,quickBusy=false,hudGeneration=0,connectionGeneration=0;
let speechBubble=null,bubbleLoading=false,lastBubbleText='',lastBubbleKind='',lastBubbleBounds='',bubbleFailed=false;
let parentWire=null;
const writeParent=line=>{if(parentWire&&!parentWire.destroyed)parentWire.write(line);};
const sendParent=kind=>{if(managed)writeParent(JSON.stringify({v:1,kind})+'\n');};
let lastVisualState='',lastWorkspaceState='';
let connection={mode:managed?'connecting':'demo',state:'idle'};
const officeRPC=createOfficeRPC(writeParent,()=>managed&&connection.mode==='connected');
let lastHUDCaption='';
function publishHUDCaption(){if(!menuBounds||!win||win.isDestroyed())return;const data={owner:connection.owner||'',text:connection.mode==='connected'?String(connection.state==='speaking'&&connection.speech?.text||connection.reply?.text||'').slice(0,1200):''},signature=JSON.stringify(data);if(signature!==lastHUDCaption){lastHUDCaption=signature;win.webContents.send('demo:hud-caption',data);}}
function publishState(state){const before=connection,was=before.mode;connection=state;if(was!==state.mode)connectionGeneration++;if(was==='connected'&&state.mode!=='connected'){officeRPC.clear();if(phoneWindow&&!phoneWindow.isDestroyed())phoneWindow.webContents.send('demo:phone-disconnected');if(officeWindow&&!officeWindow.isDestroyed())officeWindow.webContents.send('demo:office-disconnected');if(workspace&&!workspace.isDestroyed())workspace.webContents.send('demo:workspace-disconnected');if(settingsWindow&&!settingsWindow.isDestroyed())settingsWindow.webContents.send('demo:settings-disconnected');}if(was!=='connected'&&state.mode==='connected'&&settingsWindow&&!settingsWindow.isDestroyed())settingsWindow.webContents.send('demo:settings-connected');if(workspace&&!workspace.isDestroyed()){const snapshot={mode:state.mode,state:state.state,...(state.owner?{owner:state.owner}:{})};const key=JSON.stringify(snapshot);if(key!==lastWorkspaceState){lastWorkspaceState=key;workspace.webContents.send('demo:workspace-state',snapshot);}}if(win&&!win.isDestroyed()){const {speech,reply,owner,...visualState}=state;const sig=JSON.stringify(visualState);if(visualState.state==='speaking'||sig!==lastVisualState){win.webContents.send('demo:jarvis-state',visualState);lastVisualState=sig;}publishHUDCaption();if(!captureBusy&&visualReady&&typeof state.visible==='boolean'){if(state.visible&&!win.isVisible()&&(!companionHost||companionHost.isVisible?.()!==false&&!companionHost.isMinimized?.()))win.showInactive();else if(!state.visible&&win.isVisible())win.hide();}}if(before.mode!==state.mode||before.state!==state.state||before.visible!==state.visible||before.speech?.id!==state.speech?.id||before.speech?.text!==state.speech?.text||before.reply?.id!==state.reply?.id||before.reply?.text!==state.reply?.text)updateSpeechBubble();}
const sizes=[['Biraz küçük',0.65],['İdeal',0.70],['Biraz büyük',0.75]];
const {dimensions,clamp,resizeNormal,danceBounds,compactDimensions,workspaceDimensions}=require('./layout.cjs');
let workspace=null,workspaceLoading=null,officeWindow=null,officeLoading=null,settingsWindow=null,settingsLoading=null,phoneWindow=null,phoneLoading=null,dropBusy=false;
const droppedFiles=require('./drop-files.cjs');
let companionHost=null,desktopBounds=null,positionCompanion=()=>{},detachCompanion=()=>{};
let pointerHit=false,lastMouseIgnore=null;
let win,drag=null,top=true,diagnostic='Yükleniyor',sizeScale=0.70,danceWide=false,normalBounds=null,menuBounds=null; 
// Only the mascot renderer can switch routing for its own transparent window.
function updatePointerRouting(){
 if(!win||win.isDestroyed())return;
 const ignore=!!companionHost||(!drag&&!pointerHit);
 if(ignore===lastMouseIgnore)return;
 lastMouseIgnore=ignore;win.setIgnoreMouseEvents?.(ignore,{forward:true});
}
function publishLayout(){
  if(!win||win.isDestroyed())return;
  const base=companionHost?.getBounds()||normalBounds||menuBounds||win.getBounds(),area=screen.getDisplayMatching(base).workArea;
  // Only the explicit size setting owns model height; HUD/dance viewports never do.
  win.webContents.send('demo:layout-info',{wide:danceWide,normalHeight:dimensions(sizeScale,area).height});
  pointerHit=false;updatePointerRouting();const cursor=screen.getCursorScreenPoint?.();if(cursor){const b=win.getBounds();win.webContents.send('demo:pointer-probe',{x:cursor.x-b.x,y:cursor.y-b.y});}
}
function setDanceLayout(wide){
  if(!win||win.isDestroyed())return;
  // Keep the held window stable. Only the latest requested layout survives release.
  if(drag){drag.pendingWide=wide;return;}
  if(companionHost)return;
  if(wide===danceWide)return;
  if(menuBounds){const area=screen.getDisplayMatching(menuBounds).workArea;if(wide){normalBounds=menuBounds;menuBounds=danceBounds(menuBounds,area);}else{menuBounds=clamp(normalBounds||menuBounds,area);normalBounds=null;}danceWide=wide;return;}
  drag=null;
  const b=win.getBounds(),area=screen.getDisplayMatching(b).workArea;
  if(wide){normalBounds=b;danceWide=true;win.setBounds(danceBounds(b,area));}
  else{const restore=clamp(normalBounds||b,area);danceWide=false;normalBounds=null;win.setBounds(restore);}
  publishLayout();
}
function setMascotSize(scale){
  if(!win||win.isDestroyed())return;
  drag=null;
  if(companionHost){sizeScale=scale;const area=screen.getDisplayMatching(companionHost.getBounds()).workArea;desktopBounds=resizeNormal(desktopBounds,scale,area);positionCompanion();publishLayout();return;}
  const b=win.getBounds(),area=screen.getDisplayMatching(b).workArea;
  const base=resizeNormal(normalBounds||menuBounds||b,scale,area);
  sizeScale=scale;
  if(menuBounds){normalBounds=danceWide?base:null;menuBounds=danceWide?danceBounds(base,area):base;publishLayout();return;}
  if(danceWide){normalBounds=base;win.setBounds(danceBounds(base,area));}
  else win.setBounds(base);
  publishLayout();
}
function bubbleBounds(b,a){
 const width=Math.min(324,a.width),height=Math.min(186,a.height),gap=8;
 const left=b.x-width-gap,right=b.x+b.width+gap;
 const x=left>=a.x?left:right+width<=a.x+a.width?right:Math.min(a.x+a.width-width,Math.max(a.x,b.x+(b.width-width)/2));
 const y=left>=a.x||right+width<=a.x+a.width?b.y+Math.min(35,b.height/4):b.y-height-gap;
 return clamp({x,y,width,height},a);
}
function updateSpeechBubble(){try{
 const audible=connection.state==='speaking'&&connection.speech?.text;
 const available=!captureBusy&&connection.mode==='connected'&&connection.visible!==false&&visualReady&&!menuBounds&&!danceWide&&win&&!win.isDestroyed()&&win.isVisible()?true:false;
 const occupied=!!(audible||connection.reply?.text);
 const tip=coach.tick(available&&!occupied&&connection.state==='idle'&&!drag&&!dropBusy&&!quickBusy&&![workspace,officeWindow,settingsWindow,phoneWindow].some(w=>w&&!w.isDestroyed()&&w.isVisible?.()));
 const kind=audible?'speech':connection.reply?.text?'reply':'tip';
 const text=available?(audible||connection.reply?.text||tip):'';
 if(!text){const hadText=!!lastBubbleText;lastBubbleText='';if(speechBubble&&!speechBubble.isDestroyed()){if(speechBubble.isVisible())speechBubble.hide();if(hadText&&!bubbleLoading)speechBubble.webContents.send('demo:caption','');}return;}
 if(bubbleFailed)return;
 if(!speechBubble||speechBubble.isDestroyed()){
   speechBubble=new BrowserWindow({width:324,height:186,show:false,frame:false,transparent:true,backgroundColor:'#00000000',alwaysOnTop:top,focusable:false,skipTaskbar:true,resizable:false,movable:false,hasShadow:false,webPreferences:{preload:path.join(__dirname,'bubble-preload.cjs'),contextIsolation:true,nodeIntegration:false,sandbox:true,webSecurity:true}});
   speechBubble.setIgnoreMouseEvents(true);speechBubble.webContents.setWindowOpenHandler(()=>({action:'deny'}));speechBubble.webContents.on('will-navigate',e=>e.preventDefault());
   const created=speechBubble;bubbleLoading=true;lastBubbleText='';lastBubbleBounds='';created.on('closed',()=>{if(speechBubble===created){speechBubble=null;bubbleLoading=false;lastBubbleText='';}});
   created.loadURL('jarvisdemo://local/bubble.html').then(()=>{if(speechBubble===created){bubbleLoading=false;updateSpeechBubble();}}).catch(()=>{bubbleFailed=true;created.destroy();});return;
 }
 if(bubbleLoading)return;
 speechBubble.setIgnoreMouseEvents(kind!=='tip');
 const b=win.getBounds(),bounds=bubbleBounds(b,screen.getDisplayMatching(b).workArea),key=JSON.stringify(bounds);if(key!==lastBubbleBounds){speechBubble.setBounds(bounds,false);lastBubbleBounds=key;}
 if(lastBubbleText!==text||lastBubbleKind!==kind){speechBubble.webContents.send('demo:caption',text,kind);lastBubbleText=text;lastBubbleKind=kind;}
 if(!speechBubble.isVisible())speechBubble.showInactive();
 if(kind==='tip')coach.presented();
}catch{bubbleFailed=true;if(speechBubble&&!speechBubble.isDestroyed())speechBubble.destroy();}}
const send=(id)=>{if(win&&!win.isDestroyed())win.webContents.send('demo:motion',id);};
const trusted=e=>win&&!win.isDestroyed()&&e.sender===win.webContents&&e.senderFrame===win.webContents.mainFrame;
app.whenReady().then(async()=>{
  if(typeof app.getPath==='function')try{const dir=app.getPath('userData');await fs.mkdir(dir,{recursive:true});coachFile=path.join(dir,'mascot-coach.json');let preferences={};try{preferences=JSON.parse(await fs.readFile(coachFile,'utf8'));}catch{}coach=createMascotCoach({preferences:preferences&&typeof preferences==='object'?preferences:{},onChange:saveCoach});}catch{coach=createMascotCoach();}
  coachTimer=setInterval(updateSpeechBubble,1000);coachTimer.unref?.();
  ipcMain.on('demo:coach',(e,action,value)=>{
    if(!speechBubble||speechBubble.isDestroyed()||e.sender!==speechBubble.webContents||e.senderFrame!==speechBubble.webContents.mainFrame||!speechBubble.isVisible()||!lastBubbleText||lastBubbleKind!=='tip')return;
    if(action==='dismiss')coach.dismiss();else if(action==='disable')coach.setEnabled(false);else if(action==='hold'&&typeof value==='boolean')coach.hold(value);else return;
    updateSpeechBubble();
  });
  if(managed)parentWire=await connectParent();
  const {groups,motions}=await import('./motion-catalog.mjs');
  const motionFiles=new Set(motions.filter(m=>m.file).map(m=>`assets/${m.file}`));
  const mime={'.json':'application/json; charset=utf-8','.html':'text/html; charset=utf-8','.js':'text/javascript; charset=utf-8','.mjs':'text/javascript; charset=utf-8','.css':'text/css; charset=utf-8','.glb':'application/octet-stream','.fbx':'application/octet-stream','.png':'image/png','.svg':'image/svg+xml','.woff':'font/woff'};
  protocol.handle('jarvisdemo',async request=>{try{
    const u=new URL(request.url);if(u.hostname!=='local'||request.method!=='GET')return new Response('Forbidden',{status:403});
    const name=decodeURIComponent(u.pathname).slice(1);if(!/^[A-Za-z0-9_./-]+$/.test(name)||name.split('/').some(s=>s==='..'||s==='.'))return new Response('Forbidden',{status:403});
    const allowed=['design-system.css','design-system.js','ui-dialog.js','workspace-room.js','assets/jarvis-mark.svg','assets/mascot-preview.png','compact-ui.css','office/index.html','office/office.css','office/office.js','office/state.mjs','office/ofis3d.css','office/ofis3d.js','office/layout.mjs','office/ofis-mesai.js','office/vendor/OrbitControls.js','office/vendor/three.module.min.js','settings.html','settings.css','settings.js','phone.html','phone.css','phone.js','workspace.html','workspace.css','workspace.js','workspace-chat.js','study-math.js','world-map.js','index.html','bubble.html','bubble.js','renderer.js','render-budget.mjs','style.css','hud.js','motion-catalog.mjs','assets/model_glb.glb','face-live.mjs','garment-skin.mjs','face-layout.mjs','face-motion.mjs','assets/face_clean.png','assets/face_surface.json','assets/face_normal_clean.png','assets/face_mr_clean.png','assets/jarvis_logo.png'].includes(name)||motionFiles.has(name)||/^node_modules\/three\/(?:build|examples\/jsm)\/[A-Za-z0-9_./-]+\.js$/.test(name);
    if(!allowed)return new Response('Not found',{status:404});
    return new Response(await fs.readFile(path.join(__dirname,name)),{headers:{'content-type':mime[path.extname(name)]||'application/octet-stream','Cache-Control':'no-store'}});
  }catch{return new Response('Not found',{status:404});}});
  const {x,y,width,height}=screen.getPrimaryDisplay().workArea;
  const initial=dimensions(sizeScale,{width,height});
  win=new BrowserWindow({...initial,x:x+Math.max(0,width-initial.width-20),y:y+Math.max(0,height-initial.height-20),frame:false,transparent:true,backgroundColor:'#00000000',hasShadow:false,thickFrame:false,resizable:false,maximizable:false,fullscreenable:false,alwaysOnTop:true,show:false,title:managed?'JARVIS':'JARVIS · Önizleme',webPreferences:{preload:path.join(__dirname,'preload.cjs'),contextIsolation:true,nodeIntegration:false,sandbox:true,webSecurity:true,backgroundThrottling:!managed}});
  updatePointerRouting();
  win.webContents.setWindowOpenHandler(()=>({action:'deny'}));win.webContents.on('will-navigate',e=>e.preventDefault());win.webContents.on('render-process-gone',()=>{officeRPC.clear('Maskot görüntüleme süreci kapandı.');app.quit();});win.webContents.session.setPermissionRequestHandler((_wc,_permission,cb)=>cb(false));
  win.on('move',updateSpeechBubble);win.on('resize',updateSpeechBubble);win.on('hide',updateSpeechBubble);win.on('show',updateSpeechBubble);win.on('closed',()=>{if(speechBubble&&!speechBubble.isDestroyed())speechBubble.destroy();});
  win.once('ready-to-show',()=>{if(!managed)win.show();});win.webContents.on('did-fail-load',(_e,code,desc)=>{dialog.showErrorBox('JARVIS 3D',`Pencere yüklenemedi: ${code} ${desc}`);app.quit();});
  ipcMain.on('demo:ready',e=>{if(!trusted(e)||visualReady)return;visualReady=true;publishLayout();if(managed){sendParent('ready_v55');sendParent('ready');if(connection.visible!==false)win.showInactive();win.webContents.setBackgroundThrottling(true);}});
  ipcMain.on('demo:talk',e=>{if(trusted(e)&&managed&&connection.mode==='connected')sendParent('talk');});
  ipcMain.on('demo:pointer-hit',(e,hit)=>{if(!trusted(e)||typeof hit!=='boolean')return;pointerHit=hit;updatePointerRouting();});
  ipcMain.on('demo:drag-start',e=>{if(!trusted(e)||menuBounds||companionHost)return;drag={cursor:screen.getCursorScreenPoint(),bounds:win.getBounds(),normal:normalBounds&&{...normalBounds}};updatePointerRouting();});
  ipcMain.on('demo:drag-move',e=>{if(!trusted(e)||!drag)return;const c=screen.getCursorScreenPoint();const dx=c.x-drag.cursor.x,dy=c.y-drag.cursor.y;const x=Math.round(drag.bounds.x+dx),y=Math.round(drag.bounds.y+dy),before=win.getBounds(),changed=drag.lastX!==x||drag.lastY!==y;drag.lastX=x;drag.lastY=y;if(changed&&(before.x!==x||before.y!==y))win.setPosition(x,y,false);if(danceWide&&drag.normal)normalBounds={...drag.normal,x:drag.normal.x+dx,y:drag.normal.y+dy};});
  ipcMain.on('demo:drag-end',e=>{if(!trusted(e))return;const pending=drag?.pendingWide;drag=null;updatePointerRouting();if(typeof pending==='boolean')setDanceLayout(pending);});
  ipcMain.on('demo:dance-layout',(e,wide)=>{if(trusted(e)&&typeof wide==='boolean')setDanceLayout(wide);});
  ipcMain.on('demo:status',(e,s)=>{if(trusted(e)&&typeof s==='string')diagnostic=s.slice(0,350);});
  // The radial HUD contains only quick commands and shortcuts. Full chat is in the shared workspace.
  ipcMain.on('demo:menu',e=>{if(!trusted(e))return;drag=null;if(menuBounds){closeHUD();return;}openHUD();});
  function openHUD(){if(captureBusy||menuBounds)return;selectSurface('hud');hudGeneration++;
    const b=win.getBounds(),area=screen.getDisplayMatching(b).workArea;menuBounds=b;
    const width=Math.min(900,area.width),height=Math.min(500,area.height);
    const sceneCenter=width*(width<=600?.5:.405);
    win.setBounds(clamp({width,height,x:b.x+b.width/2-sceneCenter,y:b.y+b.height/2-height*.61},area),false);
    win.webContents.send('demo:hud',true);publishLayout();lastHUDCaption='';publishHUDCaption();updateSpeechBubble();
  }
  function showNativeChat(){if(!win||win.isDestroyed())return;if(captureBusy){revealPending=true;return;}void openWorkspace('chat');}
  function closeHUD(){if(!menuBounds)return;cancelNotice();win.webContents.send('demo:surface-hidden');hudGeneration++;const old=menuBounds,area=screen.getDisplayMatching(old).workArea,base=clamp({...(normalBounds||old),...dimensions(sizeScale,area)},area);menuBounds=null;if(danceWide)normalBounds=base;win.webContents.send('demo:hud',false);win.setBounds(danceWide?danceBounds(base,area):base,false);publishLayout();updateSpeechBubble();}
  ipcMain.on('demo:hud-close',e=>{if(trusted(e))closeHUD();});
  let surfaceEpoch=0,surfaceKey=null,noticeNumber=0,noticeWaiter=null;
  const toolWindows=()=>({workspace,office:officeWindow,settings:settingsWindow,phone:phoneWindow});
  function cancelNotice(){if(!noticeWaiter)return;const old=noticeWaiter;noticeWaiter=null;old.resolve({response:old.cancelId});}
  function hideOtherTools(key){for(const [name,w] of Object.entries(toolWindows()))if(name!==key&&w&&!w.isDestroyed()&&w.isVisible?.()){w.webContents.send('demo:surface-hidden');w.hide?.();}}
  function selectSurface(key){detachCompanion();const token=++surfaceEpoch;surfaceKey=key;cancelNotice();hideOtherTools(key);if(key!=='hud')closeHUD();return token;}
  function showSurface(key,target,token){if(token!==surfaceEpoch||surfaceKey!==key||target.isDestroyed())return false;target.show();target.focus();dockCompanion(target);return true;}
  function showNotice(options){
    if(!win||win.isDestroyed()||!visualReady||captureBusy)return Promise.resolve({response:options.cancelId??Math.max(0,(options.buttons?.length||1)-1)});
    const restore=noticeWaiter?.restore??!menuBounds;cancelNotice();openHUD();const token=surfaceEpoch,id=++noticeNumber;
    const buttons=options.buttons||['Tamam'],cancelId=options.cancelId??buttons.length-1;
    return new Promise(resolve=>{noticeWaiter={id,resolve,cancelId,restore,count:buttons.length};win.webContents.send('demo:notice',{id,title:options.title||'Jarvis',message:options.message||'',detail:options.detail||'',buttons,cancelId});}).finally(()=>{if(restore&&id===noticeNumber&&token===surfaceEpoch)closeHUD();});
  }
  ipcMain.on('demo:notice-answer',(e,id,response)=>{if(!trusted(e)||!noticeWaiter||id!==noticeWaiter.id||!Number.isInteger(response)||response<0||response>=noticeWaiter.count)return;const pending=noticeWaiter;noticeWaiter=null;pending.resolve({response});});
  const companionBindings=new WeakSet();
  positionCompanion=()=>{
    const host=companionHost;if(!host||host.isDestroyed()||!win||win.isDestroyed())return;
    const b=host.getBounds(),area=screen.getDisplayMatching(b).workArea,d=dimensions(sizeScale,area);
    const width=Math.min(Math.round(d.width*1.5),Math.max(1,b.width-24)),height=Math.min(d.height,Math.max(1,b.height-100));
    const next={x:Math.round(b.x+b.width-width-12),y:Math.round(b.y+b.height-height-72),width,height},old=win.getBounds();
    if(Object.keys(next).some(k=>next[k]!==old[k]))win.setBounds(next,false);
    if(!captureBusy&&connection.visible!==false&&host.isVisible?.()!==false&&!host.isMinimized?.())win.showInactive?.();
  };
  detachCompanion=()=>{
    if(!companionHost)return;companionHost=null;
    if(!win||win.isDestroyed())return;
    win.setParentWindow?.(null);pointerHit=false;updatePointerRouting();win.setAlwaysOnTop?.(top);
    win.webContents.send('demo:presentation',{active:false});
    const b=desktopBounds||win.getBounds(),area=screen.getDisplayMatching(b).workArea;
    desktopBounds=null;win.setBounds(resizeNormal(b,sizeScale,area),false);publishLayout();
    if(!captureBusy&&connection.visible!==false)win.showInactive?.();
  };
  function dockCompanion(host){
    if(!win||win.isDestroyed())return;
    if(companionHost!==host){
      detachCompanion();if(danceWide)setDanceLayout(false);desktopBounds={...win.getBounds()};companionHost=host;drag=null;
      win.setAlwaysOnTop?.(false);win.setParentWindow?.(host);pointerHit=false;updatePointerRouting();
    }
    if(!companionBindings.has(host)){
      companionBindings.add(host);
      for(const event of ['move','resize','restore','show'])host.on(event,()=>{if(companionHost===host)positionCompanion();});
      for(const event of ['hide','minimize'])host.on(event,()=>{if(companionHost===host&&!win.isDestroyed())win.hide();});
      host.on('close',()=>{if(companionHost===host)detachCompanion();});
      host.on('closed',()=>{if(companionHost===host)detachCompanion();});
    }
    positionCompanion();
  }
  function presentPage(){if(visualReady&&win&&!win.isDestroyed())win.webContents.send('demo:presentation',{active:true});}
  async function openWorkspace(kind,entries=[],tab=null,extra={}){
    if(kind==='files'){kind='chat';if(!entries.length&&!extra.attachment&&!extra.quick)extra={...extra,quick:{action:'pick'}};}
    if(!win||win.isDestroyed()||captureBusy)return false;
    const token=selectSurface('workspace');
    const area=screen.getDisplayMatching(win.getBounds()).workArea;
    const dims=workspaceDimensions(area);
    if(!workspace||workspace.isDestroyed()){
      workspace=new BrowserWindow({...dims,minWidth:Math.min(740,area.width),minHeight:Math.min(520,area.height),show:false,backgroundColor:'#00000000',backgroundMaterial:'acrylic',titleBarStyle:'hidden',titleBarOverlay:{color:'#c8dbf3',symbolColor:'#19324a',height:52},roundedCorners:true,title:'JARVIS',autoHideMenuBar:true,webPreferences:{preload:path.join(__dirname,'workspace-preload.cjs'),contextIsolation:true,nodeIntegration:false,sandbox:true,webSecurity:true}});
      workspace.webContents.setWindowOpenHandler(()=>({action:'deny'}));
      workspace.webContents.on('will-navigate',e=>e.preventDefault());
      const created=workspace;
      workspace.on('closed',()=>{if(workspace===created){workspace=null;workspaceLoading=null;lastWorkspaceState='';}});
      workspaceLoading=created.loadURL('jarvisdemo://local/workspace.html?view='+kind);
    }
    const target=workspace;
    try{await workspaceLoading;if(target.isDestroyed()||token!==surfaceEpoch)return false;const state={mode:connection.mode,state:connection.state,...(connection.owner?{owner:connection.owner}:{})};lastWorkspaceState=JSON.stringify(state);target.webContents.send('demo:workspace-state',state);presentPage();target.webContents.send('demo:workspace-open',{kind,entries,tab,...extra});return showSurface('workspace',target,token);}catch(err){if(!target.isDestroyed()&&token===surfaceEpoch){target.close();void showNotice({title:'Sohbet Açılamadı',message:String(err)});}return false;}
  }
  async function openOffice(){
    if(!win||win.isDestroyed()||captureBusy)return false;
    const token=selectSurface('office');
    if(!officeWindow||officeWindow.isDestroyed()){
      const area=screen.getDisplayMatching(win.getBounds()).workArea;
      const created=new BrowserWindow({...compactDimensions(area),minWidth:Math.min(740,area.width),minHeight:Math.min(520,area.height),show:false,backgroundColor:'#00000000',backgroundMaterial:'acrylic',titleBarStyle:'hidden',titleBarOverlay:{color:'#c8dbf3',symbolColor:'#19324a',height:52},roundedCorners:true,title:'JARVIS / Ajanlar',autoHideMenuBar:true,webPreferences:{preload:path.join(__dirname,'office-preload.cjs'),contextIsolation:true,nodeIntegration:false,sandbox:true,webSecurity:true}});
      officeWindow=created;
      created.webContents.setWindowOpenHandler(()=>({action:'deny'}));
      created.webContents.on('will-navigate',e=>e.preventDefault());
      created.on('closed',()=>{if(officeWindow===created){officeWindow=null;officeLoading=null;}});
      officeLoading=created.loadURL('jarvisdemo://local/office/index.html');
    }
    const target=officeWindow;
    try{await officeLoading;if(showSurface('office',target,token))presentPage();}catch(err){if(!target.isDestroyed()&&token===surfaceEpoch){target.close();void showNotice({title:'Ekip Açılamadı',message:String(err)});}}
  }
  const officeTrusted=e=>officeWindow&&!officeWindow.isDestroyed()&&e.sender===officeWindow.webContents&&e.senderFrame===officeWindow.webContents.mainFrame;
  ipcMain.handle('demo:office-map',e=>{if(!officeTrusted(e))return {ok:false};void openWorkspace('daily',[],4);return {ok:true};});
  ipcMain.handle('demo:office-request',(e,op,args)=>{if(!officeTrusted(e)||op==='artifact'||op==='settings'||op==='chat'||op==='files'||op==='study'||op==='daily')return {ok:false,error:'Geçersiz ofis işlemi.'};return officeRPC.call(op,args);});
  let exporting=false;
  ipcMain.handle('demo:office-download',async(e,args)=>{
    if(!officeTrusted(e)||exporting||!args||typeof args.name!=='string'||args.name.length>255||/[\\/:*?"<>|\x00-\x1f]/.test(args.name)||args.name==='.'||args.name==='..')return {ok:false,error:'Geçersiz teslim isteği.'};
    exporting=true;const target=officeWindow;
    try{const {collectArtifact}=require('./office-download.cjs');const data=await collectArtifact(args,(op,a)=>officeRPC.call(op,a),()=>officeTrusted(e)&&connection.mode==='connected');
      if(!officeTrusted(e)||connection.mode!=='connected')throw Error('Ofis bağlantısı değişti.');
      const choice=await dialog.showSaveDialog(target,{title:'Doğrulanmış teslimi kaydet',defaultPath:args.name});
      if(choice.canceled||!choice.filePath)return {ok:true,cancelled:true};
      if(!officeTrusted(e)||connection.mode!=='connected')throw Error('Ofis bağlantısı değişti.');
      // Revalidate owner/receipt after the dialog; do not write on stale evidence.
      const check=await officeRPC.call('artifact',{...args,offset:0});if(!check.ok||check.data?.digest!==data.digest||check.data?.owner!==args.owner)throw Error('Teslim kaydı değişti; yeniden seç.');
      if(!officeTrusted(e)||connection.mode!=='connected')throw Error('Ofis bağlantısı değişti.');
      await fs.writeFile(choice.filePath,data.bytes);return {ok:true};
    }catch(err){return {ok:false,error:String(err.message||err)};}finally{exporting=false;}
  });
  async function openSettings(){
    if(!win||win.isDestroyed()||captureBusy)return false;
    const token=selectSurface('settings');
    if(!settingsWindow||settingsWindow.isDestroyed()){
      const area=screen.getDisplayMatching(win.getBounds()).workArea;
      const created=new BrowserWindow({...compactDimensions(area),minWidth:Math.min(740,area.width),minHeight:Math.min(520,area.height),show:false,backgroundColor:'#00000000',backgroundMaterial:'acrylic',titleBarStyle:'hidden',titleBarOverlay:{color:'#c8dbf3',symbolColor:'#19324a',height:52},roundedCorners:true,title:'JARVIS / Ayarlar',autoHideMenuBar:true,webPreferences:{preload:path.join(__dirname,'settings-preload.cjs'),contextIsolation:true,nodeIntegration:false,sandbox:true,webSecurity:true}});
      settingsWindow=created;created.webContents.setWindowOpenHandler(()=>({action:'deny'}));created.webContents.on('will-navigate',e=>e.preventDefault());
      created.on('closed',()=>{if(settingsWindow===created){settingsWindow=null;settingsLoading=null;}});
      settingsLoading=created.loadURL('jarvisdemo://local/settings.html');
    }
    const target=settingsWindow;try{await settingsLoading;if(showSurface('settings',target,token))presentPage();}catch(err){if(!target.isDestroyed()&&token===surfaceEpoch){target.close();void showNotice({title:'Ayarlar Açılamadı',message:String(err)});}}
  }
  const settingsTrusted=e=>settingsWindow&&!settingsWindow.isDestroyed()&&e.sender===settingsWindow.webContents&&e.senderFrame===settingsWindow.webContents.mainFrame;
  ipcMain.handle('demo:settings',(e,args)=>{if(!settingsTrusted(e)||!args||typeof args!=='object'||args.action==='phone_run'||args.section==='phone')return {ok:false,error:'Geçersiz ayar isteği.'};return officeRPC.call('settings',args);});
  ipcMain.handle('demo:settings-local',(e,args)=>{
    if(!settingsTrusted(e)||!args||typeof args!=='object')return {ok:false,error:'Geçersiz ayar isteği.'};
    if(args.action==='size'&&sizes.some(x=>x[1]===args.value))setMascotSize(args.value);
    else if(args.action==='top'&&typeof args.value==='boolean'){top=args.value;win.setAlwaysOnTop(companionHost?false:top);if(speechBubble&&!speechBubble.isDestroyed())speechBubble.setAlwaysOnTop(top);}
    else if(args.action==='coach'&&typeof args.value==='boolean'){coach.setEnabled(args.value);updateSpeechBubble();}
    else if(args.action==='phone'){void openPhone();}
    else if(args.action==='daily'){void openWorkspace('daily');}
    else if(args.action==='vision'){void openWorkspace('daily',[],5);}
    else if(args.action==='usage'){void openWorkspace('daily',[],6);}
    else if(args.action==='chat'){if(!managed||connection.mode!=='connected')return {ok:false,error:'Ana sistem bağlı değil.'};showNativeChat();}
    else if(args.action!=='read')return {ok:false,error:'Geçersiz ayar.'};
    return {ok:true,data:{size:sizeScale,top,coach:coach.preferences().enabled,connected:managed&&connection.mode==='connected'}};
  });
  async function openPhone(){
    if(!win||win.isDestroyed()||captureBusy)return false;
    const token=selectSurface('phone');
    if(!phoneWindow||phoneWindow.isDestroyed()){
      const area=screen.getDisplayMatching(win.getBounds()).workArea;
      const created=new BrowserWindow({...compactDimensions(area),minWidth:Math.min(740,area.width),minHeight:Math.min(520,area.height),show:false,backgroundColor:'#00000000',backgroundMaterial:'acrylic',titleBarStyle:'hidden',titleBarOverlay:{color:'#c8dbf3',symbolColor:'#19324a',height:52},roundedCorners:true,title:'JARVIS / Telefon',autoHideMenuBar:true,webPreferences:{preload:path.join(__dirname,'phone-preload.cjs'),contextIsolation:true,nodeIntegration:false,sandbox:true,webSecurity:true}});
      phoneWindow=created;created.webContents.setWindowOpenHandler(()=>({action:'deny'}));created.webContents.on('will-navigate',e=>e.preventDefault());
      created.on('closed',()=>{if(phoneWindow===created){phoneWindow=null;phoneLoading=null;}});
      phoneLoading=created.loadURL('jarvisdemo://local/phone.html');
    }
    const target=phoneWindow;try{await phoneLoading;if(showSurface('phone',target,token))presentPage();}catch(err){if(!target.isDestroyed()&&token===surfaceEpoch){target.close();void showNotice({title:'Telefon Açılamadı',message:String(err)});}}
  }
  const phoneTrusted=e=>phoneWindow&&!phoneWindow.isDestroyed()&&e.sender===phoneWindow.webContents&&e.senderFrame===phoneWindow.webContents.mainFrame;
  ipcMain.handle('demo:phone',(e,args)=>{
    if(!phoneTrusted(e)||!args||typeof args!=='object'||!((args.action==='read'&&args.section==='phone')||args.action==='phone_run'))return {ok:false,error:'Geçersiz telefon isteği.'};
    return officeRPC.call('settings',args);
  });
  const workspaceTrusted=e=>workspace&&!workspace.isDestroyed()&&e.sender===workspace.webContents&&e.senderFrame===workspace.webContents.mainFrame;
  ipcMain.handle('demo:chat',(e,args)=>{
    if(!workspaceTrusted(e)||!args||!['read','send','reset','history-delete','history-clear'].includes(args.action))return {ok:false,error:'Geçersiz sohbet isteği.'};
    if(args.action==='history-delete'||args.action==='history-clear'){
      const day=args.action==='history-delete',fields=day?['action','confirmed','day','owner']:['action','confirmed','owner'];
      if(Object.keys(args).sort().join(',')!==fields.join(',')||args.confirmed!==true||typeof args.owner!=='string'||!args.owner||args.owner.length>120||day&&(typeof args.day!=='string'||!/^\d{4}-\d{2}-\d{2}$/.test(args.day)))return {ok:false,error:'Geçersiz geçmiş silme isteği.'};
      // Reuse the existing profile-pinned history authority, not a second delete path.
      return officeRPC.call('settings',{action:'run',owner:args.owner,op:day?'conversation_delete':'conversation_clear',params:{confirmed:true,...(day?{day:args.day}:{})}});
    }
    return officeRPC.call('chat',args);
  });
  let chatPicking=false;
  ipcMain.handle('demo:chat-pick',async(e,owner)=>{
    if(!workspaceTrusted(e)||connection.mode!=='connected'||chatPicking||typeof owner!=='string')return {ok:false,error:'Sohbet bağlantısı gerekli.'};
    chatPicking=true;
    try{
      const selected=await dialog.showOpenDialog(workspace,{properties:['openFile','multiSelections'],title:'JARVIS · Dosya Ekle'});
      if(selected.canceled)return {ok:true,data:{owner,files:[]}};
      if(!workspaceTrusted(e)||connection.mode!=='connected'||selected.filePaths.length>10)return {ok:false,error:'En fazla 10 dosya seçilebilir; sohbet açık olmalı.'};
      return await officeRPC.call('chat',{action:'upload',owner,paths:selected.filePaths});
    }catch(err){return {ok:false,error:String(err.message||err)};}finally{chatPicking=false;}
  });
  ipcMain.handle('demo:workspace-quick',async(e,args)=>{
    if(!trusted(e)||!menuBounds||!args||!['draft','pick','send'].includes(args.action)||typeof args.text!=='string'||args.text.length>12000)return {ok:false,error:'Geçersiz hızlı sohbet isteği.'};
    if(args.action!=='send')return {ok:await openWorkspace('chat',[],null,{quick:{action:args.action,text:args.text}})};
    if(!args.text.trim()||!managed||connection.mode!=='connected'||captureBusy)return {ok:false,error:'JARVIS Motoru Bağlı Değil Veya Mesaj Boş.'};
    if(quickBusy)return {ok:false,error:'Önceki Hızlı Mesaj İsteği Sürüyor.'};
    quickBusy=true;
    const generation=hudGeneration,session=connectionGeneration,profile=connection.owner;
    const current=()=>trusted(e)&&connection.mode==='connected'&&connectionGeneration===session&&connection.owner===profile;
    try{
      // Use the same profile-bound chat authority as the full workspace. No window or second chat engine.
      const read=await officeRPC.call('chat',{action:'read',past:false});
      if(!read.ok)return read;
      const owner=read.data?.owner;
      if(!current()||generation!==hudGeneration||!menuBounds||typeof owner!=='string'||!owner)return {ok:false,error:'Bağlantı Veya Menü Değişti. Mesaj Gönderilmedi.'};
      const result=await officeRPC.call('chat',{action:'send',owner,text:args.text.trim()});
      if(!result.ok)return result;
      if(!current()||result.data?.owner!==owner||typeof result.data.queued!=='boolean')return {ok:false,error:'Mesaj Durumu Doğrulanamadı. Tekrar Göndermeden Önce Sohbet Geçmişini Kontrol Et.'};
      if(generation===hudGeneration&&menuBounds)publishHUDCaption();
      return {ok:true,queued:result.data.queued};
    }catch(err){return {ok:false,error:String(err.message||err)};}
    finally{quickBusy=false;}
  });
  ipcMain.handle('demo:workspace-talk',e=>{if(!workspaceTrusted(e)||connection.mode!=='connected'||!managed)return {ok:false,error:'JARVIS motoru bağlı değil.'};sendParent('talk');return {ok:true};});
  ipcMain.on('demo:page-presented',(e,kind)=>{if(workspaceTrusted(e)&&surfaceKey==='workspace'&&companionHost===workspace&&workspace.isVisible?.()!==false&&['chat','study','daily'].includes(kind))presentPage();});
  ipcMain.handle('demo:workspace-route',(e,kind)=>{if(!workspaceTrusted(e)||!['chat','team','settings'].includes(kind))return {ok:false};if(kind==='chat'){return openWorkspace('chat').then(ok=>({ok}));}if(kind==='team')void openOffice();else void openSettings();return {ok:true};});
  ipcMain.handle('demo:daily',async(e,args)=>{
    if(!workspaceTrusted(e)||!args||!['read','event_add','event_text','event_delete','task_add','task_toggle','task_delete','task_clear','note_add','note_image','note_delete','contact_add','contact_delete','whatsapp','map_read','map_policy','vision_read','vision_share','vision_preview','vision_capture','pc_command','news','stop_task','reflection'].includes(args.action))return {ok:false,error:'Geçersiz günlük isteği.'};
    if(args.action==='vision_capture'){
      if(captureBusy||connection.mode!=='connected'||!managed)return {ok:false,error:'Ekran seçimi için gerçek motor bağlantısı gerekli.'};
      captureBusy=true;const visible=[],captureSurface=surfaceEpoch;
      try{
        for(const w of [win,workspace,officeWindow,settingsWindow,phoneWindow,speechBubble])if(w&&!w.isDestroyed()&&w.isVisible()){visible.push(w);w.hide();}
        if(visible.some(w=>!w.isDestroyed()&&w.isVisible()))throw Error('JARVIS pencereleri gizlenemedi.');
        await new Promise(r=>setTimeout(r,300));
        if(!workspaceTrusted(e)||connection.mode!=='connected')throw Error('Bağlantı değişti.');
        return await officeRPC.call('daily',{action:'vision_capture',owner:args.owner});
      }catch(err){return {ok:false,error:String(err.message||err)};}
      finally{captureBusy=false;for(const w of visible)if(!w.isDestroyed()&&w!==speechBubble&&(w===win?connection.visible!==false:captureSurface===surfaceEpoch&&w===toolWindows()[surfaceKey]))w.showInactive();if(surfaceKey==='workspace'&&captureSurface===surfaceEpoch&&workspace&&!workspace.isDestroyed()&&visible.includes(workspace))workspace.focus();updateSpeechBubble();if(revealPending){revealPending=false;showNativeChat();}}
    }
    return officeRPC.call('daily',args);
  });
  ipcMain.handle('demo:study-link',async(e,value)=>{
    if(!workspaceTrusted(e)||typeof value!=='string'||value.length>2048)return {ok:false,error:'Geçersiz kaynak adresi.'};
    try{const u=new URL(value);if(u.protocol!=='https:'||u.username||u.password||u.port||!(/^(?:[a-z]{2,3}\.)?wikipedia\.org$/.test(u.hostname)||u.hostname==='commons.wikimedia.org'||u.hostname==='www.youtube.com'))throw Error('Kaynak adresi desteklenmiyor.');await shell.openExternal(u.href);return {ok:true};}catch(err){return {ok:false,error:String(err.message||err)};}
  });
  ipcMain.handle('demo:study',async(e,args)=>{
    if(!workspaceTrusted(e)||!args||!['read','mode','add','exam_add','remove','preview','math_preview','ask','math','math_clear','lesson','speak','stop','courses','analysis','quiz','wrong','answer','explain','mock_start','mock_answer','mock_abandon','plan','reminders','hoca','hoca_toggle','hoca_course_add','hoca_assignment','hoca_syllabus_preview','hoca_syllabus_apply','hoca_source_add','hoca_source_rebind','hoca_start','hoca_control','hoca_exam_sections','hoca_exam_select','hoca_quiz_next','hoca_quiz_answer','hoca_review_start','hoca_review_answer','restore','clear_sources','media'].includes(args.action))return {ok:false,error:'Geçersiz çalışma isteği.'};
    const r=await officeRPC.call('study',args);
    if(r.ok&&args.action==='hoca'&&r.data.result===true&&workspaceTrusted(e)){showNativeChat();}
    return r;
  });
  ipcMain.handle('demo:files',async(e,args)=>{
    if(!workspaceTrusted(e)||!args||!['list','search','preview','open','dir','do','mutate','attach','compare','workbench','watcher','open_result','inventory','excel','result','results'].includes(args.action))return {ok:false,error:'Geçersiz dosya isteği.'};
    const r=await officeRPC.call('files',args);
    if(r.ok&&args.action==='attach'&&workspaceTrusted(e)&&connection.mode==='connected'){
      void openWorkspace('chat',[],null,{attachment:r.data,keepTool:true});
    }
    return r;
  });
  let filePicking=false;
  ipcMain.handle('demo:files-pick',async(e,owner,kind)=>{
    if(!workspaceTrusted(e)||connection.mode!=='connected'||filePicking||typeof owner!=='string'||!['upload','import_folder','inventory','study_book','study_exam','study_math','daily_image','study_restore'].includes(kind))return {ok:false,error:'Dosya bağlantısı gerekli.'};
    filePicking=true;
    const generation=connectionGeneration,current=()=>workspaceTrusted(e)&&connection.mode==='connected'&&connectionGeneration===generation&&(!connection.owner||connection.owner===owner);
    try{
      const studyPick=kind.startsWith('study_')||kind==='daily_image';
      const selected=await dialog.showOpenDialog(workspace,{properties:kind==='upload'||kind==='study_book'?['openFile','multiSelections']:studyPick?['openFile']:['openDirectory'],...(studyPick?{filters:[{name:'Çalışma kaynakları',extensions:kind==='study_restore'?['pdf']:kind==='daily_image'?['png','jpg','jpeg','webp','gif','bmp']:kind==='study_math'?['pdf','docx','txt','md','png','jpg','jpeg','webp','gif','bmp']:['pdf','docx','xlsx','txt','md']}]}:{}),title:'JARVIS · '+(studyPick||kind==='upload'?'Dosya yükle':'Klasör seç')});
      if(selected.canceled)return {ok:true,cancelled:true};
      if(!current())return {ok:false,error:'Etkin kullanıcı veya bağlantı değişti.'};
      if(kind==='inventory')return {ok:true,data:{path:selected.filePaths[0]}};
      if(kind==='daily_image'&&(await fs.stat(selected.filePaths[0])).size>20*1024*1024)return {ok:false,error:'Not görseli en fazla 20 MB olabilir.'};
      if(!current())return {ok:false,error:'Etkin kullanıcı veya bağlantı değişti.'};
      return await (kind==='upload'||studyPick?officeRPC.call('chat',{action:'upload',owner,paths:selected.filePaths}):officeRPC.call('files',{action:'import_folder',owner,path:selected.filePaths[0]}));
    }catch(err){return {ok:false,error:String(err.message||err)};}finally{filePicking=false;}
  });
  ipcMain.handle('demo:workspace-drop',async(e,paths)=>{
    if(!workspaceTrusted(e)||connection.mode!=='connected'||dropBusy||!Array.isArray(paths)||!paths.length)return {ok:false,error:'Dosya bırakma bağlantısı gerekli.'};
    if(paths.length>10)return {ok:false,error:'En fazla 10 dosya bırakabilirsin.'};
    const generation=connectionGeneration,initialOwner=connection.owner;
    dropBusy=true;
    try{
      const entries=await droppedFiles.describe(paths);
      if(!entries.length)return {ok:false,error:'Okunabilir bir dosya bulunamadı.'};
      if(connectionGeneration!==generation||connection.mode!=='connected'||(initialOwner&&connection.owner!==initialOwner))throw Error('Etkin kullanıcı veya bağlantı değişti.');
      const read=await officeRPC.call('chat',{action:'read',past:false});
      if(!read.ok)throw Error(read.error);
      const owner=read.data?.owner;
      if(typeof owner!=='string'||!owner||(connection.owner&&connection.owner!==owner))throw Error('Etkin kullanıcı doğrulanamadı.');
      const uploaded=await officeRPC.call('chat',{action:'upload',owner,paths:entries.map(x=>x.file)});
      if(!uploaded.ok)throw Error(uploaded.error);
      if(uploaded.data?.owner!==owner||!Array.isArray(uploaded.data?.files))throw Error('Dosya yükleme sonucu doğrulanamadı.');
      return uploaded;
    }catch(err){return {ok:false,error:String(err.message||err)};}finally{dropBusy=false;}
  });
  ipcMain.on('demo:workspace',(e,kind)=>{
    if(!trusted(e)||!menuBounds||!['chat','files','study','daily','team','settings','phone','vision','messages'].includes(kind))return;
    if(kind==='team')void openOffice();else if(kind==='settings')void openSettings();else if(kind==='phone')void openPhone();else if(['vision','messages'].includes(kind))void openWorkspace('daily',[],kind==='vision'?5:3);else void openWorkspace(kind);
  });
  ipcMain.on('demo:file-drop',async(e,paths)=>{
    if(!trusted(e)||dropBusy||!Array.isArray(paths)||!paths.length)return;
    dropBusy=true;drag=null;
    const generation=connectionGeneration,initialOwner=connection.owner;
    const current=owner=>trusted(e)&&connection.mode==='connected'&&connectionGeneration===generation&&(!connection.owner||connection.owner===owner);
    try{
      const entries=await droppedFiles.describe(paths);
      if(!entries.length){await showNotice({type:'info',title:'JARVIS',message:'Okunabilir bir dosya bulunamadı.'});return;}
      const detail=entries.map(x=>x.name).join('\n')+(paths.length>10?'\nEn fazla 10 dosya alınır.':'');
      const answer=await showNotice({type:'question',title:'JARVIS',message:'Dosyaları nerede açalım?',detail,buttons:['Sohbet','Çalışma','Vazgeç'],defaultId:0,cancelId:2,noLink:true});
      if(answer.response!==0&&answer.response!==1)return;
      if(win.isDestroyed()||connectionGeneration!==generation||(initialOwner&&connection.owner!==initialOwner))return;
      if(answer.response===0&&managed&&connection.mode==='connected'){
        const read=await officeRPC.call('files',{action:'list',force:false});if(!read.ok)throw Error(read.error);
        const consent=await showNotice({type:'question',message:'Seçilen dosyalar Jarvis Dosyaları klasörüne kopyalansın mı?',buttons:['Yükle','Vazgeç'],defaultId:0,cancelId:1});
        if(consent.response!==0)return;
        if(!current(read.data.owner))throw Error('Etkin kullanıcı veya bağlantı değişti.');
        const uploaded=await officeRPC.call('chat',{action:'upload',owner:read.data.owner,paths:entries.map(x=>x.file)});
        if(!uploaded.ok)throw Error(uploaded.error);
        if(uploaded.data?.owner!==read.data.owner||!Array.isArray(uploaded.data?.files))throw Error('Dosya yükleme sonucu doğrulanamadı.');
        if(current(read.data.owner))await openWorkspace('chat',[],null,{attachment:{owner:read.data.owner,files:uploaded.data.files}});return;
      }
      if(answer.response===1&&managed&&connection.mode==='connected'){
        const read=await officeRPC.call('study',{action:'read'});if(!read.ok)throw Error(read.error);
        const owner=read.data.owner,math=read.data.result.status.mode==='math';
        if(math&&entries.length!==1)throw Error('Matematik için tek dosya bırak.');
        const consent=await showNotice({type:'question',message:math?'Dosya matematik çözümü için JARVIS’e gönderilsin mi?':'Seçilen dosyalar çalışma kaynağı olarak eklensin mi?',buttons:['Ekle','Vazgeç'],defaultId:0,cancelId:1});
        if(consent.response!==0)return;
        if(!current(owner))throw Error('Etkin kullanıcı veya bağlantı değişti.');
        const sources=[];let error='';try{
          const uploaded=await officeRPC.call('chat',{action:'upload',owner,paths:entries.map(x=>x.file)});if(!uploaded.ok)throw Error(uploaded.error);
          for(const file of uploaded.data.files){if(!current(owner))throw Error('Etkin kullanıcı veya bağlantı değişti.');const r=await officeRPC.call('study',math?{action:'math',owner,path:file.path,question:'Bu sorunun ne istediğini ve yöntemini anlat, tam çözümü ve sonucu verme.',selection:null,expected_mode:'math'}:{action:'add',owner,path:file.path,expected_mode:read.data.result.status.mode});if(!r.ok)throw Error(r.error);sources.push(r.data.result);}
        }catch(err){error=String(err.message||err);}
        if(current(owner))await openWorkspace('study',[],null,{imported:{owner,math,sources:math?[]:sources,error}});return;
      }
      const data=await droppedFiles.previews(entries);
      await openWorkspace(answer.response===0?'chat':'study',data);
    }catch(err){if(win&&!win.isDestroyed())await showNotice({title:'Dosya Açılamadı',message:String(err.message||err)});}
    finally{dropBusy=false;}
  });
  win.on('closed',()=>{if(workspace&&!workspace.isDestroyed())workspace.close();if(officeWindow&&!officeWindow.isDestroyed())officeWindow.close();if(settingsWindow&&!settingsWindow.isDestroyed())settingsWindow.close();if(phoneWindow&&!phoneWindow.isDestroyed())phoneWindow.close();});

  ipcMain.on('demo:hud-action',(e,kind)=>{if(!trusted(e)||!menuBounds)return;if(managed&&connection.mode==='connected'&&['mic','speak','talk'].includes(kind))sendParent(kind);});
  ipcMain.on('demo:tools',e=>{if(!trusted(e)||!menuBounds)return;closeHUD();drag=null;Menu.buildFromTemplate([
    {label:'JARVIS • '+({demo:'3D deneme',connecting:'Bağlanıyor',connected:'Canlı beden',offline:'Bağlantı kesildi'}[connection.mode]),enabled:false},{type:'separator'},...(managed?[{label:'Sohbet',click:showNativeChat},{label:'Konuşmayı başlat / bitir',click:()=>sendParent('talk')},{label:'Mikrofon aç / kapat',click:()=>sendParent('mic')},{label:'Ses aç / kapat',click:()=>sendParent('speak')},{type:'separator'}]:[]),{label:'Hareketler',enabled:connection.mode==='demo',submenu:groups.map(group=>({label:group.label,submenu:group.motions.map(m=>({label:m.label,click:()=>send(m.id)}))}))},{type:'separator'},
    {label:'Renk tonu',submenu:[{label:'Dengeli / Canlı turkuaz (V11)',click:()=>send('color_balanced')},{label:'Orijinal renk',click:()=>send('color_original')}]},
    {label:'Göz ve yüz ifadeleri',enabled:!managed,submenu:[{label:'Doğal kırpma / otomatik ifadeler',click:()=>send('eyes_auto')},{label:'Tamamen sabit gözler',click:()=>send('eyes_fixed')},{type:'separator'},{label:'Tüm ifadeleri dene',click:()=>send('eyes_demo')},{label:'Göz kırpma',click:()=>send('eyes_blink')},{label:'Çift kırpma',click:()=>send('eyes_double')},{label:'Tek göz kırpma',submenu:[{label:'Birinci göz',click:()=>send('eyes_wink_left')},{label:'İkinci göz',click:()=>send('eyes_wink_right')}]},{type:'separator'},{label:'Mutlu',click:()=>send('eyes_happy')},{label:'Üzgün',click:()=>send('eyes_sad')},{label:'Şaşkın',click:()=>send('eyes_surprised')},{label:'Odaklanmış',click:()=>send('eyes_focus')},{label:'Uykulu',click:()=>send('eyes_sleepy')},{label:'Utangaç',click:()=>send('eyes_shy')},{label:'Konuşma',click:()=>send('eyes_talk')}]},
    {label:'Boyut',submenu:sizes.map(([label,scale])=>({label:`${label} (%${Math.round(scale*100)})`,type:'radio',checked:sizeScale===scale,click:()=>setMascotSize(scale)}))},
    {label:'Her zaman üstte',type:'checkbox',checked:top,click:item=>{top=item.checked;win.setAlwaysOnTop(companionHost?false:top);if(speechBubble&&!speechBubble.isDestroyed())speechBubble.setAlwaysOnTop(top);}},
    {label:'Kullanım İpuçları',type:'checkbox',checked:coach.preferences().enabled,click:item=>{coach.setEnabled(item.checked);updateSpeechBubble();}},
    {label:'Tanılama',click:()=>showNotice({type:'info',title:'JARVIS 3D',message:diagnostic+'\nBağlantı: '+connection.mode+' / '+connection.state+(connection.error?'\n'+connection.error:'')})},
    {label:'Kapat',click:()=>{if(managed)sendParent('hide');else app.quit();}}
  ]).popup({window:win});});
  await win.loadURL('jarvisdemo://local/index.html');
  if(managed){
    if(parentWire.destroyed)throw Error('JARVIS IPC baglantisi kapandi.');
    stopParent=attachParent(parentWire,publishState,()=>app.quit(),officeRPC.reply,showNativeChat);
  }
}).catch(e=>{dialog.showErrorBox('JARVIS 3D',String(e));app.quit();});
app.on('before-quit',()=>{clearInterval(coachTimer);officeRPC.clear('JARVIS Kapanıyor.');parentWire?.destroy();});
app.on('window-all-closed',()=>app.quit());
