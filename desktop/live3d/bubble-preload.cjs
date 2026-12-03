const {contextBridge,ipcRenderer}=require('electron');
contextBridge.exposeInMainWorld('jarvisCaption',{action:(action,value)=>{if(['dismiss','disable','hold'].includes(action))ipcRenderer.send('demo:coach',action,value);},onText:fn=>ipcRenderer.on('demo:caption',(_e,text,kind)=>fn(text,kind))});
