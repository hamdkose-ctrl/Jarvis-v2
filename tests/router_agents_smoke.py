"""Real desktop/voice/Bridge paths, no live provider or physical OS effects."""
import json
import sys
from pathlib import Path
import tempfile
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import headless_smoke
import main,web
from modules import smart_router,system_doctor,nxapi
from modules.system_control import ApplicationResult
from modules import (
    canonical_planning_queue, canonical_scheduler_dispatch, desktop_agent,
    desktop_uia, goal_executor, model_wait,
)
from test_desktop_agent import FakeUI, action
# Uygulama açma: deterministik canonical kural gerçek sistem adaptörüne ulaşır (model sınıflandırıcısı yok).
with patch.object(main.system_control,'open_application',return_value=ApplicationResult('Paint açık',ok=True)) as launch:
    assert headless_smoke.canonical('paint aç','agents-open-app','app.open',{'app':'paint'}).ok
    launch.assert_called_once_with('paint')
question = 'Hangi uygulamayı açmamı istiyorsun?'
with (patch.object(main.system_control, 'open_application') as launch,
      patch.object(canonical_planning_queue, 'enqueue') as enqueue):
    reply = headless_smoke.canonical('onu aç', 'agents-deictic', question=question)
    assert reply == question
    launch.assert_not_called()
    enqueue.assert_not_called()

with tempfile.TemporaryDirectory() as folder:
    root=Path(folder)
    # Karar 2 Aşama C: the typed ``PC görevi`` sentence is admitted only by the
    # canonical Scheduler, whose Core card is the sole effect approval. The
    # engine keeps the physical composition, so this smoke drives the same
    # engine entrypoint the ``--desktop`` acceptance harness uses.
    with patch.object(desktop_agent,'STORE',root/'desktop'), patch.object(desktop_uia,'DesktopUI',return_value=FakeUI()), patch.object(main._llm,'ask',side_effect=[__import__('json').dumps(action()),__import__('json').dumps({'op':'finish','expect':action()['expect'],'message':'19 doğrulandı'})]):
        answer=desktop_agent.handle(main.profile.slug,'PC görevi: Hesap Makinesi | 12 ile 7 topla',current=lambda:main.profile.slug)
        assert 'Tamamlandı' in answer and '19 doğrulandı' in answer
        assert desktop_agent._load(main.profile.slug)['status'] == 'done'
        assert desktop_agent._load(main.profile.slug)['history'][0]['verified']
        assert main._session().pending_desktop is None
    # At the Bridge the identical sentence never reaches the engine while no
    # canonical Scheduler loop is live: it fails closed without a physical task
    # record instead of using a second admission authority.
    with tempfile.TemporaryDirectory() as gate:
        with patch.object(desktop_agent,'STORE',Path(gate)/'desktop'), patch.object(desktop_agent,'handle') as engine:
            refused=headless_smoke.canonical('PC görevi: Hesap Makinesi | 12 ile 7 topla','agents-desktop-gate')
        engine.assert_not_called()
        assert 'Canonical Scheduler hazır değil' in refused and not (Path(gate)/'desktop').exists()
    with (patch.object(smart_router, '_STORE', root/'router'),
          patch.object(goal_executor, 'STORE', root/'goals'),
          patch.object(nxapi, 'FILES_DIR', root/'files')):
        response = main.handle('router durumu')
        assert '| Sağlayıcı |' in response
        text = 'Test raporu oluştur ve dosyaya kaydet'
        rid = 'agents-nl-plan'
        owner = main.profile.slug
        reply = headless_smoke.canonical(
            text, rid, 'research.search', {'research': {'query': text, 'route': 'PRIVATE'}},
        )
        job_id, _ = canonical_planning_queue._identity(owner, rid)
        assert job_id in reply and 'kuyruğuna' in reply
        plan = {'tasks': [{
            'id': 'report', 'agent': 'writer',
            'input': {'instruction': text, 'filename': 'test.md'},
        }]}
        with patch.object(model_wait, 'ask', return_value=json.dumps(plan)) as planner:
            assert canonical_planning_queue.execute(main.profile, job_id) == 'planned'
            planner.assert_called_once()
        offers = [offer for offer in canonical_scheduler_dispatch.discover(owner)
                  if offer.selection.job_id == job_id]
        assert len(offers) == 1
        with patch.object(model_wait, 'ask', side_effect=AssertionError('Writer ran before approval')) as worker:
            assert not canonical_scheduler_dispatch.execute_offer(main.profile, offers[0])
            worker.assert_not_called()
        pending = goal_executor.read_job(owner, job_id)
        assert pending['steps'][0]['state'] == 'approval'
        assert pending['steps'][0]['attempts'] == 0
        assert not list((root/'files').rglob('*.md'))

        with headless_smoke.model_decision():
            voice_response=main._live_command('görev durumu')
        assert 'sohbet ekranında' in voice_response
        state=web.bridge.smart_router_status();assert 'capabilities' in state and 'key' not in str(state['capabilities'])
        with patch.object(system_doctor,'check',return_value={'checks':[{'name':'Mikrofon','state':'unverified','detail':'Fiziksel test gerekli'}],'hardware_verified':False}):
            assert 'unverified' in main.handle('pc ses kontrolü')
            assert web.bridge.system_doctor()['hardware_verified'] is False
print('Router/ajan PC+ses: gerçek Bridge, ana sohbet ve canlı ses yönlendirmesi, Scheduler rapor onayı, doğrulanmamış donanım ayrımı geçti (model/OS taklitleri).')
