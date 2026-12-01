"""V49 phone web camera transport. Pixels belong only to existing camera_bridge."""
import base64
import binascii
import hashlib
import io
import re
import threading
import time
from urllib.parse import urlsplit
from modules import camera_bridge

DEVICE = 'phone-web'
TTL = 6.0
MAX_BODY = 160_000
_LOCK = threading.RLock()
# One transient lease per authenticated owner, never a second image store.
_LEASES = {}


def secure_origin(peer, origin, host, endpoint):
    import ipaddress
    try:
        url = urlsplit(endpoint or '')
        return (ipaddress.ip_address(peer).is_loopback and url.scheme == 'https'
                and bool(url.hostname) and url.hostname.endswith('.ts.net')
                and not url.username and not url.password and url.port in (None, 443)
                and url.path in ('', '/') and not url.query and not url.fragment
                and origin == 'https://' + url.netloc and isinstance(host,str)
                and urlsplit('//'+host).hostname in (url.hostname, '127.0.0.1', 'localhost'))
    except (ValueError, TypeError):
        return False


def _stop(owner):
    lease = _LEASES.pop(owner, None)
    if lease:
        lease[2].cancel()
        camera_bridge.local_disable(owner, DEVICE)


def _expire(owner, generation):
    with _LOCK:
        lease = _LEASES.get(owner)
        if lease and lease[3] is generation:
            _stop(owner)


def _renew(owner, identity):
    previous = _LEASES.get(owner)
    if previous:
        previous[2].cancel()
    generation = object()
    timer = threading.Timer(TTL, _expire, args=(owner, generation))
    timer.daemon = True
    _LEASES[owner] = (identity, time.monotonic()+TTL, timer, generation)
    timer.start()


def clear():
    with _LOCK:
        for owner in list(_LEASES):
            _stop(owner)


def _current(owner):
    lease = _LEASES.get(owner)
    if lease and time.monotonic() >= lease[1]:
        _stop(owner)
        return None
    return lease


def _jpeg(value):
    from PIL import Image
    if not isinstance(value, str) or len(value)>140_000:
        raise ValueError('Geçersiz kamera karesi.')
    try:
        raw = base64.b64decode(value, validate=True)
        with Image.open(io.BytesIO(raw), formats=['JPEG']) as img:
            w,h = img.size
            if not (1<=w<=640 and 1<=h<=640 and w*h<=307200):
                raise ValueError('Kamera boyutu geçersiz.')
            img.load()
            # Strip metadata and guarantee bounded JPEG on the desktop IPC.
            out=io.BytesIO();img.convert('RGB').save(out,format='JPEG',quality=65)
            data=out.getvalue()
            if len(data)>120_000:raise ValueError('Kamera karesi çok büyük.')
            return data,w,h
    except (OSError, binascii.Error, Image.DecompressionBombError) as exc:
        raise ValueError('Geçersiz JPEG.') from exc


def handle(owner, token, payload):
    if not isinstance(payload,dict):raise ValueError('Geçersiz kamera isteği.')
    op=payload.get('op');sid=payload.get('session')
    if not isinstance(sid,str) or not re.fullmatch(r'[a-f0-9]{32}',sid):raise ValueError('Geçersiz oturum.')
    if op not in ('start','frame','stop') or set(payload)!=({'op','session','jpeg'} if op=='frame' else {'op','session'}):raise ValueError('Geçersiz kamera işlemi.')
    identity=(hashlib.sha256(token.encode()).digest(),sid)
    with _LOCK:
        current=_current(owner)
        if op=='start':
            if current:raise PermissionError('Bu profilin kamera paylaşımı zaten açık.')
            camera_bridge.local_enable(owner,DEVICE);_renew(owner,identity)
        elif not current or current[0]!=identity:
            if op=='stop':return {'ok':True}
            raise PermissionError('Kamera paylaşım oturumu kapalı.')
        elif op=='stop':_stop(owner)
        else:
            raw,w,h=_jpeg(payload['jpeg'])
            camera_bridge.submit_frame(owner,DEVICE,raw,transport='jpeg',width=w,height=h)
            _renew(owner,identity)
        return {'ok':True}


def preview(owner):
    with _LOCK:
        if not _current(owner):return {'active':False,'image':None}
        raw=camera_bridge.frame_bytes(owner,DEVICE,max_age=3.0)
        return {'active':True,'image':'data:image/jpeg;base64,'+base64.b64encode(raw).decode('ascii') if raw else None}
