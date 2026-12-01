"""Read-only verification of the deployed UI against the tracked checkout."""
from pathlib import Path
import sys
from .deploy_ui import payload, runtime_target, verify_dependencies

def verify_files(target):
    target=Path(target)
    for rel,data in payload(map_required=True).items():
        path=target/rel
        if not path.is_file() or path.read_bytes()!=data:
            raise ValueError('Eksik/farkli dosya: '+str(path))
    verify_dependencies(target)
    print('Arayuz dosyalari ve bagimliliklar dogrulandi.')

if __name__=='__main__':
    try:
        verify_files(runtime_target())
        print('KURULUM BUTUNLUGU: PASS (canli Windows kabul testi degildir)')
    except Exception as e:
        print('KURULUM BUTUNLUGU: FAIL -',e)
        sys.exit(1)
