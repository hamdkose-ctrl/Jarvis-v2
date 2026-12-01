"""Owner-scoped specialist report destinations under the existing delivery root.

No worker or authorization is created here. Writer keeps its Core approval,
file-resource claim, atomic publication, and result receipt.
"""
from __future__ import annotations
from pathlib import Path
import re
import stat

_ID = re.compile(r'[a-z][a-z0-9_-]{0,39}\Z')
_OWNER = re.compile(r'[\w-]{1,100}\Z')


def _directory(path):
    """Reject symbolic links/junctions and ordinary files, including dangling links."""
    try:
        info = path.lstat()
    except FileNotFoundError:
        return
    if (not stat.S_ISDIR(info.st_mode)
            or getattr(info, 'st_file_attributes', 0) & 0x400):
        raise PermissionError('Çalışma klasörü bağlantı veya yönlendirme olamaz.')


def root_for(owner, specialist=None):
    from modules import nxapi
    if not isinstance(owner, str) or not _OWNER.fullmatch(owner):
        raise ValueError('Çalışma alanı sahibi geçersiz.')
    if specialist is not None and (not isinstance(specialist, str) or not _ID.fullmatch(specialist)):
        raise ValueError('Uzman kimliği geçersiz.')
    files = Path(nxapi.FILES_DIR)
    base = files / 'Jarvis Görevler'
    home = base / owner
    parts = [files, base, home]
    if specialist is not None:
        parts.extend([home / 'Ajanlar', home / 'Ajanlar' / ('uzman-' + specialist)])
    # A Windows Known Folder's ancestors can be redirected by the OS; the
    # existing FILES_DIR is the anchor, not an arbitrary renderer-supplied path.
    for part in parts:
        _directory(part)
    root = parts[-1]
    root.mkdir(parents=True, exist_ok=True)
    for part in parts:
        _directory(part)
    if root.resolve() != files.resolve().joinpath(*root.relative_to(files).parts):
        raise PermissionError('Çalışma alanı beklenen teslim dizininden farklı.')
    return root


def writer_root(owner, task):
    """Resolve attribution from the approved job's stored step, not model input.

    Called only AFTER require_writer_execution. Missing historical attribution
    retains the old owner output root; invalid attribution never redirects a write.
    """
    from modules import goal_executor
    identity = task.get('execution', {})
    if identity.get('owner') != owner or identity.get('task_id') != task.get('id'):
        raise PermissionError('Rapor görevinin kimliği eşleşmiyor.')
    job = goal_executor.read_job(owner, identity['job_id'])
    if not isinstance(job, dict) or job.get('owner') != owner or job.get('id') != identity['job_id']:
        raise PermissionError('Raporun görev kaydı bulunamadı.')
    rows = [s for s in job.get('steps', []) if s.get('id') == task['id'] and s.get('tool') == 'writer'
            and s.get('input') == task.get('input') and s.get('state') == 'running']
    if len(rows) != 1:
        raise PermissionError('Raporun çalışan adımı eşleşmiyor.')
    specialist = rows[0].get('specialist')
    if specialist is None:
        return root_for(owner)
    if not isinstance(specialist, dict) or not isinstance(specialist.get('id'), str) or not _ID.fullmatch(specialist['id']):
        raise ValueError('Raporun kayıtlı uzmanı geçersiz.')
    if job.get('preferred_specialist') not in (None, specialist['id']):
        raise PermissionError('Raporun seçilen uzmanı eşleşmiyor.')
    return root_for(owner, None if specialist['id'] == 'jarvis' else specialist['id'])


def open_workspace(owner, specialist):
    from modules import nxapi, team_center
    if not isinstance(specialist, str) or not _ID.fullmatch(specialist) or specialist == 'jarvis':
        raise ValueError('Geçerli uzman seçilmeli.')
    if not any(m.get('id') == specialist for m in team_center.members(owner)):
        raise ValueError('Uzman bu kullanıcıya ait değil.')
    root = root_for(owner, specialist)
    if not nxapi.open_path(str(root)):
        raise OSError('Çalışma klasörü açılamadı.')
    return {'message': 'Uzman çalışma klasörü açıldı.', 'relative': 'Jarvis Görevler/' + owner + '/Ajanlar/uzman-' + specialist}
