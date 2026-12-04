const {contextBridge,ipcRenderer}=require('electron');
contextBridge.exposeInMainWorld('jarvisPhone',{onHidden:fn=>ipcRenderer.on('demo:surface-hidden',()=>fn()),request:args=>ipcRenderer.invoke('demo:phone',args),onDisconnected:fn=>ipcRenderer.on('demo:phone-disconnected',()=>fn())});
