'use strict';
const {contextBridge,ipcRenderer}=require('electron');
contextBridge.exposeInMainWorld('jarvisOffice',{onHidden:fn=>ipcRenderer.on('demo:surface-hidden',()=>fn()),
 map:()=>ipcRenderer.invoke('demo:office-map'),
 download:args=>ipcRenderer.invoke('demo:office-download',args),
 request:(op,args)=>ipcRenderer.invoke('demo:office-request',op,args),
 onDisconnected:fn=>ipcRenderer.on('demo:office-disconnected',()=>fn())
});
