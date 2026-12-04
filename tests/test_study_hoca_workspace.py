"""study.py:lesson()'ın hoca_workspace per-ders kaynağına bağlanması (3. adım)."""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from modules import file_worker, hoca_workspace, llm, study


class Profile:
    slug = "hamdi"

    def __init__(self):
        self.data = {}

    def save(self):
        pass


class LessonCourseLinkTests(unittest.TestCase):
    def setUp(self):
        self.p = Profile()
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        self._patch = patch.object(file_worker, "allowed_roots", return_value=[self.root])
        self._patch.start()

    def tearDown(self):
        self._patch.stop()
        self._tmp.cleanup()

    def test_unknown_course_id_is_explicit_error(self):
        with self.assertRaises(ValueError):
            study.lesson(self.p, "Hücre", course_id=999)

    def test_course_name_used_when_course_not_given(self):
        course = hoca_workspace.add_course(self.p, "Biyoloji")
        with patch.object(llm, "ask", return_value="## Konu nedir?\nHücre.") as ask, \
             patch.object(llm, "embed", side_effect=ValueError("no embed")):
            study.lesson(self.p, "Hücre", course_id=course["id"])
        self.assertIn("Hücre", ask.call_args[0][0])
        self.assertIn("Biyoloji", ask.call_args[0][0])

    def test_course_book_source_is_used_as_lesson_source(self):
        course = hoca_workspace.add_course(self.p, "Biyoloji")
        book = self.root / "kitap.txt"
        book.write_text("Mitokondri hücrenin enerji santralidir.", encoding="utf-8")
        hoca_workspace.add_source(self.p, course["id"], "kitap", str(book), label="Biyoloji Kitabı")
        with patch.object(llm, "ask", return_value="## Konu nedir?\nMitokondri.") as ask, \
             patch.object(llm, "embed", side_effect=ValueError("no embed")):
            lesson = study.lesson(self.p, "Mitokondri", course_id=course["id"])
        self.assertIn("Mitokondri hücrenin enerji santralidir", ask.call_args[0][0])
        self.assertIn("Biyoloji Kitabı", lesson["sources"])
        self.assertFalse(lesson["no_book"])

    def test_no_course_source_keeps_legacy_no_book_detection(self):
        course = hoca_workspace.add_course(self.p, "Biyoloji")
        with patch.object(llm, "ask", return_value="## Konu nedir?\nHücre.") as ask, \
             patch.object(llm, "embed", side_effect=ValueError("no embed")):
            lesson = study.lesson(self.p, "Hücre", course_id=course["id"])
        self.assertTrue(lesson["no_book"])
        self.assertIn("Kitap yüklenmedi", ask.call_args[0][0])

    def test_course_lesson_uses_its_level_without_global_books_or_exam_bank(self):
        course=hoca_workspace.add_course(self.p,"Mühendislik","üniversite")
        with patch.object(study,"_search_items",side_effect=AssertionError("global book search")), \
             patch("modules.studyexam.related_questions",side_effect=AssertionError("global exam bank")), \
             patch.object(llm,"ask",return_value="Ders anlatımı") as ask:
            result=study.lesson(self.p,"Motor",course_id=course["id"])
        self.assertIn("üniversite",ask.call_args.kwargs["system"])
        self.assertIn("sınav takibi açık değil",ask.call_args.args[0])
        self.assertEqual(result["course_id"],course["id"])
        self.assertTrue(result["no_book"])

    def test_course_lesson_does_not_overwrite_general_study_topic(self):
        c=hoca_workspace.add_course(self.p,'Biyoloji')
        general=study._state(self.p)
        general['lesson_context']={'topic':'Elektrik'}
        general['last_topic']='Elektrik'
        with patch.object(llm,'ask',return_value='Hücre anlatımı'):
            study.lesson(self.p,'Hücre',course_id=c['id'])
        self.assertEqual(general['lesson_context'],{'topic':'Elektrik'})
        self.assertEqual(general['last_topic'],'Elektrik')

    def test_missing_course_book_does_not_fall_back_to_general_knowledge(self):
        course=hoca_workspace.add_course(self.p,"Biyoloji")
        hoca_workspace.add_source(self.p,course["id"],"kitap",str(self.root/"missing.txt"))
        with patch.object(llm,"ask") as ask:
            with self.assertRaisesRegex(ValueError,"okunamadı"):
                study.lesson(self.p,"Hücre",course_id=course["id"])
        ask.assert_not_called()
        self.assertIsNone(hoca_workspace.get_session(self.p,course["id"],"Hücre"))

    def test_source_version_and_existing_voice_queue_reject_stale_narration(self):
        from types import SimpleNamespace
        from unittest.mock import Mock
        from web_study_sources import WebStudySources
        from modules import hoca
        course=hoca_workspace.add_course(self.p,"Biyoloji")
        book=self.root/"book.txt"
        book.write_text("Hücre.",encoding="utf-8")
        hoca_workspace.add_source(self.p,course["id"],"kitap",str(book))
        with patch.object(llm,"ask",return_value="Ders anlatımı"):
            lesson=study.lesson(self.p,"Hücre",course_id=course["id"])
        self.assertEqual(lesson["source_version"],hoca.source_version(hoca._course_source_signature(course)))
        bridge=WebStudySources()
        events=Mock()
        bridge._study_dependencies=SimpleNamespace(current_profile=lambda:self.p,events=events)
        self.assertTrue(bridge.study_hoca_speak(lesson["text"],course_id=course["id"],source_version=lesson["source_version"]))
        event=("say_slow","Ders anlatımı",self.p.slug,{"hoca_scope":{"course_id":course["id"],"source_version":lesson["source_version"]}})
        events.put.assert_called_once_with(event)
        from modules.engine_loop import _queued_speech_current
        runtime=SimpleNamespace(pc_profile=lambda:self.p)
        self.assertTrue(_queued_speech_current(runtime,event))
        book.unlink()
        self.assertFalse(_queued_speech_current(runtime,event))
        with self.assertRaisesRegex(ValueError,"kaynağı değişti"):
            bridge.study_hoca_speak(lesson["text"],course_id=course["id"],source_version=lesson["source_version"])
        self.assertEqual(events.put.call_count,1)

    def test_queued_step_speech_rechecks_active_lesson_and_owner(self):
        from modules import hoca
        from modules.engine_loop import _queued_speech_current
        from types import SimpleNamespace
        course=hoca_workspace.add_course(self.p,'Biyoloji')
        plan='{"steps":[{"title":"Hücre","goal":"Tanım"},{"title":"Zar","goal":"İşlev"}]}'
        with patch.object(llm,'ask',return_value=plan):
            lesson=hoca.start(self.p,'Hücre',course_id=course['id'])
        lesson['pending']={'step':0,'question':'Soru?','text':'Anlatım','answer':'Cevap'}
        scope={'course_id':course['id'],'started':lesson['started'],'step':0,'question':'Soru?'}
        event=('say_slow','Anlatım',self.p.slug,{'hoca_scope':scope})
        runtime=SimpleNamespace(pc_profile=lambda:self.p)
        self.assertTrue(_queued_speech_current(runtime,event))
        self.assertFalse(_queued_speech_current(runtime,('say_slow','Anlatım','other',event[3])))
        hoca.advance(self.p)
        self.assertFalse(_queued_speech_current(runtime,event))
        self.assertTrue(_queued_speech_current(runtime,('say_slow','normal',self.p.slug)))

    def test_source_changed_during_long_lesson_cannot_write_session(self):
        course=hoca_workspace.add_course(self.p,"Biyoloji")
        book=self.root/"book.txt"
        book.write_text("Hücre.",encoding="utf-8")
        hoca_workspace.add_source(self.p,course["id"],"kitap",str(book))
        def answer(*args,**kwargs):
            book.write_text("Yeni kaynak içeriği.",encoding="utf-8")
            return "Eski ders anlatımı"
        with patch("modules.nxapi.allowed",return_value=book), patch.object(llm,"ask",side_effect=answer):
            with self.assertRaisesRegex(ValueError,"kaynağı değişti"):
                study.lesson(self.p,"Hücre",course_id=course["id"])
        self.assertIsNone(hoca_workspace.get_session(self.p,course["id"],"Hücre"))

    def test_legacy_call_without_course_id_is_unaffected(self):
        with patch.object(llm, "ask", return_value="## Konu nedir?\nHücre.") as ask, \
             patch.object(llm, "embed", side_effect=ValueError("no embed")):
            lesson = study.lesson(self.p, "Hücre", "Biyoloji")
        self.assertTrue(lesson["no_book"])
        self.assertEqual(lesson["sources"], [])


class LessonSessionMemoryTests(unittest.TestCase):
    """3. adım (Seçenek A): ders anlatımı bitince otomatik oturum notu, tekrar girişte resume hint."""

    def setUp(self):
        self.p = Profile()

    def test_normal_lesson_records_next_step(self):
        course = hoca_workspace.add_course(self.p, "Biyoloji")
        with patch.object(llm, "ask", return_value="## Konu nedir?\nHücre.") as ask, \
             patch.object(llm, "embed", side_effect=ValueError("no embed")):
            study.lesson(self.p, "Hücre", course_id=course["id"])
        session = hoca_workspace.get_session(self.p, course["id"], "Hücre")
        self.assertIn("anlatıldı", session["next_step"])
        self.assertEqual(session["unclear"], [])

    def test_simpler_lesson_records_unclear(self):
        course = hoca_workspace.add_course(self.p, "Biyoloji")
        with patch.object(llm, "ask", return_value="## Sade anlatım") as ask, \
             patch.object(llm, "embed", side_effect=ValueError("no embed")):
            study.lesson(self.p, "Hücre", course_id=course["id"], simpler=True)
        session = hoca_workspace.get_session(self.p, course["id"], "Hücre")
        self.assertIn("Hücre", session["unclear"])

    def test_second_call_surfaces_prior_session_as_resume(self):
        course = hoca_workspace.add_course(self.p, "Biyoloji")
        with patch.object(llm, "ask", return_value="## Konu nedir?\nHücre."), \
             patch.object(llm, "embed", side_effect=ValueError("no embed")):
            study.lesson(self.p, "Hücre", course_id=course["id"], simpler=True)
            with patch.object(llm, "ask", return_value="## Konu nedir?\nHücre.") as ask:
                lesson = study.lesson(self.p, "Hücre", course_id=course["id"])
        self.assertEqual(lesson["resume"]["unclear"], ["Hücre"])
        self.assertIn("net değildi", ask.call_args[0][0])

    def test_no_course_id_does_not_touch_session_memory(self):
        with patch.object(llm, "ask", return_value="## Konu nedir?\nHücre."), \
             patch.object(llm, "embed", side_effect=ValueError("no embed")):
            study.lesson(self.p, "Hücre", "Biyoloji")
        self.assertEqual(self.p.data.get("hoca_courses", []), [])


class HocaExamScopeTests(unittest.TestCase):
    def test_explicit_booklet_section_uses_same_engine_and_separate_records(self):
        from modules import studyexam
        p=Profile()
        course=hoca_workspace.add_course(p,'Biyoloji')
        other=hoca_workspace.add_course(p,'Kimya')
        source=hoca_workspace.add_source(p,course['id'],'çıkmış_soru','kitapcik.pdf')
        q={'n':1,'text':'Hücre nedir?','options':{'A':'Bir','B':'İki','C':'Üç'}}
        parsed={'bio':{'name':'Biyoloji','code':'441','questions':[q],'answers':{1:'A'}},
                'chem':{'name':'Kimya','code':'442','questions':[dict(q,text='Atom nedir?')],'answers':{1:'B'}}}
        with patch.object(hoca_workspace,'_parse_exam_source',return_value=(parsed,'a'*64)):
            sections=hoca_workspace.exam_sections(p,course['id'],0)
            self.assertEqual(len(sections['sections']),2)
            with self.assertRaises(hoca_workspace.HocaWorkspaceError):
                hoca_workspace.select_exam_section(p,course['id'],0,'bio','b'*64,2025)
            hoca_workspace.select_exam_section(p,course['id'],0,'bio','a'*64,2025)
        with studyexam.course_scope(p,course['id']):
            question=studyexam.quiz_next(p)
            self.assertEqual(question['text'],'Hücre nedir?')
            self.assertNotIn('answer',question)
        with studyexam.course_scope(p,other['id']):
            self.assertIsNone(studyexam.quiz_next(p))
            with self.assertRaises(ValueError):studyexam.quiz_answer(p,question['id'],'A',question['attempt_id'])
        with studyexam.course_scope(p,course['id']):
            with self.assertRaises(ValueError):
                studyexam.quiz_answer(p,question['id'],'A')
            self.assertEqual(studyexam._results(p),[])
            before=course['exam_state']['quiz_attempt'].copy()
            with patch.object(p,'save',side_effect=OSError('disk')):
                with self.assertRaises(OSError):
                    studyexam.quiz_next(p)
            self.assertEqual(course['exam_state']['quiz_attempt'],before)
            self.assertTrue(studyexam.quiz_answer(p,question['id'],'A',question['attempt_id'])['ok'])
            self.assertEqual(len(studyexam._results(p)),1)
        self.assertEqual(studyexam._results(p),[])
        self.assertEqual(len(course['exam_state']['results']),1)

    def test_native_overview_exposes_only_current_course_attempt_identity(self):
        from web_study_exams import WebStudyExams
        p=Profile()
        a=hoca_workspace.add_course(p,'Biyoloji')
        b=hoca_workspace.add_course(p,'Kimya')
        a['exam_state']={'quiz_attempt':{'id':'a'*32,'qid':'q1','result':{'answer':'B'}}}
        with patch('config.load_settings',return_value={}):
            rows=WebStudyExams()._hoca_snapshot(p)['courses']
            by_id={row['id']:row for row in rows}
            self.assertEqual(by_id[a['id']]['quiz_attempt_id'],'a'*32)
            self.assertIsNone(by_id[b['id']]['quiz_attempt_id'])
            self.assertNotIn('exam_state',by_id[a['id']])
            a['exam_state'].pop('quiz_attempt')
            rows=WebStudyExams()._hoca_snapshot(p)['courses']
            self.assertIsNone(next(row for row in rows if row['id']==a['id'])['quiz_attempt_id'])

    def test_source_reselection_invalidates_only_that_courses_attempt(self):
        from modules import studyexam
        p=Profile()
        course=hoca_workspace.add_course(p,"Biyoloji")
        source=hoca_workspace.add_source(p,course["id"],"çıkmış_soru","book.pdf")
        q={"n":1,"text":"Hücre?","options":{"A":"Bir","B":"İki"}}
        parsed={"bio":{"name":"Biyoloji","code":"441","questions":[q],"answers":{1:"A"}}}
        with patch.object(hoca_workspace,"_parse_exam_source",return_value=(parsed,"a"*64)):
            hoca_workspace.select_exam_section(p,course["id"],0,"bio","a"*64,2025)
            with studyexam.course_scope(p,course["id"]):
                old=studyexam.quiz_next(p)
            general=study._state(p)
            general["quiz_attempt"]={"id":"general","qid":"general-q"}
            general["results"]=[{"q":"general-q","ok":True}]
            old_exam=source["exam"]
            old_attempt=course["exam_state"]["quiz_attempt"]
            with patch.object(p,"save",side_effect=OSError("disk")):
                with self.assertRaises(OSError):
                    hoca_workspace.select_exam_section(p,course["id"],0,"bio","a"*64,2025,period="2")
            self.assertIs(source["exam"],old_exam)
            self.assertIs(course["exam_state"]["quiz_attempt"],old_attempt)
            hoca_workspace.select_exam_section(p,course["id"],0,"bio","a"*64,2025,period="2")
            with studyexam.course_scope(p,course["id"]):
                with self.assertRaises(ValueError):
                    studyexam.quiz_answer(p,old["id"],"A",old["attempt_id"])
                new=studyexam.quiz_next(p)
                self.assertEqual(new["id"],old["id"])
                self.assertNotEqual(new["attempt_id"],old["attempt_id"])
                self.assertEqual(new["period"],"2")
                self.assertTrue(studyexam.quiz_answer(p,new["id"],"A",new["attempt_id"])["ok"])
            self.assertEqual(general["quiz_attempt"],{"id":"general","qid":"general-q"})
            self.assertEqual(general["results"],[{"q":"general-q","ok":True}])

    def test_scoped_exam_mock_never_writes_general_state_and_old_results_are_not_current(self):
        from modules import studyexam
        p=Profile()
        c=hoca_workspace.add_course(p,"Biyoloji")
        source=hoca_workspace.add_source(p,c["id"],"çıkmış_soru","book.pdf")
        q={"n":1,"text":"Hücre?","options":{"A":"Bir","B":"İki"}}
        parsed={"bio":{"name":"Biyoloji","code":"441","questions":[q],"answers":{1:"A"}}}
        with patch.object(hoca_workspace,"_parse_exam_source",return_value=(parsed,"a"*64)):
            hoca_workspace.select_exam_section(p,c["id"],0,"bio","a"*64,2025)
        with studyexam.course_scope(p,c["id"]):
            self.assertTrue(studyexam.courses(p)[0]["selected"])
            with self.assertRaises(ValueError):studyexam.set_courses(p,[])
            m=studyexam.mock_start(p,1)
            self.assertEqual(studyexam.related_questions(p,"Hücre"),[])
            self.assertIsNone(studyexam.quiz_next(p))
            self.assertTrue(studyexam.mock_answer(p,m["current"]["id"],"A",m["id"])["status"]["finished"])
            self.assertEqual(studyexam.stats(p)[f"hoca:{c['id']}"]["correct"],1)
        self.assertNotIn("study",p.data)
        with patch.object(hoca_workspace,"_parse_exam_source",return_value=(parsed,"b"*64)):
            hoca_workspace.select_exam_section(p,c["id"],0,"bio","b"*64,2025)
        with studyexam.course_scope(p,c["id"]):
            self.assertEqual(studyexam.stats(p)[f"hoca:{c['id']}"]["asked"],0)
            self.assertEqual(len(studyexam._results(p)),1)
        self.assertNotIn("study",p.data)

    def test_course_scope_shares_profile_lock_and_does_not_write_general_bank(self):
        from concurrent.futures import ThreadPoolExecutor
        from threading import Event
        from modules import studyexam
        from modules.personalization import _LOCK
        p=Profile()
        c=hoca_workspace.add_course(p,"Biyoloji")
        self.assertIs(studyexam._ANSWER_LOCK,_LOCK)
        entered,release,started,finished=Event(),Event(),Event(),Event()
        def read():
            with studyexam.course_scope(p,c["id"]):
                entered.set()
                if not release.wait(timeout=5):
                    raise RuntimeError("test timeout")
                return studyexam.selected(p)
        def write():
            started.set()
            hoca_workspace.add_assignment(p,c["id"],"Ödev")
            finished.set()
        with ThreadPoolExecutor(max_workers=2) as pool:
            reader=pool.submit(read)
            try:
                self.assertTrue(entered.wait(timeout=5))
                writer=pool.submit(write)
                self.assertTrue(started.wait(timeout=5))
                self.assertFalse(finished.wait(timeout=.1))
            finally:
                release.set()
            self.assertEqual(reader.result(timeout=5),[])
            writer.result(timeout=5)
        self.assertNotIn("study",p.data)
        self.assertEqual(len(c["assignments"]),1)


if __name__ == "__main__":
    unittest.main()
