const {contextBridge,ipcRenderer}=require('electron');
contextBridge.exposeInMainWorld('jarvisPhone',{request:args=>ipcRenderer.invoke('demo:phone',args),onDisconnected:fn=>ipcRenderer.on('demo:phone-disconnected',()=>fn())});
