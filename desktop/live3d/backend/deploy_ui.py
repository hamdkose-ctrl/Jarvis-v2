"""Install only the verified runtime manifest, never copy arbitrary extraction files."""
from pathlib import Path
import hashlib,json,os,sys
from release_guard import atomic
from modules.source_sync import blob_sha as blob
from .check_deps import issues, install_dependencies
HERE=Path(__file__).resolve().parent.parent
PROJECT=HERE.parents[1]

def digest(data):return hashlib.sha256(data).hexdigest()

def payload(base=HERE, *, map_required=False, map_source=None):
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
        # Read the one tracked map source; never mutate the checkout or use a stale generated copy.
        source = Path(map_source) if map_source is not None else PROJECT/'webui/home-console-map.js'
        files['world-map.js'] = source.read_bytes()
        if not files['world-map.js']:raise ValueError('Dunya haritasi kaynagi bos.')
    return files

def deploy(target,base=HERE, *, map_source=None):
    files=payload(base,map_required=True,map_source=map_source)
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


def runtime_target():
    return Path(os.environ['LOCALAPPDATA'])/'Jarvis'/'live3d'


def verify_dependencies(target):
    versions=json.loads((HERE/'package.json').read_text(encoding='utf-8'))['dependencies']
    broken=issues(target,versions)
    if broken:
        raise ValueError('Masaustu bagimliliklari eksik; kurulum.bat --desktop-only calistirin. '+str(broken))


def setup(target=None):
    """Explicit installer only. Normal startup never runs npm or downloads packages."""
    target=runtime_target() if target is None else Path(target)
    deploy(target)
    install_dependencies(target)
    verify_dependencies(target)


if __name__=='__main__':
    try:
        if sys.argv[1:] != ['--install']:
            raise ValueError('kurulum.bat --desktop-only kullanin.')
        setup()
    except Exception as exc:
        print('MASAUSTU KURULUMU BASARISIZ:',exc,flush=True)
        sys.exit(1)
