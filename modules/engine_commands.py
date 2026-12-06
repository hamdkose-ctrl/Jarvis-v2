"""engine commands; all mutable dependencies are supplied by EngineContext."""
from __future__ import annotations


def handle(runtime, command: str):
    """Run the command handler for the Core-bound request."""
    from modules import requests_state
    requests_state.check()
    command = command.strip()
    cmd_lower = runtime._tr_lower(command)

    # Her komutta LLM bağlamını o anki aktif masaüstü profiliyle eşitle.
    # Web ayarları / telefon / geçici kullanıcı işlemleri istek bağlamını değiştirmiş olabilir.
    runtime._llm.set_user_context(runtime.profile.slug)

    from modules.command_manager import CommandContext, dispatch, engine_control, exact_admin_view
    from modules.confirmation import decision
    session = runtime._session()
    session.speech_override = None  # Only this command may choose its short spoken response.
    control_result = engine_control(cmd_lower, source=runtime._cur_source, sleeping=runtime.flags.get('sleep'),
                                    close=runtime._close_jarvis, set_sleep=runtime.set_sleep)
    if control_result is not None:
        return control_result
    from modules import brain_entry
    if brain_entry.matched_protocol("job.empty_cancel"):
        from modules import job_front
        # Preserve the old exact no-op message, but recheck active Goal/Job
        # status at execution time. Never let an unrelated model invent an
        # operation just because the user said "iptal".
        empty = job_front.route(
            runtime.profile.slug, lambda *a, **k: runtime.emit(*a, **k),
            cmd_lower, session, bounded=True,
            photo_pending=bool(getattr(runtime, "_pending_photo", {}).get(runtime.profile.slug)))
        return empty if empty is not None else (
            "İptal edilecek tek bir açık işlem doğrulayamadım; hiçbir şeyi iptal etmedim.")
    # Açık clarification'ın iptali canonical kapıda seçildiyse sahibi bu turdur; Goal/Job
    # çıplak "iptal"i ikinci kez yorumlayamaz.
    if brain_entry.matched_protocol("session.pending_action.clarify_cancel"):
        runtime._session().pending_action = None
        return "Tamam, işlemi iptal ettim."
    # State owns bare resume/cancel; a raw "hedef" or "görev" prefix can
    # never create a GoalState or authorize a worker on a free-language turn.
    from modules import goal_executor, job_front
    if brain_entry.matched_protocol('goal.closed_resume'):
        return goal_executor.closed_resume_status(
            runtime.profile.slug, brain_entry.protocol_selection('goal.closed_resume'))
    if brain_entry.matched_protocol("job.resume", "job.cancel"):
        outcome = job_front.route(
            runtime.profile.slug,
            lambda *a, **k: runtime.emit(*a, **k),
            cmd_lower, session,
            photo_pending=bool(getattr(runtime, "_pending_photo", {}).get(runtime.profile.slug)),
            bounded=True,
        )
        if outcome is not None:
            return outcome
    if brain_entry.matched_protocol("goal.resume", "goal.cancel", "goal.approval"):
        outcome = goal_executor.handle(runtime, command)
        if outcome is not None:
            return outcome
    # Exact Core-issued, owner/job-bound effect consent protocol. This is NOT
    # another natural-language classifier or a model-issued permission: the
    # displayed 64-hex control key is rechecked against current durable state
    # by canonical_goal_control; the foreground sends nothing.
    import re
    exact_effect_consent = re.fullmatch(
        r'hedef\s+onayla\s+([a-f0-9]{16})\s+([a-f0-9]{64})',
        command, re.IGNORECASE,
    )
    if (exact_effect_consent is not None
            and goal_executor.canonical_scheduler_owned(
                runtime.profile.slug, exact_effect_consent.group(1).lower(),
            )):
        return goal_executor.handle(runtime, command)

    context = CommandContext(profile=runtime.profile, session=session, emit=runtime.emit,
        table_chat=runtime._table_chat, history_read=runtime.history.read,
        conversation_summary=runtime._conversation_summary,
        pc_owner=lambda: runtime.pc_profile().slug, source=runtime._cur_source,
        record_failure=runtime._record_failure, output=runtime.output)
    early_result = dispatch(context, command, cmd_lower)
    if early_result is not None:
        return early_result
    from modules.command_execution import continue_app
    if not session.pending_action and not session.pending_confirm:
        # Açık uygulama seçimi yalnız canonical sahibi o turn'de ham metni tüketir.
        if brain_entry.pending_answer_owned("pending_app"):
            selected = continue_app(runtime, command)
            if selected is not None:
                return selected

    # Klasör düzenleme onayı
    if runtime._session().pending_organize is not None:
        if brain_entry.pending_answer_owned("pending_organize"):
            job, runtime._session().pending_organize = runtime._session().pending_organize, None
            approval = decision(cmd_lower, extra=('düzenle', 'duzenle', 'evet düzenle', 'evet duzenle'))
            if approval is True:
                # Uygulamadan hemen önce tazelik: önizlenen plan ile güncel plan birebir aynı çiftleri
                # taşıyorsa yürür. Klasör araya dosya eklediyse ya da bir kaynak silindiyse ESKİ planla
                # taşıma yapılmaz — kullanıcıya taze önizleme yeniden sorulur.
                from modules import engine_intents
                current = runtime.files.plan_organize(job["folder"])
                fresh = runtime.files.plan_stamp(current)
                # Yol çiftleri birebir dursa bile önizlemedeki dosya kimliği değişmiş olabilir
                # (aynı yola başka dosya / yeni içerik): mühür farklıysa ESKİ onay yürümez.
                if not runtime.files.same_plan(job["plan"], current) or job.get("stamp") != fresh:
                    if not current:
                        runtime._session().pending_organize = None
                        return f"{job['label']} klasöründe düzenlenecek dosya yok."
                    runtime._session().pending_organize = dict(job, plan=current, stamp=fresh)
                    return engine_intents.organize_preview_question(job["label"], current)
                moved = runtime.files.apply_organize(
                    job["plan"], runtime.profile.slug, expected_stamp=job.get("stamp"),
                )
                runtime.privacy.audit("klasör düzenleme", f"{job['label']}: {moved} dosya")
                return f"{job['label']} klasöründe {moved} dosyayı düzenledim. Beğenmezsen “düzenlemeyi geri al” de."
            if approval is False:
                return "Tamam, dosyalara dokunmadım."

    # An open reminder-title question is a bounded State continuation, not
    # authority for a raw planner to scan every user utterance.
    if session.pending_event_title is not None and brain_entry.pending_answer_owned("pending_event_title"):
        from modules.main_planner import continue_pending_event_title
        event_reply = continue_pending_event_title(runtime, command, cmd_lower)
        if event_reply is not None:
            return event_reply

    # Yeni WhatsApp mesajı ve rehber cümleleri artık ham cümleden seçilmez: Understanding
    # `message.send`/`contacts.manage` önerir, Core biçimi doğrular, etki `engine_intents`
    # sahibinde yürür.

    # Learning semantics are model-proposed and Core-validated; exact pending
    # selections are handled by the canonical State Gate, never raw text here.

    # Mikrofon açma/kapama ve uyandırma kurulumu artık yalnız Fast Gate (`fast.mic.toggle`)
    # ve Core `voice.wake.enable` intent'i üzerinden yürür; burada ham cümle kalıbı yoktur.

    # Windows Settings and Jarvis self-control are Core-validated typed proposals.
    # The old natural-language owners must not reinterpret the same utterance.

    # Onay bekleyen işlem (örn. bilgisayarı kapatma)
    if runtime._session().pending_confirm:
        if brain_entry.pending_answer_owned("pending_confirm"):
            action, runtime._session().pending_confirm = runtime._session().pending_confirm, None
            approval = decision(cmd_lower)
            if approval is True:
                if action == "shutdown":
                    if runtime.system_control.shutdown_pc() is False:
                        return 'Bilgisayarı kapatma komutu kabul edilmedi; kapatma zamanlandı demiyorum.'
                    runtime.privacy.audit("bilgisayarı kapatma", "60 sn zamanlandı")
                    return "Bilgisayarı 60 saniye içinde kapatmak üzere zamanladım. İptal için kapatmayı iptal et de."
                if isinstance(action, dict) and action.get('action') == 'notes_clear':
                    from modules import main_planner
                    return main_planner.clear_notes_confirmed(runtime, action)
                if isinstance(action, dict) and action.get('action') == 'tasks_clear_done':
                    from modules import tasks
                    return tasks.clear_done_confirmed(runtime.profile, action)
                if isinstance(action, dict) and action.get('action') == 'reminder_modify':
                    from modules import main_planner
                    return main_planner.modify_reminder_confirmed(runtime, action)
                if isinstance(action, dict) and action.get('action') == 'reminder_delete':
                    # Bounded canonical pending_confirm response only. It cannot
                    # target a different owner or a changed event since preview.
                    from modules import main_planner
                    return main_planner.delete_reminder_confirmed(runtime, action)
                if isinstance(action, dict) and action.get('action') == 'close_app':
                    name = str(action.get('name') or '').strip()
                    if name:
                        return (runtime.system_control.close_application(name)
                                or f"'{name}' adında açık bir uygulama bulamadım.")
            if approval is False:
                return "Tamam, vazgeçtim."
            # Başka bir komut geldi: onay iptal edildi, normal akışa devam et.

    return exact_admin_view(context, cmd_lower, original_text=command, runtime=runtime)
