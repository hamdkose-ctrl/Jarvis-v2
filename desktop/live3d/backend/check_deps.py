"""Verify actual runtime files, optionally remove only broken dependency folders."""
import json
import os
import shutil
import stat
import subprocess
import sys
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
REQUIRED = {'electron': ('dist/electron.exe',), 'three': ('build/three.module.js',)}


def issues(target, versions):
    broken = {}
    for name, files in REQUIRED.items():
        package = target / 'node_modules' / name
        problems = []
        try:
            actual = json.loads((package / 'package.json').read_text(encoding='utf-8'))['version']
            if actual != versions[name]:
                problems.append(f'Surum: {actual}, beklenen: {versions[name]}')
        except (OSError, ValueError, KeyError, TypeError):
            problems.append('package.json eksik veya okunamadi')
        for rel in files:
            file = package / rel
            if not file.is_file() or file.stat().st_size == 0:
                problems.append(f'Eksik veya bos: {file}')
        if problems:
            broken[name] = problems
    return broken


def linked(path):
    s = path.lstat()
    return path.is_symlink() or bool(getattr(s, 'st_file_attributes', 0) & getattr(stat, 'FILE_ATTRIBUTE_REPARSE_POINT', 1024))


def repair(target, broken):
    modules = target / 'node_modules'
    if not modules.exists():
        return
    if linked(modules):
        raise ValueError(f'Baglanti olan klasor silinmedi: {modules}')
    for name in broken:
        if name not in REQUIRED:
            raise ValueError('Beklenmeyen bagimlilik')
        path = modules / name
        if not path.exists() and not path.is_symlink():
            continue
        if linked(path) or not path.is_dir():
            raise ValueError(f'Guvenli olmayan paket klasoru silinmedi: {path}')
        print(f'Yalniz eksik bagimlilik yeniden kurulacak: {name}', flush=True)
        shutil.rmtree(path)


def install_dependencies(target):
    """Reuse healthy packages. Explicitly run Electron's binary installer if required."""
    target=Path(target)
    versions=json.loads((target/'package.json').read_text(encoding='utf-8'))['dependencies']
    broken=issues(target,versions)
    if not broken:
        return
    npm=shutil.which('npm.cmd') or shutil.which('npm')
    node=shutil.which('node')
    if not npm or not node:
        raise ValueError('Node.js LTS (node ve npm) gerekli.')
    env=os.environ.copy()
    env.pop('ELECTRON_SKIP_BINARY_DOWNLOAD',None)
    env.pop('ELECTRON_RUN_AS_NODE',None)
    def run(args):
        subprocess.run(args,cwd=target,env=env,check=True,timeout=600)
    # Check the installed package version before deciding whether to rerun npm.
    def correct(name):
        try:
            return json.loads((target/'node_modules'/name/'package.json').read_text(encoding='utf-8'))['version']==versions[name]
        except (OSError,ValueError,KeyError,TypeError):
            return False
    reinstall={name:reason for name,reason in broken.items()
               if name!='electron' or not correct(name)}
    if reinstall:
        repair(target,reinstall)
        run([npm,'install','--no-audit','--no-fund','--ignore-scripts=false'])
    broken=issues(target,versions)
    if 'electron' in broken and correct('electron'):
        installer=target/'node_modules/electron/install.js'
        if not installer.is_file():
            raise ValueError('Electron ikili dosya kurulum betigi bulunamadi: '+str(installer))
        run([node,str(installer)])
    broken=issues(target,versions)
    if broken:
        raise ValueError('Bagimlilik kurulumu tamamlanamadi: '+str(broken))


def main():
    target = Path(os.environ['LOCALAPPDATA']) / 'Jarvis' / 'live3d'
    versions = json.loads((BASE / 'package.json').read_text(encoding='utf-8'))['dependencies']
    broken = issues(target, versions)
    for name, problems in broken.items():
        for problem in problems:
            print(f'{name}: {problem}', flush=True)
    if '--repair' in sys.argv:
        repair(target, broken)
        return 0
    if broken:
        return 1
    print('Electron ve Three.js: surum ve calisma dosyalari dogrulandi.')
    return 0


if __name__ == '__main__':
    try:
        sys.exit(main())
    except Exception as exc:
        print('BAGIMLILIK KONTROL HATASI:', exc)
        sys.exit(2)
