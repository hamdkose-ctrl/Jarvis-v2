"""Real module integration, with device and provider operations mocked."""
import sys
import threading
import time
import tempfile
import concurrent.futures
from uuid import uuid4
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock,patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import test_privacy_voice_and_pending
import types
from unittest.mock import MagicMock
if 'pyautogui' not in sys.modules:
    stub = types.ModuleType('pyautogui')
    stub.__getattr__ = lambda attr: MagicMock()
    sys.modules['pyautogui'] = stub
import main,web
# Study reads now use the typed Core path; the old _study_intent semantic
# parser is physically retired. This smoke exercises the real dispatch seam.
from modules import brain_core_map, brain_core_wire, brain_entry, brain_model_understanding
from modules import core_brain_adapter, engine_intents, engine_tools, requests_state
assert not hasattr(main._runtime, '_study_intent')
plan = brain_core_map.core_plan('study.read', {'view':'plan'})
assert plan == ('study_read', {'view':'plan'})
with patch('modules.requests_state.check'), \
     patch.object(engine_tools, 'study_read', return_value='DERS PROGRAMI') as reader:
    assert engine_intents.dispatch(main._runtime, *plan,
                                   'ders programımı göster', 'ders programımı göster') == 'DERS PROGRAMI'
reader.assert_called_once_with(main._runtime, 'plan')

home=main.pc_profile()
people={name:SimpleNamespace(name=name,slug=name.lower()) for name in ('Hamdi','Ebru')}
with patch.object(main,'profile',people['Hamdi']),patch.object(main,'match_user',side_effect=lambda name:name if name in people else None),patch.object(main,'_get_profile',side_effect=lambda name:people[name]):
    def request(name, action):
        with main.as_user(name):
            main._session().pending_confirm=action
            time.sleep(.02)
            assert main.profile.name==name
            return main._session().pending_confirm
    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
        a=pool.submit(request,'Hamdi','shutdown');b=pool.submit(request,'Ebru','message')
        assert a.result()=='shutdown' and b.result()=='message'
    assert main.profile.name=='Hamdi'
    assert main._sessions.for_owner('hamdi').pending_confirm=='shutdown'
    assert main._sessions.for_owner('ebru').pending_confirm=='message'

with patch.object(web.study,'add_async',return_value={'ok':True}) as add:
    assert web.bridge.study_add_path('example.txt')=={'ok':True}
    assert add.call_args.args[0] is web._p()

from modules import brain_core_map, main_documents, nxapi
document=Mock();document.is_file.return_value=True;document.__str__=Mock(return_value='example.txt')
with tempfile.TemporaryDirectory() as folder:
    path=Path(folder)/'example.txt';path.write_text('x',encoding='utf8')
    with patch.object(nxapi,'allowed',return_value=document),patch.object(main.docs,'summarize',return_value='Belge özeti'):
        selection=brain_core_map.file_selection('ozet',[str(path)])
        assert 'Belge özeti' in main_documents.execute_file_selection(main,selection)
        assert main._session().last_doc[0]=='Belge özeti'
print('Real integration: concurrent engine profiles, study page dispatch and document actions passed')

from modules.session_state import SessionStore


def user_turn(text, source):
    runtime = main._runtime
    owner = runtime.profile.slug
    rid = "maintenance-" + uuid4().hex
    assert requests_state.register(owner, rid)
    with requests_state.activate(owner, rid), patch.object(runtime, "_cur_source", source), \
         patch.object(brain_model_understanding, "propose", return_value=None):
        payload = brain_entry.prepare_json(runtime, owner=owner, request_id=rid, text=text, source=source)
        result = core_brain_adapter.handoff_json(runtime, payload, runtime.handle, text)
    return brain_core_wire.decode_result(result, owner=owner, request_id=rid)


# These checks use fresh sessions, not the pending approvals from the concurrency fixture.
with patch.object(main, '_sessions', SessionStore()):
    # A bounded close starts with a fresh spoken reply and bypasses PC guidance.
    main._session().speech_override = 'Eski telefon çevirisi'
    from modules import pc_guide
    with patch.object(main, '_close_jarvis', return_value='kapandı') as close, patch.object(pc_guide, 'handle', return_value='Rehber devam ediyor') as guide:
        assert user_turn("Jarvis'i kapat", "yazı")['output'] == 'kapandı'
        assert main._session().speech_override is None
        close.assert_called_once()
        guide.assert_not_called()
    with patch.object(main, '_close_jarvis') as close:
        result = user_turn("Jarvis'i kapat", "telefon")
        assert result['feedback']['result_status'] in {'failed', 'needs_input'}
        assert result['job_id'] is None
        close.assert_not_called()
    print('Motor: önceki sesli kısa yanıt temizliği, rehberlikten bağımsız kapatma ve telefon kapatma sınırı geçti.')

    from modules import brain_precedence
    assert not hasattr(main._runtime, '_extra_commands')
    assert not hasattr(main._runtime, '_planner_command')
    assert not hasattr(main._runtime, '_user_controls')
    with patch.dict(main.profile.data, {'macros': {
            'özel deneme komutu': {'actions': ['saat kaç']}}}), \
         patch.object(main, '_macro_run', return_value='kısayol çalıştı') as run:
        assert brain_precedence.claim(main._runtime, 'özel deneme komutu') == (
            'macro_run', 'kısayol çalıştı')
        assert brain_precedence.claim(main._runtime, 'özel deneme komutu?') is None
        run.assert_called_once_with('özel deneme komutu')
    print('Motor: tam kayıtlı kısayol tek sahibinden çalışır; ham semantic cascade kapalı.')

people = {name: SimpleNamespace(name=name, slug=name.lower()) for name in ('Hamdi', 'Ebru', 'Can')}
with patch.object(main, 'profile', people['Hamdi']), patch.object(main, '_guest', None), patch.object(main, '_home', None), patch.object(main, 'match_user', side_effect=lambda name: name if name in people else None), patch.object(main, '_get_profile', side_effect=lambda name: people[name]):
    with main.as_user('Ebru'):
        assert main.pc_profile() is people['Hamdi']
        with main.as_user('Can'):
            assert main.profile is people['Can']
            assert main.pc_profile() is people['Hamdi']
        assert main.profile is people['Ebru']
        try:
            with main.as_user('Hamdi'):
                assert main.pc_profile() is people['Hamdi']
                raise RuntimeError('nested callback failed')
        except RuntimeError:
            pass
        assert main.profile is people['Ebru']
        assert main.pc_profile() is people['Hamdi']
        assert main._llm.current_user() == 'ebru'
    assert main.profile is people['Hamdi']
    assert main._guest is None and main._home is None
    assert main._llm.current_user() == 'hamdi'
print('İç içe kullanıcı bağlamları: PC kimliği, konuk geri dönüşü ve hata sonrası model bağlamı korundu.')
