"""Mail/takvim alanı düzeltmeleri (17 Ekim 2026).

- Sabah özeti Gmail/Takvim iznini eski ortak TOKEN dosyasında arıyordu; bağlanınca o dosya kullanıcı klasörüne
  taşınıp silindiği için özet bağlıyken bile maili ve takvimi atlıyordu.
- "her gün 9'da ilaç hatırlat" yarına tek seferlik "her gün saat ilaç" kaydı oluyordu; tekrar desteği yoktu.
- ASCII yazım ("yarin saat 9da") anlaşılmıyordu; aynı saate ikinci kayıt uyarısız ekleniyordu.
- "maillerime göz at", "son mailleri göster" mail koduna gitmiyor, model sınıflandırmasına düşüyordu.

Profil gerçek JSON dosyasına yazılır ve yeniden okunur; Google servisi taklittir, model çağrılmaz.
"""
from modules import core_brain_adapter
import sys
import tempfile
import unittest
import uuid
from dataclasses import replace
from datetime import datetime, timedelta
from pathlib import Path
from types import ModuleType, SimpleNamespace
from unittest.mock import Mock, patch

import test_privacy_voice_and_pending  # noqa: F401  (ses/donanım taklitleri, motor testleriyle aynı)
if 'pyautogui' not in sys.modules:
    _keyboard = ModuleType('pyautogui')
    _keyboard.__getattr__ = lambda name: Mock()
    sys.modules['pyautogui'] = _keyboard

from modules import agents, engine_runtime, google_api, main_planner, personalization
from modules import when as whenmod

from log_helpers import detach_new_log_handlers




def _runtime(case, profile, now, busy=()):
    """Gerçek motor bağlamı (EngineContext): komutlar handle() ile gerçek sırasından geçer."""
    temp = tempfile.TemporaryDirectory()
    case.addCleanup(temp.cleanup)
    before = engine_runtime.logging.getLogger().handlers[:]
    with patch.object(engine_runtime, 'DATA_DIR', Path(temp.name)):
        rt = engine_runtime.EngineContext()
    case.addCleanup(rt._prefetch_pool.shutdown, wait=False, cancel_futures=True)
    case.addCleanup(detach_new_log_handlers, before)          # temp.cleanup'tan önce çalışır (LIFO)
    rt.profile = profile
    rt.datetime = SimpleNamespace(now=lambda: now, strptime=datetime.strptime)
    rt.google_api = SimpleNamespace(busy_between=lambda a, b: list(busy), _ready=lambda: 'yok',
                                    handle=lambda t: None, _MAIL_CHECK=google_api._MAIL_CHECK)
    rt._llm = SimpleNamespace(set_user_context=lambda *a: None)
    return rt


def say(rt, text):
    # PR10c: `modules.router` sınıfleyicisi fiziksel olarak kaldırıldı; bunu artık tabandaki
    # `router.classify` bekçisi değil, caller-zero muhafızları kanıtlıyor
    # (tests/test_brain_b3b.py, tests/test_brain_pr10a_live_router_cleanup.py). Domain'in
    # kendi model çağrısı (örn. Outlook taslağı) meşrudur; beklenmeyen model kullanımı
    # isteyen test `say_deterministic` kullanır.
    return rt.handle(text)


def say_deterministic(rt, text):
    """Komut hiçbir model kapısına düşmeden cevaplanmalı: 'ask'/'chat' çağrılırsa test patlar."""
    with patch.object(rt, 'ask', side_effect=AssertionError('deterministik yol modele düşmemeli')), \
         patch.object(rt, 'chat', side_effect=AssertionError('deterministik yol modele düşmemeli')):
        return rt.handle(text)


def typed_reminder_create(rt, text, *, title, when, repeat=None):
    """Only the primary model proposal is stubbed. Core/worker/JSON stay real.

    The command's Turkish recognition is a *separate* live-model holdout.
    This test intentionally must not resurrect main_planner's retired raw
    reminder command parser as a second semantic authority.
    """
    from modules import brain_entry, requests_state
    from modules.brain_contracts import RequestKind
    owner = rt.profile.slug
    rid = "reminder-create-" + uuid.uuid4().hex[:12]
    assert requests_state.register(owner, rid)
    proposed = {"title": title, "when": when, "repeat": repeat}

    def model(semantic, utterance, *, active_context=None):
        assert utterance == text
        return replace(semantic, request_kind=RequestKind.CAPABILITY,
                       capability_hint="reminder.propose",
                       arguments={"original_text": utterance, "reminder": proposed},
                       ambiguities=(), needs_input=False, actions=())

    with requests_state.activate(owner, rid), \
         patch.object(brain_entry, "apply_model_understanding", side_effect=model):
        entry = brain_entry.prepare(rt, owner=owner, request_id=rid, text=text,
                                    source="yazı", model_understanding=True)
        from unittest.mock import Mock
        forbidden = Mock(side_effect=AssertionError("typed reminder re-entered raw NL"))
        reply, feedback, _ = core_brain_adapter.handoff(rt, entry, forbidden, text)
    assert feedback.result_status in {"handled", "needs_input", "failed"}
    forbidden.assert_not_called()
    return str(reply)


def typed_notes_read(rt, text):
    """Model-selected independent note listing supersedes reminder-conflict pending."""
    from modules import brain_entry, requests_state
    from modules.brain_contracts import RequestKind, ConversationRelation
    from unittest.mock import Mock
    owner = rt.profile.slug
    rid = "reminder-topic-" + uuid.uuid4().hex[:12]
    assert requests_state.register(owner, rid)

    def independent(semantic, utterance, *, active_context=None):
        assert utterance == text
        return replace(
            semantic, request_kind=RequestKind.CAPABILITY,
            conversation_relation=ConversationRelation.NEW_REQUEST,
            capability_hint="notes.read",
            arguments={"original_text": utterance, "notes": {"which": "all"}},
            needs_input=False, ambiguities=(), actions=(),
            reason_codes=semantic.reason_codes + ("MODEL_DECIDED",),
        )

    forbidden = Mock(side_effect=AssertionError("accepted notes.read reached raw parser"))
    with requests_state.activate(owner, rid), \
         patch.object(brain_entry, "apply_model_understanding", side_effect=independent):
        entry = brain_entry.prepare(rt, owner=owner, request_id=rid,
                                    text=text, source="yazı", model_understanding=True)
        reply, feedback, _ = core_brain_adapter.handoff(rt, entry, forbidden, text)
    assert feedback.result_status == "handled"
    forbidden.assert_not_called()
    return str(reply)


def bounded_reminder_answer(rt, text):
    """Exercise the existing exact confirmation State owner with a bound turn."""
    from modules import brain_entry, requests_state
    owner = rt.profile.slug
    rid = "reminder-answer-" + uuid.uuid4().hex[:12]
    assert requests_state.register(owner, rid)
    with requests_state.activate(owner, rid):
        entry = brain_entry.prepare(rt, owner=owner, request_id=rid,
                                    text=text, source="yazı")
        reply, feedback, _ = core_brain_adapter.handoff(rt, entry, rt.handle, text)
    return str(reply)


class ProfileCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.patch = patch.object(personalization, 'USERS_DIR', self.root)
        self.patch.start()
        self.profile = personalization.Profile('Deneme')

    def tearDown(self):
        self.patch.stop()
        self.tmp.cleanup()

    def reload(self):
        return personalization.Profile('Deneme')


class BriefUsesPerUserTokenTests(unittest.TestCase):
    def test_brief_reads_gmail_and_calendar_with_per_user_token(self):
        with tempfile.TemporaryDirectory() as tmp:
            legacy = Path(tmp) / 'google_token.json'          # taşınmış: eski ortak dosya yok
            mine = Path(tmp) / 'google_users' / 'hamdi' / 'google_token.json'
            mine.parent.mkdir(parents=True)
            mine.write_text('{}')
            rt = SimpleNamespace(datetime=datetime, timedelta=timedelta, _DAYS=['Pzt'] * 7, google_api=google_api,
                                 weather=SimpleNamespace(report=lambda c: None),
                                 profile=SimpleNamespace(name='Hamdi', data={'prefs': {}, 'tasks': [], 'goals': []},
                                                         events_on=lambda d: []))
            with patch.object(google_api, 'TOKEN', legacy), patch.object(google_api, 'token_path', lambda t=None: mine), \
                    patch.object(google_api, 'agenda', return_value='Bugün Google Takvim: 10:00 Toplantı'), \
                    patch.object(google_api, 'unread_mail', return_value='2 okunmamış e-postan var'), \
                    patch('modules.handoff.brief_line', return_value=None), \
                    patch('modules.outlook.installed', return_value=False):
                facts = main_planner._brief_facts(rt)
                card = agents.state('google', SimpleNamespace(data={}))
        self.assertIn('Gmail: 2 okunmamış e-postan var', facts)
        self.assertIn('Google Takvim: Bugün Google Takvim: 10:00 Toplantı', facts)
        self.assertEqual(card, ('Bağlı', 'good'))

    def test_no_user_selected_means_not_connected(self):
        with patch.object(google_api, 'token_path', side_effect=PermissionError('kullanıcı yok')):
            self.assertFalse(google_api.connected())


class AsciiAndRepeatParsingTests(unittest.TestCase):
    now = datetime(2026, 10, 17, 10, 0)        # cumartesi

    def test_ascii_dates_and_hours(self):
        cases = {'yarin saat 9da toplanti': ('2026-10-18T09:00', 'toplanti'),
                 'bugun 14te dis': ('2026-10-17T14:00', 'dis'),
                 'carsamba aksam 8de yemek': ('2026-10-21T20:00', 'yemek'),
                 "yarın saat 9'da ilaç": ('2026-10-18T09:00', 'ilaç'),     # "saat" başlıkta kalmıyor
                 'yarın 14:00 dişçi': ('2026-10-18T14:00', 'dişçi')}
        for text, want in cases.items():
            with self.subTest(text=text):
                self.assertEqual(whenmod.parse_when(text, self.now), want)

    def test_repeat_rules(self):
        cases = {"her gün saat 9'da ilaç": 'daily', 'her gun 9da ilac': 'daily', 'her sabah 8de su': 'daily',
                 "her pazartesi 10'da toplantı": 'weekly:0', "her hafta salı 15'te spor": 'weekly:1',
                 "pazartesileri 9'da rapor": 'weekly:0', "hafta içi her gün 8'de yürüyüş": 'weekdays',
                 "her ayın 1'inde kira": 'monthly:1', 'her 2 saatte bir su iç': 'unknown', 'her hafta çöp': 'unknown',
                 'yarın 10da dişçi': None, 'her şey yolunda mı': None}
        for text, want in cases.items():
            with self.subTest(text=text):
                self.assertEqual(whenmod.parse_repeat(text)[0], want)

    def test_next_occurrence(self):
        self.assertEqual(whenmod.next_occurrence('daily', self.now, 9, 0), datetime(2026, 10, 18, 9, 0))
        self.assertEqual(whenmod.next_occurrence('weekdays', self.now, 8, 0), datetime(2026, 10, 19, 8, 0))
        self.assertEqual(whenmod.next_occurrence('weekly:2', self.now, 8, 0), datetime(2026, 10, 21, 8, 0))
        self.assertEqual(whenmod.next_occurrence('monthly:31', datetime(2026, 11, 5), 9, 0),
                         datetime(2026, 11, 30, 9, 0))    # 31'i olmayan ay: son gün


class ReminderCommandTests(ProfileCase):
    now = datetime(2026, 10, 17, 10, 0)

    def test_daily_reminder_saved_with_rule_and_clean_title(self):
        reply = typed_reminder_create(
            _runtime(self, self.profile, self.now),
            "Her gün saat 9'da ilaç almayı hatırlat",
            title="ilaç almayı", when="2026-10-18T09:00", repeat="daily")
        self.assertIn('her gün 09:00', reply)
        ev = self.reload().data['events'][0]
        self.assertEqual((ev['when'], ev['repeat']), ('2026-10-18T09:00', 'daily'))
        self.assertNotIn('her', ev['title'])
        self.assertNotIn('saat', ev['title'])

    def test_ascii_reminder(self):
        reply = typed_reminder_create(
            _runtime(self, self.profile, self.now),
            'yarin saat 9da toplanti hatirlat',
            title="toplanti", when="2026-10-18T09:00")
        self.assertIn('Takvime ekledim', reply)
        self.assertEqual(self.reload().data['events'][0]['when'], '2026-10-18T09:00')

    def test_unknown_repeat_is_asked_not_saved(self):
        from modules.brain_core_map import core_plan
        # The "unknown" parser sentinel must be rejected by Core even when
        # a model attempts to propose a concretely dated one-off reminder.
        self.assertIsNone(core_plan("reminder.propose", {
            "reminder": {"title": "su içmeyi", "when": "2026-10-18T09:00",
                         "repeat": "unknown"}}))
        self.assertEqual(self.reload().data['events'], [])

    def test_conflict_asks_then_adds_on_yes(self):
        self.profile.add_event('Dişçi', '2026-10-18T09:00')
        rt = _runtime(self, self.profile, self.now)
        reply = typed_reminder_create(
            rt, "yarın 9'da toplantı hatırlat",
            title="toplantı", when="2026-10-18T09:00")
        self.assertIn('Dişçi', reply)
        self.assertEqual(len(self.reload().data['events']), 1)      # sormadan eklemedi
        self.assertIn('Takvime ekledim', bounded_reminder_answer(rt, 'evet'))
        self.assertEqual(len(self.reload().data['events']), 2)

    def test_conflict_no_cancels(self):
        self.profile.add_event('Dişçi', '2026-10-18T09:15')
        rt = _runtime(self, self.profile, self.now)
        typed_reminder_create(
            rt, "yarın 9'da toplantı hatırlat",
            title="toplantı", when="2026-10-18T09:00")
        self.assertEqual(bounded_reminder_answer(rt, 'hayır'), 'Tamam, eklemedim.')
        self.assertEqual(len(self.reload().data['events']), 1)

    def test_google_meeting_conflict_and_other_command_drops_question(self):
        busy = [(datetime(2026, 10, 18, 8, 30), datetime(2026, 10, 18, 9, 30), 'Proje toplantısı')]
        rt = _runtime(self, self.profile, self.now, busy)
        self.assertIn('Proje toplantısı (Google Takvim)',
                      typed_reminder_create(rt, "yarın 9'da dişçi hatırlat",
                                            title="dişçi", when="2026-10-18T09:00"))
        self.assertIn('Not defterin boş', typed_notes_read(rt, 'notlarım'))  # independent typed request
        self.assertIsNone(rt._session().pending_event_title)
        self.assertEqual(self.reload().data['events'], [])

    def test_no_conflict_for_far_events(self):
        self.profile.add_event('Dişçi', '2026-10-18T11:00')
        self.assertIn('Takvime ekledim', typed_reminder_create(
            _runtime(self, self.profile, self.now),
            "yarın 9'da toplantı hatırlat",
            title="toplantı", when="2026-10-18T09:00"))


class HocaRealReminderTests(ProfileCase):
    """The actual EngineContext facade and canonical approval, not a mock writer."""

    def setup_export(self, conflict=False):
        from modules import hoca_workspace
        from web_study_exams import WebStudyExams
        due=(datetime.now()+timedelta(days=2)).date().isoformat()
        course=hoca_workspace.add_course(self.profile,"Biyoloji")
        assignment=hoca_workspace.add_assignment(self.profile,course["id"],"Proje",due=due)
        if conflict:
            self.profile.add_event("Toplantı",due+"T14:00")
        rt=_runtime(self,self.profile,datetime.now())
        bridge=WebStudyExams()
        bridge._study_dependencies=SimpleNamespace(current_profile=lambda:self.profile)
        bridge._runtime=SimpleNamespace(engine=rt)
        def export():
            return bridge.study_hoca_assignment(course["id"],"reminder",
                                                 assignment_id=assignment["id"],time="14:00")
        return rt,course,assignment,export

    def test_no_conflict_reaches_actual_calendar_writer(self):
        rt,course,assignment,export=self.setup_export()
        result=export()
        self.assertFalse(result["pending"])
        self.assertIn("Takvime ekledim",result["text"])
        self.assertTrue(export()["existing"])
        events=self.reload().data["events"]
        self.assertEqual(len(events),1)
        self.assertEqual(events[0]["hoca_assignment"],
                         {"course_id":course["id"],"assignment_id":assignment["id"]})

    def test_conflict_approval_uses_real_brain_core_and_calendar_writer(self):
        rt,course,assignment,export=self.setup_export(conflict=True)
        self.assertTrue(export()["pending"])
        self.assertEqual(len(self.reload().data["events"]),1)
        self.assertIn("Takvime ekledim",bounded_reminder_answer(rt,"evet"))
        self.assertIsNone(rt._session().pending_event_title)
        events=self.reload().data["events"]
        self.assertEqual(len(events),2)
        self.assertEqual(events[1]["hoca_assignment"],
                         {"course_id":course["id"],"assignment_id":assignment["id"]})
        self.assertTrue(export()["existing"])

    def test_conflict_rejects_completed_assignment_through_real_brain(self):
        from modules import hoca_workspace
        rt,course,assignment,export=self.setup_export(conflict=True)
        self.assertTrue(export()["pending"])
        hoca_workspace.set_assignment_done(self.profile,course["id"],assignment["id"],True)
        self.assertIn("eklemedim",bounded_reminder_answer(rt,"evet"))
        self.assertIsNone(rt._session().pending_event_title)
        self.assertEqual(len(self.reload().data["events"]),1)

    def test_conflict_decline_leaves_calendar_unchanged(self):
        rt,course,assignment,export=self.setup_export(conflict=True)
        self.assertTrue(export()["pending"])
        self.assertIn("eklemedim",bounded_reminder_answer(rt,"hayır"))
        self.assertEqual(len(self.reload().data["events"]),1)
        self.assertIsNone(rt._session().pending_event_title)


class StudyPlanCalendarTransactionTests(ProfileCase):
    def setUp(self):
        super().setUp()
        from modules import studyexam
        self.exam=studyexam
        self.day=(datetime.now()+timedelta(days=3)).date().isoformat()
        self.manual=self.profile.add_event("Çalışma: Hücre 60 dk",self.day+"T12:00")
        self.state=self.profile.data.setdefault("study",{"mode":"teacher","docs":[],"progress":[]})

    def disk(self):
        import json
        return json.loads(self.profile.path.read_text(encoding='utf-8'))

    def plan_at(self,time):
        return {"days":[{"date":self.day,"time":time,"blocks":[{"topic":"Hücre","minutes":60}]}]}

    def test_batch_failure_cannot_leave_unowned_event_or_duplicate(self):
        with patch.object(self.exam,"plan",return_value=self.plan_at("12:00")):
            with patch.object(self.profile,"save",side_effect=OSError("disk")) as save:
                with self.assertRaises(OSError):
                    self.exam.set_reminders(self.profile)
                save.assert_called_once()
            self.assertNotIn("plan_reminders",self.state)
            self.assertEqual(self.profile.data["events"],[self.manual])
            self.assertEqual(self.disk()["events"],[self.manual])
            with patch.object(self.profile,"save",wraps=self.profile.save) as save:
                self.assertEqual(self.exam.set_reminders(self.profile),1)
                save.assert_called_once()
            self.assertEqual(self.exam.set_reminders(self.profile),1)
        events=self.disk()["events"]
        self.assertEqual(len(events),2)
        self.assertEqual(events[0],self.manual)
        self.assertEqual(self.state["plan_reminders"][0]["id"],events[1]["id"])

    def test_config_and_reminders_rollback_then_commit_together(self):
        with patch.object(self.exam,"plan",return_value=self.plan_at("12:00")):
            self.exam.set_reminders(self.profile)
        self.state["plan_cfg"]={"time":"12:00","days":[0,1,2,3,4,5,6],"minutes":60}
        self.profile.save()
        import copy
        before=copy.deepcopy(self.profile.data)
        with patch.object(self.exam,"plan",return_value=self.plan_at("13:00")), \
             patch.object(self.exam,"bank",return_value={}):
            with patch.object(self.profile,"save",side_effect=OSError("disk")) as save:
                with self.assertRaises(OSError):
                    self.exam.set_plan_cfg(self.profile,{"time":"13:00"})
                save.assert_called_once()
            for key in ("study","events"):
                self.assertEqual(self.profile.data[key],before[key])
                self.assertEqual(self.disk()[key],before[key])
            with patch.object(self.profile,"save",wraps=self.profile.save) as save:
                self.exam.set_plan_cfg(self.profile,{"time":"13:00"})
                save.assert_called_once()
        saved=self.disk()
        self.assertEqual(saved["study"]["plan_cfg"]["time"],"13:00")
        self.assertEqual(len(saved["events"]),2)
        self.assertEqual(saved["events"][0],self.manual)
        self.assertEqual(saved["events"][1]["when"],self.day+"T13:00")
        self.assertEqual(saved["study"]["plan_reminders"][0]["id"],saved["events"][1]["id"])

    def test_changed_event_is_not_deleted_and_failed_manual_delete_rolls_back(self):
        with patch.object(self.exam,"plan",return_value=self.plan_at("12:00")):
            self.exam.set_reminders(self.profile)
        managed=self.profile.data["events"][1]
        managed["title"]="Kişisel çalışma"
        self.profile.save()
        with patch.object(self.exam,"plan",return_value={"days":[]}):
            self.assertEqual(self.exam.set_reminders(self.profile),0)
        self.assertEqual(self.disk()["events"],[self.manual,managed])
        with patch.object(self.profile,"save",side_effect=OSError("disk")):
            with self.assertRaises(OSError):
                self.profile.delete_event(self.manual["id"])
        self.assertEqual(self.profile.data["events"],[self.manual,managed])


class RepeatingDueTests(ProfileCase):
    def test_failed_event_creation_leaves_no_phantom_event(self):
        self.profile.add_event('Var olan', '2026-10-18T09:00')
        before=list(self.profile.data['events'])
        with patch.object(self.profile,'save',side_effect=OSError('disk')):
            with self.assertRaises(OSError):
                self.profile.add_event('Kaydedilemeyen','2026-10-18T10:00')
        self.assertEqual(self.profile.data['events'],before)
        self.assertEqual(self.reload().data['events'],before)


    def test_fires_and_moves_to_next_day(self):
        self.profile.add_event('İlaç', '2026-10-18T09:00', repeat='daily')
        due = self.profile.due_events(datetime(2026, 10, 18, 9, 0, 5))
        self.assertEqual([e['title'] for e in due], ['İlaç'])
        ev = self.reload().data['events'][0]
        self.assertEqual((ev['when'], ev['notified']), ('2026-10-19T09:00', False))
        self.assertEqual(self.profile.due_events(datetime(2026, 10, 18, 9, 0, 10)), [])   # aynı gün ikinci kez yok

    def test_missed_while_closed_is_not_read_but_moves_forward(self):
        self.profile.add_event('Rapor', '2026-10-12T09:00', repeat='weekly:0')   # pazartesi
        self.assertEqual(self.profile.due_events(datetime(2026, 10, 17, 10, 0)), [])
        self.assertEqual(self.reload().data['events'][0]['when'], '2026-10-19T09:00')

    def test_save_failure_restores_time(self):
        self.profile.add_event('İlaç', '2026-10-18T09:00', repeat='daily')
        with patch.object(self.profile, 'save', side_effect=OSError('disk')):
            with self.assertRaises(OSError):
                self.profile.due_events(datetime(2026, 10, 18, 9, 1))
        self.assertEqual(self.profile.data['events'][0]['when'], '2026-10-18T09:00')

    def test_one_off_events_unchanged(self):
        self.profile.add_event('Dişçi', '2026-10-18T09:00')
        self.assertEqual(len(self.profile.due_events(datetime(2026, 10, 18, 9, 1))), 1)
        self.assertTrue(self.reload().data['events'][0]['notified'])


class MailPhrasingTests(unittest.TestCase):
    def test_mail_check_variants(self):
        yes = ['maillerime göz at', 'son mailleri göster', 'mailleri listele', 'maillerimi kontrol eder misin',
               'yeni mail var mi', 'gelen kutuma bak', 'okunmamış e-postalar']
        no = ['mail taslağını göster', 'ilk mailin eklerini göster', 'ilk mailin ilk ekini oku', "mail at ahmet'e",
              'ahmete mail gönder']
        with patch.object(google_api, 'unread_mail', return_value='LISTE'):
            for text in yes:
                with self.subTest(text=text):
                    self.assertEqual(google_api.handle(text), 'LISTE')
            for text in no:
                with self.subTest(text=text):
                    self.assertIsNone(google_api.handle(text))


class GoogleBusyTests(unittest.TestCase):
    def test_busy_between_skips_all_day_and_handles_errors(self):
        items = [{'start': {'date': '2026-10-18'}, 'end': {'date': '2026-10-19'}, 'summary': 'Tatil'},
                 {'start': {'dateTime': '2026-10-18T08:30:00+03:00'}, 'end': {'dateTime': '2026-10-18T09:30:00+03:00'},
                  'summary': 'Toplantı'}]
        svc = SimpleNamespace(events=lambda: SimpleNamespace(
            list=lambda **k: SimpleNamespace(execute=lambda: {'items': items})))
        from datetime import timezone
        start = datetime(2026, 10, 18, 9, 0, tzinfo=timezone(timedelta(hours=3)))
        with patch.object(google_api, 'connected', return_value=True), patch.object(google_api, '_ready', return_value=None), \
                patch.object(google_api, '_service', return_value=svc):
            got = google_api.busy_between(start, start + timedelta(minutes=30))
        self.assertEqual([x[2] for x in got], ['Toplantı'])
        with patch.object(google_api, 'connected', return_value=True), patch.object(google_api, '_ready', return_value=None), \
                patch.object(google_api, '_service', side_effect=OSError('ağ yok')):
            self.assertEqual(google_api.busy_between(start, start + timedelta(minutes=30)), [])
        with patch.object(google_api, 'connected', return_value=False):
            self.assertEqual(google_api.busy_between(start, start + timedelta(minutes=30)), [])


if __name__ == '__main__':
    unittest.main()
