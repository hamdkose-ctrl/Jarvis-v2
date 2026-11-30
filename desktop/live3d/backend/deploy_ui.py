"""Install only the verified runtime manifest, never copy arbitrary extraction files."""
from pathlib import Path
import hashlib,json,os,sys
from install import atomic,blob,WORLD_MAP_BASE
HERE=Path(__file__).resolve().parent.parent

def digest(data):return hashlib.sha256(data).hexdigest()

def payload(base=HERE, *, map_required=False):
    base=Path(base).resolve()
    manifest=json.loads((base/'backend/ui_manifest.json').read_text(encoding='utf-8'))
    if not isinstance(manifest,dict) or not manifest:raise ValueError('Arayuz manifesti gecersiz.')
    files={}
    for rel,expected in manifest.items():
        path=(base/rel).resolve()
        if Path(rel).is_absolute() or base not in path.parents or not path.is_file():raise ValueError('Gecersiz veya eksik dosya: '+rel)
        data=path.read_bytes()
        if digest(data)!=expected:raise ValueError('Paket dosyasi farkli: '+rel)
        files[rel]=data
    if map_required:
        data=(base/'world-map.js').read_bytes()
        if WORLD_MAP_BASE not in (blob(data),blob(data.replace(b'\r\n',b'\n'))):raise ValueError('Dunya haritasi kaynak dogrulamasi basarisiz. Once BAGLA.bat calistirin.')
        files['world-map.js']=data
    return files

def deploy(target,base=HERE):
    files=payload(base,map_required=True)
    target=Path(target).resolve()
    # Check every target before touching any runtime file.
    destinations={rel:(target/rel).resolve() for rel in files}
    if any(target not in path.parents for path in destinations.values()):raise ValueError('Kurulum hedefi disina yonlendiren dosya var.')
    count=0
    for rel,data in files.items():
        path=destinations[rel];path.parent.mkdir(parents=True,exist_ok=True)
        if path.is_file() and path.read_bytes()==data:continue
        atomic(path,data);count+=1
    for rel,data in files.items():
        if destinations[rel].read_bytes()!=data:raise ValueError('Kurulu dosya dogrulanamadi: '+rel)
    print(f'Arayuz: {len(files)} dosya dogrulandi, {count} dosya yenilendi.')
    return count

if __name__=='__main__':
    try:
        if '--check-package' in sys.argv: print(f'Paket: {len(payload())} dosya dogrulandi.')
        else:deploy(Path(os.environ['LOCALAPPDATA'])/'Jarvis/live3d')
    except Exception as exc:
        print('ARAYUZ KURULUMU BASARISIZ:',exc);sys.exit(1)
