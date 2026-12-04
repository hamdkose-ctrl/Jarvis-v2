const {contextBridge,ipcRenderer,webUtils}=require('electron');
contextBridge.exposeInMainWorld('desktopDemo',{pointerHit:hit=>ipcRenderer.send('demo:pointer-hit',hit),onPointerProbe:fn=>ipcRenderer.on('demo:pointer-probe',(_event,point)=>fn(point)),onHidden:fn=>ipcRenderer.on('demo:surface-hidden',()=>fn()),
 onNotice:fn=>ipcRenderer.on('demo:notice',(_e,request)=>fn(request)),noticeAnswer:(id,response)=>ipcRenderer.send('demo:notice-answer',id,response),
 onPresentation:fn=>ipcRenderer.on('demo:presentation',(_event,info)=>fn(info)),
 workspaceQuick:args=>ipcRenderer.invoke('demo:workspace-quick',args),
 onHUDCaption:fn=>ipcRenderer.on('demo:hud-caption',(_event,data)=>fn(data)),
 onHUD:fn=>ipcRenderer.on('demo:hud',(_event,open)=>fn(open)),closeHUD:()=>ipcRenderer.send('demo:hud-close'),hudAction:kind=>ipcRenderer.send('demo:hud-action',kind),workspace:kind=>ipcRenderer.send('demo:workspace',kind),tools:()=>ipcRenderer.send('demo:tools'),ready:()=>ipcRenderer.send('demo:ready'),talk:()=>ipcRenderer.send('demo:talk'),
 onJarvisState:fn=>ipcRenderer.on('demo:jarvis-state',(_event,state)=>fn(state)),
 setDanceLayout:wide=>ipcRenderer.send('demo:dance-layout',wide===true),onLayout:fn=>ipcRenderer.on('demo:layout-info',(_event,info)=>fn(info)),
 startDrag:()=>ipcRenderer.send('demo:drag-start'),moveDrag:()=>ipcRenderer.send('demo:drag-move'),endDrag:()=>ipcRenderer.send('demo:drag-end'),menu:()=>ipcRenderer.send('demo:menu'),status:s=>ipcRenderer.send('demo:status',String(s)),onMotion:fn=>ipcRenderer.on('demo:motion',(_event,id)=>fn(id))
});

// Native files from Explorer only: no renderer-facing filesystem API.
window.addEventListener('dragover',e=>{if(Array.from(e.dataTransfer?.types||[]).includes('Files')){e.preventDefault();e.dataTransfer.dropEffect='copy';}},true);
window.addEventListener('drop',e=>{
 if(!Array.from(e.dataTransfer?.types||[]).includes('Files'))return;
 e.preventDefault();e.stopPropagation();if(!e.isTrusted)return;
 const paths=Array.from(e.dataTransfer.files).slice(0,11).map(f=>webUtils.getPathForFile(f)).filter(Boolean);
 if(paths.length)ipcRenderer.send('demo:file-drop',paths);
},true);
