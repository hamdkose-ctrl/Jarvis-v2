const {contextBridge,ipcRenderer}=require('electron');
contextBridge.exposeInMainWorld('jarvisCaption',{onText:fn=>ipcRenderer.on('demo:caption',(_e,text,kind)=>fn(text,kind))});
