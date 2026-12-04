"""Study exams API actions with explicit injected services."""
import re


class WebStudyExams:

    def study_exam_analysis(self, force: bool=True) -> dict:
        """En yeni üç yılın çıkmış sorularından konu/soru tipi istatistiği çıkarır."""
        services = self._study_dependencies
        return services.study.analyze_recent_exams(services.current_profile(), bool(force))

    def study_courses(self) -> list:
        services = self._study_dependencies
        studyexam = services.exams
        return studyexam.courses(services.current_profile())

    def study_set_courses(self, keys: list) -> list:
        services = self._study_dependencies
        studyexam = services.exams
        return studyexam.set_courses(services.current_profile(), [str(k) for k in keys or []])

    def study_overview(self) -> dict:
        """Derslerim + konu başarıları + öncelikli konular + haftalık program (hepsi yapay zekâsız, anında)."""
        services = self._study_dependencies
        studyexam = services.exams
        p = services.current_profile()
        st = studyexam.stats(p)
        ss = services.study.status(p)
        prepared_plan = studyexam.plan(p)
        return {'courses': studyexam.courses(p), 'selected': studyexam.selected(p), 'stats': st, 'focus': studyexam.focus(p, 3), 'focus_all': studyexam.focus(p, 40), 'plan': prepared_plan, 'today': studyexam.today(p, prepared_plan), 'wrong': studyexam.wrong_summary(p), 'mock': studyexam.mock_status(p), 'coverage': {'years': ss.get('recent_exam_years', []), 'year_count': len(ss.get('recent_exam_years', [])), 'exam_files': len(ss.get('exams', []))}, 'hoca': self._hoca_snapshot(p),'source_reports':studyexam.source_reports(p)}

    def _hoca_snapshot(self, profile) -> dict:
        from config import load_settings
        from modules import hoca,hoca_workspace
        out=hoca.snapshot(profile, enabled=bool(load_settings().get('hoca_enabled', True)))
        out["courses"]=[{"id":c["id"],"name":c["name"],"level":c["level"],
                         "exam_enabled":bool(c.get("exam_enabled")),
                         "quiz_attempt_id":((c.get("exam_state") or {}).get("quiz_attempt") or {}).get("id"),
                         "source_version":hoca.source_version(hoca._course_source_signature(c,profile)),
                         "credit":c.get("credit",0),"grade":hoca_workspace.course_grade(profile,c["id"]),
                         "assignments":hoca_workspace.list_assignments(profile,c["id"]),
                         "syllabus_proposal":c.get("syllabus_proposal"),
                         "sources":[{"type":s["type"],"label":s["label"],"index":i,"accessible":hoca_workspace.source_accessible(s,profile) if s["type"] in ("kitap","pdf","çıkmış_soru") else None,"token":hoca_workspace.source_token(s),"exam":{k:s["exam"][k] for k in ("label","year","period","session")} if s.get("exam") else None} for i,s in enumerate(c.get("sources",[]))],
                         "sessions":[{"topic":topic,**{k:v for k,v in session.items() if k in ("unclear","solved","next_step","updated")}}
                                     for topic,session in sorted(c.get("sessions",{}).items(),key=lambda kv:-kv[1].get("updated",0))[:20]]}
                        for c in hoca_workspace.list_courses(profile)]
        out["term"]=hoca_workspace.term_overview(profile)
        out["gpa"]=hoca_workspace.gpa_projection(profile)
        return out

    def study_exam_reprocess(self,doc_id):
        return self._study_dependencies.exams.reprocess_source(self._study_dependencies.current_profile(),doc_id)

    def study_hoca_assignment(self,course_id,operation,**fields):
        from modules import hoca_workspace as hw
        from datetime import date
        p=self._study_dependencies.current_profile()
        if operation=="add":
            due=fields["due"]
            if due and date.fromisoformat(due).isoformat()!=due:
                raise ValueError("Teslim tarihi YYYY-MM-DD olmalı.")
            return hw.add_assignment(p,course_id,fields["title"],due=due)
        if operation=="decompose":
            return hw.decompose_assignment(p,course_id,"",assignment_id=fields["assignment_id"],context=fields["context"])
        if operation=="done":
            return hw.set_assignment_done(p,course_id,fields["assignment_id"],fields["done"])
        if operation=="grade":
            return hw.set_assignment_grade(p,course_id,fields["assignment_id"],fields["score"],fields["max_score"],fields["weight"])
        if operation=="credit":
            return hw.set_course_credit(p,course_id,fields["credit"])
        if operation in ("task","reminder"):
            return self._hoca_export_assignment(p,course_id,fields["assignment_id"],operation,fields.get("time",""))
        raise ValueError("Geçersiz ödev işlemi.")

    def _hoca_export_assignment(self,profile,course_id,assignment_id,operation,hhmm):
        """Explicit assignment action; reuse the task store or the existing reminder approval path."""
        from datetime import date, datetime
        from modules import hoca_workspace as hw, tasks, main_planner
        from modules.personalization import _LOCK
        identity={"course_id":course_id,"assignment_id":assignment_id}
        def assignment_fields():
            assignment=hw.get_assignment(profile,course_id,assignment_id)
            if assignment.get("done"):
                raise ValueError("Tamamlanmış ödev için yeni kayıt oluşturulmaz.")
            due=assignment.get("due","")
            if not due or date.fromisoformat(due).isoformat()!=due:
                raise ValueError("Ödevin geçerli bir teslim tarihi gerekli.")
            return assignment["title"],due
        if operation=="task":
            with _LOCK:
                title,due=assignment_fields()
                course=hw.get_course(profile,course_id)
                label=f"{course['name']} · {title}"
                existing=next((t for t in profile.data.get("tasks",[]) if t.get("hoca_assignment")==identity),None)
                if existing is not None:
                    return {"text":"Bu ödev için görev zaten kayıtlı.","id":existing["id"],"existing":True}
                item=tasks.add(profile,label,due,hoca_assignment=identity)
                return {"text":"Ödev görev listesine eklendi.","id":item["id"],"existing":False}
        if not re.fullmatch(r"\d{2}:\d{2}",hhmm or ""):
            raise ValueError("Hatırlatma saati SS:DD biçiminde olmalı.")
        engine=self._runtime.engine
        if not engine._execution_lock.acquire(blocking=False):
            raise ValueError("Motor başka bir komutu işliyor; hatırlatma oluşturulmadı.")
        try:
            if engine.pc_profile() is not profile:
                raise ValueError("Etkin kullanıcı değişti; çalışma ekranını yenile.")
            with engine.as_user(profile.name):
                if engine.profile is not profile:
                    raise ValueError("Hatırlatma sahibi doğrulanamadı.")
                try:
                    title,when=main_planner._hoca_reminder_target(profile,course_id,assignment_id,hhmm)
                except hw.HocaWorkspaceError as exc:
                    raise ValueError(str(exc)) from exc
                if datetime.fromisoformat(when)<=datetime.now():
                    raise ValueError("Hatırlatma zamanı geçmişte olamaz.")
                existing=main_planner._hoca_reminder_exists(profile,identity,when)
                if existing is not None:
                    return {"text":"Bu ödev ve saatte hatırlatma zaten kayıtlı.","id":existing["id"],"existing":True,"pending":False}
                session=engine._session()
                if any(value for key,value in vars(session).items() if key.startswith("pending_")):
                    raise ValueError("Önce sohbetindeki bekleyen işlemi tamamla veya iptal et.")
                message=main_planner._hoca_assignment_reminder(engine,course_id,assignment_id,hhmm)
                pending=bool(session.pending_event_title)
                return {"text":message,"pending":pending,"existing":False}
        finally:
            engine._execution_lock.release()

    def study_hoca_syllabus_preview(self,course_id,path):
        from modules import hoca_workspace
        return hoca_workspace.syllabus_preview(self._study_dependencies.current_profile(),course_id,path)

    def study_hoca_syllabus_apply(self,course_id,token,ids):
        from modules import hoca_workspace
        return hoca_workspace.syllabus_apply(self._study_dependencies.current_profile(),course_id,token,ids)

    def study_hoca_course_add(self,name,level):
        from modules import hoca_workspace
        if level not in hoca_workspace.LEVELS:
            raise ValueError("Geçersiz eğitim seviyesi.")
        return hoca_workspace.add_course(self._study_dependencies.current_profile(),name,level)

    def study_hoca_source_add(self,course_id,source_type,path):
        from pathlib import Path
        from modules import hoca_workspace
        if source_type not in ("kitap","pdf","çıkmış_soru"):
            raise ValueError("Geçersiz dosya kaynağı türü.")
        p=self._study_dependencies.current_profile()
        if not hoca_workspace.get_course(p,course_id):
            raise ValueError("Ders bulunamadı.")
        # Existing read-only worker checks the actual file and owner namespace.
        hoca_workspace.read_source_text(path)
        return hoca_workspace.add_source(p,course_id,source_type,path,Path(path).name)

    def study_hoca_source_link(self,course_id,doc_id):
        from modules import hoca_workspace
        return hoca_workspace.link_study_source(self._study_dependencies.current_profile(),course_id,doc_id)

    def study_hoca_source_unlink(self,course_id,index,token):
        from modules import hoca_workspace
        return hoca_workspace.unlink_source(self._study_dependencies.current_profile(),course_id,index,token)

    def study_hoca_source_rebind(self,course_id,index,token,path):
        from modules import hoca_workspace
        return hoca_workspace.rebind_source(self._study_dependencies.current_profile(),course_id,index,token,path)

    def study_hoca_start(self,topic,course_id=None):
        from modules import hoca
        p=self._study_dependencies.current_profile()
        topic=hoca._clip(topic,hoca._TOPIC_MAX)
        current=hoca.active(p)
        if not current or current.get("course_id")!=course_id or current.get("topic")!=topic or hoca.source_stale(p,current):
            current=hoca.start(p,topic,course_id=course_id)
        from modules.personalization import _LOCK
        with _LOCK:
            if hoca.active(p) is not current:
                raise hoca.HocaError("Ders değişti; eski anlatım gösterilmedi.")
            target=(current,hoca.current_step(p))
        return {"text":hoca._lesson_text(p,target)}

    def study_hoca_control(self,operation,step,question,started,course_id,answer=""):
        from modules import hoca
        return {"text":hoca.control_typed(self._study_dependencies.current_profile(),
                operation=operation,step=step,question=question,started=started,course_id=course_id,answer=answer)}

    def study_hoca_review_start(self,wid,course_id):
        from modules import hoca
        return hoca.review_start(self._study_dependencies.current_profile(),wid,course_id)

    def study_hoca_review_answer(self,wid,course_id,token,answer):
        from modules import hoca
        return hoca.review_answer(self._study_dependencies.current_profile(),wid,course_id,token,answer)

    def study_hoca_exam_sections(self,course_id,index):
        from modules import hoca_workspace
        return hoca_workspace.exam_sections(self._study_dependencies.current_profile(),course_id,index)

    def study_hoca_exam_select(self,course_id,index,key,digest,year,period,session):
        from modules import hoca_workspace
        return hoca_workspace.select_exam_section(self._study_dependencies.current_profile(),course_id,index,key,digest,year,period,session)

    def study_hoca_quiz_next(self,course_id):
        from modules import studyexam
        p=self._study_dependencies.current_profile()
        with studyexam.course_scope(p,course_id):
            return studyexam.quiz_next(p)

    def study_hoca_quiz_answer(self,course_id,qid,choice,attempt):
        from modules import studyexam
        p=self._study_dependencies.current_profile()
        with studyexam.course_scope(p,course_id):
            return studyexam.quiz_answer(p,qid,choice,attempt)

    def study_quiz_next(self, mk: str='', topic: str='') -> dict | None:
        services = self._study_dependencies
        studyexam = services.exams
        return studyexam.quiz_next(services.current_profile(), str(mk) or None, str(topic) or None)

    def study_quiz_answer(self, qid: str, choice: str, attempt_id: str='') -> dict:
        services = self._study_dependencies
        studyexam = services.exams
        return studyexam.quiz_answer(services.current_profile(), str(qid), str(choice), str(attempt_id))

    def study_explain(self, qid: str, choice: str='') -> str:
        services = self._study_dependencies
        studyexam = services.exams
        return studyexam.explain(services.current_profile(), str(qid), str(choice))

    def study_wrong_next(self) -> dict | None:
        services = self._study_dependencies
        studyexam = services.exams
        return studyexam.wrong_next(services.current_profile())

    def study_mock_start(self, count: int=10) -> dict:
        services = self._study_dependencies
        studyexam = services.exams
        return studyexam.mock_start(services.current_profile(), int(count))

    def study_mock_abandon(self, session_id: str) -> dict:
        services = self._study_dependencies
        return services.exams.mock_abandon(services.current_profile(), str(session_id))

    def study_mock_status(self) -> dict:
        services = self._study_dependencies
        studyexam = services.exams
        return studyexam.mock_status(services.current_profile())

    def study_mock_answer(self, qid: str, choice: str, session_id: str='') -> dict:
        services = self._study_dependencies
        studyexam = services.exams
        return studyexam.mock_answer(services.current_profile(), str(qid), str(choice), str(session_id))

    def study_plan_set(self, cfg: dict) -> dict:
        services = self._study_dependencies
        studyexam = services.exams
        return studyexam.set_plan_cfg(services.current_profile(), dict(cfg or {}))

    def study_plan_reminders(self) -> int:
        services = self._study_dependencies
        studyexam = services.exams
        return studyexam.set_reminders(services.current_profile())
