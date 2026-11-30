const {contextBridge,ipcRenderer}=require('electron');
contextBridge.exposeInMainWorld('jarvisSettings',{request:args=>ipcRenderer.invoke('demo:settings',args),local:args=>ipcRenderer.invoke('demo:settings-local',args),onDisconnected:fn=>ipcRenderer.on('demo:settings-disconnected',()=>fn()),onConnected:fn=>ipcRenderer.on('demo:settings-connected',()=>fn())});
