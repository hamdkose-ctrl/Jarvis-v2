const {contextBridge,ipcRenderer,webUtils}=require('electron');
let dropHandler=null;
const deliverDrop=result=>{try{dropHandler?.(result);}catch{}};
contextBridge.exposeInMainWorld('workspaceDemo',{onHidden:fn=>ipcRenderer.on('demo:surface-hidden',()=>fn()),present:kind=>ipcRenderer.send('demo:page-presented',kind),onState:fn=>ipcRenderer.on('demo:workspace-state',(_e,state)=>fn(state)),chat:args=>ipcRenderer.invoke('demo:chat',args),chatPick:owner=>ipcRenderer.invoke('demo:chat-pick',owner),talk:()=>ipcRenderer.invoke('demo:workspace-talk'),onDisconnect:fn=>ipcRenderer.on('demo:workspace-disconnected',()=>fn()),route:kind=>ipcRenderer.invoke('demo:workspace-route',kind),studyLink:url=>ipcRenderer.invoke('demo:study-link',url),daily:args=>ipcRenderer.invoke('demo:daily',args),study:args=>ipcRenderer.invoke('demo:study',args),request:args=>ipcRenderer.invoke('demo:files',args),pick:(owner,kind)=>ipcRenderer.invoke('demo:files-pick',owner,kind),onOpen:fn=>ipcRenderer.on('demo:workspace-open',(_e,data)=>fn(data)),onDrop:fn=>{dropHandler=typeof fn==='function'?fn:null;}});
const hasFiles=event=>Array.from(event.dataTransfer?.types||[]).includes('Files');
const setDropActive=active=>document.documentElement.classList.toggle('file-drop-active',active);
window.addEventListener('dragover',event=>{if(!hasFiles(event))return;event.preventDefault();event.dataTransfer.dropEffect='copy';setDropActive(true);},true);
window.addEventListener('dragleave',event=>{if(!event.relatedTarget)setDropActive(false);},true);
window.addEventListener('drop',event=>{
 if(!hasFiles(event))return;
 event.preventDefault();event.stopPropagation();setDropActive(false);
 const paths=[];
 for(const file of Array.from(event.dataTransfer?.files||[])){
  try{const path=webUtils.getPathForFile(file);if(path)paths.push(path);}catch{}
 }
 if(!paths.length){deliverDrop({ok:false,error:'Dosya yolu okunamadı.'});return;}
 ipcRenderer.invoke('demo:workspace-drop',paths)
  .then(deliverDrop)
  .catch(error=>deliverDrop({ok:false,error:String(error.message||error)}));
},true);
