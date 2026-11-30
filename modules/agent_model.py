"""Worker-only model preferences; never grants a provider/data/billing permission."""
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import replace
import re

PROVIDERS = frozenset({'auto','gemini','groq','cloudflare','ollama'})
_SCOPE = ContextVar('jarvis_specialist_model', default=None)
WORKER_PROFILES = frozenset({'long_worker','public_research','vision','local_only'})


def validate(value):
    if not isinstance(value,dict) or set(value)!={'provider','model'}:
        raise ValueError('Uzman model tercihi geçersiz.')
    provider,model=value['provider'],value['model']
    if not isinstance(provider,str) or provider not in PROVIDERS:
        raise ValueError('Kayıtlı yerel veya ücretsiz sağlayıcı seçilmeli.')
    if not isinstance(model,str) or len(model)>160 or (model and not re.fullmatch(r'[\w./:@+-]+',model)):
        raise ValueError('Model kimliği geçersiz.')
    if provider=='auto' and model:
        raise ValueError('Kesin model için sağlayıcı seçilmeli.')
    return {'provider':provider,'model':model}


@contextmanager
def worker_scope(owner,specialist):
    from modules import team_center
    preference=None
    if isinstance(specialist,dict) and isinstance(specialist.get('id'),str) and owner:
        match=next((m for m in team_center.members(owner) if m['id']==specialist['id']),None)
        if match is not None and 'model_preference' in match:
            value=validate(match['model_preference'])
            if value['provider']!='auto':preference=(owner,value)
    token=_SCOPE.set(preference)
    try:yield
    finally:_SCOPE.reset(token)


def plan(request, original):
    """Narrow the existing allowed candidates; never invent a route or bypass policy."""
    scope=_SCOPE.get()
    if scope is None or request.profile not in WORKER_PROFILES:
        return original(request)
    owner,choice=scope
    if request.owner!=owner:
        raise PermissionError('Uzman model bağlamı başka kullanıcıya ait.')
    if not request.needs_call:return original(request)
    provider,model=choice['provider'],choice['model']
    # Exclude other native candidates BEFORE local deferral. Keep existing
    # exclusions, explicit connections, provenance, selection mode and quotas.
    narrowed=replace(request,exclude_providers=request.exclude_providers | (PROVIDERS-{'auto',provider}))
    result=original(narrowed)
    allowed=tuple(s for s in result.candidates+result.alternatives
                  if s.provider==provider and not s.connection_id and (not model or s.model==model))
    skipped=result.skipped
    if not allowed:
        skipped=skipped+({'provider':provider,'reason_code':'SPECIALIST_MODEL_UNAVAILABLE','reason':'Uzmanın seçtiği model mevcut izinli rotada hazır değil.'},)
    return replace(result,candidates=allowed[:2],alternatives=allowed[2:],deferred_local=False,skipped=skipped)
