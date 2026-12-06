"""Real desktop/voice/Bridge paths, no live provider or physical OS effects."""
import sys
from pathlib import Path
import tempfile
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import headless_smoke
import main,web
from modules import smart_router,task_agents,system_doctor,nxapi
from modules.system_control import ApplicationResult
from modules import desktop_agent, desktop_uia
from test_desktop_agent import FakeUI, action
# Uygulama açma: deterministik canonical kural gerçek sistem adaptörüne ulaşır (model sınıflandırıcısı yok).
with patch.object(main.system_control,'open_application',return_value=ApplicationResult('Paint açık',ok=True)) as launch:
    assert headless_smoke.canonical('paint aç','agents-open-app','app.open',{'app':'paint'}).ok
    launch.assert_called_once_with('paint')
# Çıplak deiktik Resolver hedef bağladığında ikinci bir "hangi hedef?" sorusuyla reddedilmez;
# cümlenin tamamı Goal Runner'a devredilir (kaldırılan sınıflandırıcının successor'ı tek kapıdır).
from modules import goal_executor
seen={}
main.emit('assistant','Paint üzerinde konuşuyoruz')
with patch.object(goal_executor,'run',side_effect=lambda runtime,command,**kw: seen.__setitem__('command',command) or 'Hedef yürütücüsüne devredildi'):
    reply=headless_smoke.canonical('onu aç','agents-deictic','research.search',{'research':{'query':'onu aç','route':'PRIVATE'}})
assert seen.get('command')=='onu aç' and 'devredildi' in reply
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
    with patch.object(smart_router,'_STORE',root/'router'),patch.object(task_agents,'STORE',root/'tasks'),patch.object(nxapi,'FILES_DIR',root/'files'):
        response=main.handle('router durumu');assert '| Sağlayıcı |' in response
        assert main.handle('görev durumu')=='Henüz kayıtlı görev yok.'
        # The exact task prefix now publishes a queued Core goal without
        # invoking a foreground model or writing a report before consent.
        from modules import requests_state, task_queue, canonical_planning_queue, model_wait
        owner=main.profile.slug
        rid='agents-report-queue'
        with patch.object(goal_executor,'STORE',root/'goals'), \
             patch.object(requests_state,'_journal',root/'requests.json'), \
             patch.object(task_queue,'scheduler_active',return_value=True), \
             patch.object(task_agents,'execute',side_effect=AssertionError('legacy executor')), \
             patch.object(model_wait,'ask',side_effect=AssertionError('foreground planner')):
            requests_state.register(owner,rid)
            with requests_state.activate(owner,rid):
                answer=task_agents.handle(owner,'görev: Test raporu hazırla',main.emit)
            assert 'planlama kuyruğuna' in answer
            ids=canonical_planning_queue.discover(owner)
            assert len(ids)==1
            job=goal_executor.read_job(owner,ids[0])
            assert job['state']=='planning_queued' and not job['steps']
            assert ids[0] in task_agents.handle(owner,'görev durumu')
            assert not list((root/'files').rglob('*.md'))
        state=web.bridge.smart_router_status();assert 'capabilities' in state and 'key' not in str(state['capabilities'])
        with patch.object(system_doctor,'check',return_value={'checks':[{'name':'Mikrofon','state':'unverified','detail':'Fiziksel test gerekli'}],'hardware_verified':False}):
            assert 'unverified' in main.handle('pc ses kontrolü')
            assert web.bridge.system_doctor()['hardware_verified'] is False
print('Router/ajan PC+ses: gerçek Bridge, ana sohbet ve canlı ses yönlendirmesi, kalıcı rapor, doğrulanmamış donanım ayrımı geçti (model/OS taklitleri).')
