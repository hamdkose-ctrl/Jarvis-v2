"""Read-only installation integrity check. Does not exercise the live engine."""
from pathlib import Path
import hashlib, json, os, sys
from install import install, blob, WORLD_MAP_BASE
HERE=Path(__file__).resolve().parent.parent

def verify_files(target):
    expected=json.loads((HERE/'backend'/'ui_manifest.json').read_text(encoding='utf-8'))
    for rel,digest in expected.items():
        for base in (HERE,target):
            p=base/rel
            if not p.is_file() or hashlib.sha256(p.read_bytes()).hexdigest()!=digest:
                raise ValueError('Eksik/farkli dosya: '+str(p))
    for base in (HERE,target):
        p=base/'world-map.js'
        if not p.is_file() or blob(p.read_bytes().replace(b'\r\n',b'\n'))!=WORLD_MAP_BASE and blob(p.read_bytes())!=WORLD_MAP_BASE:
            raise ValueError('Dunya haritasi eksik/farkli: '+str(p))
    for name,version in json.loads((HERE/'package.json').read_text())['dependencies'].items():
        p=target/'node_modules'/name/'package.json'
        if not p.is_file() or json.loads(p.read_text(encoding='utf-8')).get('version')!=version:
            raise ValueError('Bagimlilik eksik/farkli: '+name)
    if not (target/'node_modules/electron/dist/electron.exe').is_file():
        raise ValueError('Electron Windows calistiricisi eksik.')
    if not (target/'node_modules/three/build/three.module.js').is_file():
        raise ValueError('Three.js modul dosyasi eksik.')
    print('Arayuz dosyalari ve bagimliliklar dogrulandi.')

if __name__=='__main__':
    try:
        if len(sys.argv)>1:root=sys.argv[1]
        else:
            from tkinter import Tk,filedialog
            w=Tk();w.withdraw();root=filedialog.askdirectory(title='Gercek Jarvis-v2 kaynak klasorunu sec');w.destroy()
        if not root:raise ValueError('Kaynak klasoru secilmedi.')
        install(root,verify_only=True)
        verify_files(Path(os.environ['LOCALAPPDATA'])/'Jarvis'/'live3d')
        print('KURULUM BUTUNLUGU: PASS (canli Windows kabul testi degildir)')
    except Exception as e:
        print('KURULUM BUTUNLUGU: FAIL -',e);sys.exit(1)
