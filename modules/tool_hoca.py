"""Hoca görünümü sözleşmesi; ders komutlarının sahibi Brain/Core typed yoludur."""
from modules.diagnostics import record_failure as _record_failure


def status():
    try:
        from modules import hoca
        if not all(callable(getattr(hoca,name,None)) for name in ('start','control_typed','snapshot')):
            raise ValueError('Hoca girişi bulunamadı.')
        return {'state': 'ready', 'detail': 'Hoca typed ders girişleri mevcut; ders komutları Brain/Core üzerinden yürütülür.'}
    except Exception:
        _record_failure('modules/tool_hoca.py:status')
        return {'state': 'error', 'detail': 'Hoca aracı bulunamadı.'}


def cancel():
    return {'cancelled': False, 'detail': 'Bu sözleşme ayrı bir arka plan işi başlatmaz.'}


CONTRACT = {
    'id': 'hoca', 'name': 'Hoca', 'area': 'egitim', 'icon': 'book',
    'actions': [
        {'id': 'snapshot', 'name': 'Ders görünümü', 'desc': 'Mevcut Hoca profil görünümü; yeni model çağrısı yoktur.',
         'class': 'read', 'params': {'enabled': 'bool', 'now': 'float'}},
    ],
    'status': status, 'cancel': cancel,
}
