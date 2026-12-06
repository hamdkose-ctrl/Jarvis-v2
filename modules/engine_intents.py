"""Execute classified intents with the caller's explicit EngineContext.

Fast paths and pending conversation handling remain in engine_commands.
This dispatcher does not classify again or create a new request identity.
"""
from __future__ import annotations

from modules import turn_metrics
from modules.diagnostics import record_failure as _record_failure


class ActionOutcome(str):
    """A domain result with an explicit success signal, retaining the string interface."""

    def __new__(cls, message: str, ok: bool):
        value = super().__new__(cls, message)
        value.ok = ok
        return value

def _remember(runtime, name: str) -> None:
    from modules import session_state
    session_state.remember_property(runtime._session(), name)


def organize_preview_question(label: str, plan: list) -> str:
    """Bekleyen düzenlemenin tek önizleme cümlesi; onay metnini iki yüzey de buradan alır."""
    from modules import files as domain
    return (f"{label} klasöründeki {len(plan)} dosyayı klasörlere taşıyayım mı? ({domain.summary(plan)}) "
            "Kısayollar ve geçici dosyalar yerinde kalır, istersen “düzenlemeyi geri al” diyebilirsin. Evet mi?")


def organize_preview(runtime, folder: str) -> str:
    """Kanonical düzenleme önizlemesinin tek sahibi: planı doğrulanmış klasörde kurar.

    Anahtar `files.ORGANIZE_FOLDERS` kapalı kümesinden çözülür; klasör gerçek değilse hiçbir plan
    kurulmaz. Bu fonksiyon dosyaları taşımaz — taşıma yalnız kullanıcının kendi "evet" cevabıyla,
    `engine_commands` onay kolunda ve o anda tazelenen planla olur."""
    resolved = runtime.files.organize_folder(folder)
    if resolved is None:
        return "Düzenlenecek klasörü güvenli biçimde doğrulayamadım; işlem başlatılmadı."
    path, label = resolved
    plan = runtime.files.plan_organize(path)
    if not plan:
        runtime._session().pending_organize = None
        return f"{label} klasöründe düzenlenecek dosya yok."
    runtime._session().pending_organize = {"folder": path, "key": folder, "label": label, "plan": plan,
                                           "stamp": runtime.files.plan_stamp(plan)}
    return organize_preview_question(label, plan)


def execute_screen_text(runtime, operation: str) -> str:
    """Shared typed/strict-fallback OCR executor; no natural-language selection.

    Always enforce the same privacy, cancellation and clipboard/note effect
    boundaries, regardless of whether the model or bounded compatibility
    protocol selected this already Core-validated operation.
    """
    from modules import requests_state
    requests_state.check()
    if operation not in {"read", "copy", "error_note"}:
        return "Ekran metni işlemi doğrulanmadı; işlem başlatılmadı."
    if (blocked := runtime.privacy.blocked("screen")):
        return blocked
    if operation == "error_note":
        text = runtime._screen_ocr(
            "Ekranda bir hata ya da uyarı mesajı varsa, Türkçe olarak tek cümleyle ne olduğunu "
            "ve olası çözümünü yaz. Hata yoksa sadece 'Hata görünmüyor' yaz."
        )
        requests_state.check()
        if not text or "Hata görünmüyor" in text:
            return "Ekranda bir hata görünmüyor."
        normalized = " ".join(text.split())
        runtime.profile.add_note_item("Ekran hatası: " + normalized)
        return "Ekrandaki hatayı notlarına ekledim: " + normalized[:200]
    text = runtime._screen_ocr(
        "Bu ekran görüntüsündeki tüm okunabilir metni olduğu gibi, satır düzenini "
        "koruyarak yaz. Yorum, başlık ya da açıklama ekleme; yalnızca metin."
    )
    requests_state.check()
    if not text:
        return "Ekranda okunabilir bir metin bulamadım."
    if operation == "read":
        return text
    copied = runtime._copy_text(text)
    if not copied:
        return "Metni çıkardım ama panoya kopyalayamadım."
    return f"Ekrandaki metni panoya kopyaladım ({len(text)} karakter). Başı: “{' '.join(text[:80].split())}…”"


def dispatch(runtime, intent: str, a: dict, command: str, cmd_lower: str) -> str:
    from modules import app_actions, requests_state
    requests_state.check()
    # Tur ölçümü: bu turda kaç eylem çalıştı (Faz 5: araç çağrısı sayısı).
    turn_metrics.note_action(getattr(runtime, '_cur_rid', ''), intent)
    match intent:
        case "windows_settings_open":
            return runtime.system_control.open_windows_settings(str(a.get("page") or ""))
        case "selfctl":
            from modules import selfctl
            return selfctl.execute(a, runtime.emit)
        case "document_export":
            from pathlib import Path
            from modules.brain_context import document_fingerprint
            document = runtime._session().last_doc
            if isinstance(document, (tuple, list)):
                document = tuple(document)
            if (a.get("document_owner") != runtime.profile.slug
                    or not a.get("document_digest")
                    or document_fingerprint(document) != a["document_digest"]):
                return "Kaydedilecek çıktı değişti; önce güncel çıktıyı seçelim."
            # Capture the validated tuple; the dialog cannot switch to a different result.
            text, source, label = document
            saved = runtime.output.save_text_result(text, source, label, preferred=a.get("format"))
            if not saved:
                return "Kaydetme iptal edildi."
            if not Path(saved).is_file() or Path(saved).stat().st_size == 0:
                return "Kayıt dosyasını doğrulayamadım; kaydedildi demiyorum."
            return f"Çıktıyı kaydettim: {saved}"
        case "screen_summary":
            # Yalnız okuma: model çağrılmaz, ekran/pencere bilgisi Windows'tan gelir.
            from modules import pc_awareness
            return pc_awareness.summary()
        case "autonomy_schedule":
            from modules import autonomy_when, pc_autonomy_queue
            parsed = autonomy_when.parse_when(str(a.get("phrase") or command))
            if not parsed.get("when"):
                return ("Zamanı anlayamadım; “yarın 09:00’da …” gibi söyle. "
                        "İşi kuyruğa eklemedim.")
            added = pc_autonomy_queue.enqueue(parsed["rest"], when=parsed["when"])
            note = f" ({parsed['note']})" if parsed.get("note") else ""
            return f"{autonomy_when.describe(parsed['when'])} için {added['text']}{note}"
        case "autonomy_on":
            from modules import pc_autonomy_queue
            return pc_autonomy_queue.set_enabled(True)["text"]
        case "autonomy_off":
            from modules import pc_autonomy_queue
            return pc_autonomy_queue.set_enabled(False)["text"]
        case "autonomy_status":
            from modules import pc_autonomy_queue
            return pc_autonomy_queue.summary()
        case "autonomy_pause":
            from modules import pc_autonomy_queue
            return pc_autonomy_queue.pause_goal(str(a.get("goal") or ""))["text"]
        case "autonomy_resume":
            from modules import pc_autonomy_queue
            return pc_autonomy_queue.resume_goal(str(a.get("goal") or ""))["text"]
        case "autonomy_cancel":
            from modules import pc_autonomy_queue
            return pc_autonomy_queue.cancel_goal(str(a.get("goal") or ""))["text"]
        case "pc_click_result":
            from modules import pc_hands
            return pc_hands.click_search_result(str(a.get("query") or ""))["text"]
        case "pc_save":
            from modules import memory_gate
            args_ = dict(a)
            if not args_.get("name"):
                ref = memory_gate.resolve_reference(command, memory_gate.last_action())
                if ref:
                    args_["name"] = ref["target"]
                    if not args_.get("window") and ref.get("window"):
                        args_["window"] = ref["window"]
            from modules import pc_files
            sonuc = pc_files.save_as(str(args_.get("window") or ""), str(args_.get("name") or ""))
            if sonuc.get("status") == "done":
                memory_gate.record_action("pc_save", args_, sonuc)
            return sonuc["text"]
        case "whatsapp_send":
            # Onay ucu: bekleyen WhatsApp mesajı onayla gönderilir. Başarılı
            # gönderimden sonra oturumdaki taslak da temizlenir; aksi hâlde
            # sonraki "gönder" eski metni yeniden göndermeye çalışırdı.
            from modules import whatsapp_ui
            result = whatsapp_ui.send_pending(confirm=True)
            if result.get("status") == "done":
                runtime._session().pending_msg = None
            return result["text"]
        case "pc_search":
            from modules import pc_hands
            return pc_hands.press_enter(str(a.get("window") or ""))["text"]
        case "pc_click_point":
            from modules import pc_hands
            return pc_hands.click_point(int(a.get("x") or 0), int(a.get("y") or 0))["text"]
        case "pc_confirm":
            # Onay akışının ucu: "onaylıyorum" → bekleyen riskli işlem çalışır.
            from modules import pc_hands
            return pc_hands.confirm_pending()["text"]
        case "pc_click":
            # 3. dilim: el. UIA önce; bulamazsa tahmin yok, tek soru. Riskli fiillerde
            # (silme/ödeme/gönderme) işlem yapılmaz, onay istenir.
            from modules import pc_hands
            return pc_hands.click(str(a.get("window") or ""), str(a.get("target") or ""))["text"]
        case "pc_type":
            from modules import pc_hands
            return pc_hands.type_text(str(a.get("window") or ""), str(a.get("target") or ""),
                                      str(a.get("text") or ""))["text"]
        case "world_events":
            # A5: GDELT kamuya açık akış; yalnız okuma, ilgi alanına göre sıralama.
            from modules import world_events
            interests = []
            try:
                interests = list((runtime.profile.settings or {}).get("news_interests") or [])
            except Exception:
                _record_failure("modules/engine_intents.py:world_events_interests")
            feed = world_events.fetch()
            if feed["status"] != "ok":
                return feed["text"]
            return world_events._text(world_events.rank(feed["items"], interests))
        case "pc_open_site":
            # Site açma = tarayıcıda gezinme: izin kapısı gerekmez, pencere içinde kalır.
            from modules import pc_hands
            address = pc_hands.type_address_bar(str(a.get("window") or "chrome"), str(a.get("text") or ""))
            if address.get("status") != "done":
                return address["text"]
            enter = pc_hands.press_enter(str(a.get("window") or "chrome"))
            return enter["text"] if enter.get("status") != "done" else f"{address['text']} {enter['text']}"
        case "screen_read_text":
            # Ekrandaki yazıyı okumak da yalnız okumadır.
            from modules import pc_vision
            if not pc_vision.available():
                # "Yazı yok" demek yanlış olurdu: bu kurulumda OCR bileşeni yok.
                return "Ekran okuma (OCR) bu kurulumda yok; ekrandaki yazıyı okuyamıyorum."
            words = pc_vision.read_screen()
            if not words:
                return "Ekrandaki yazıyı okuyamadım."
            first = [item["text"] for item in words[:12]]
            return "Ekranda şunlar yazıyor: " + ", ".join(first)
        case "screen_controls":
            # 2. dilim: pencere içini okumak da yalnız okumadır; model çağrılmaz.
            from modules import pc_awareness
            return pc_awareness.describe_window(str(a.get("window") or ""))["text"]
        case "system_diagnose":
            from modules import diagnose
            return diagnose.summary(diagnose.run(speak_flag=False, user_slug=runtime.profile.slug))
        case "screen_text":
            return execute_screen_text(runtime, a["operation"])
        case "share_control":
            # set_share is the single permission/vision/UI/audit effect owner.
            return runtime.set_share({"screen": "screen", "camera": "camera", "stop": None}[a["action"]])
        case "voice_select":
            # No second TTS identity. The existing profile writer verifies the
            # installed voice catalogue and interrupts stale speech.
            return runtime._set_voice(a["key"])
        case "voice_rate":
            # Exactly the same preference writer as the existing spoken/UI
            # controls; no new voice identity or provider fallback is created.
            from modules import engine_context, voice_runtime
            direction = a["direction"]
            prefs = runtime.profile.data["prefs"]
            saved = prefs.get("rate", -8)
            current = saved if type(saved) is int and -40 <= saved <= 40 else -8
            rate = max(-40, min(40, current + (10 if direction == "faster" else -10)))
            if not engine_context.set_profile_rate(runtime.profile, rate, lane=voice_runtime.active()):
                return "Seçilen ses kurulmadığı için konuşma hızı değiştirilmedi."
            return "Daha hızlı konuşuyorum." if direction == "faster" else "Daha yavaş konuşuyorum."
        case "conversation_table":
            return runtime._table_chat()
        case "daily_brief":
            return runtime._daily_briefing()
        case "notes_manage":
            from modules import main_planner
            if runtime._session().pending_confirm:
                return "Önce açık onayı tamamla veya iptal et; yeni not silme onayı başlatılmadı."
            if not runtime.profile.data.get("items"):
                return ActionOutcome("Not defterin zaten boş.", True)
            runtime._session().pending_confirm = {
                "action": "notes_clear",
                "owner": runtime.profile.slug,
                "digest": main_planner._notes_snapshot_digest(runtime),
            }
            return "Tüm notlarını silmemi onaylıyor musun? Evet veya hayır de."
        case "notes_add":
            # Exact user-owned text was checked for grounding by the model
            # envelope and length/nonempty value by Core. Old note timestamp,
            # profile save and last-note correction remain in domain owner.
            item_text = a["text"]
            note = runtime._add_note(item_text)
            from modules import main_planner
            main_planner.remember_note_target(runtime, note)
            return ActionOutcome(f"Not aldım: {item_text}", True)
        case "agenda_read":
            # Calendar reader remains the original Google+Jarvis read worker;
            # not a new natural language parsing entry or event mutation.
            from datetime import timedelta
            from modules import main_planner
            view, period = a["view"], a["period"]
            now = runtime.datetime.now()
            if view == "day_plan":
                return main_planner._day_plan(runtime, 1 if period == "tomorrow" else 0)
            if view == "week_plan":
                return main_planner._week_plan(runtime, period)
            if view == "upcoming":
                events = runtime.profile.upcoming(now, 5)
                if not events:
                    return "Yaklaşan bir kaydın yok."
                return "Yaklaşanlar: " + "; ".join(
                    f"{runtime.whenmod.describe(row['when'], now)} {row['title']}" for row in events
                ) + "."
            day = (now + timedelta(days=1 if period == "tomorrow" else 0)).strftime("%Y-%m-%d")
            return runtime._agenda_text(day, "Yarın" if period == "tomorrow" else "Bugün")
        case "reminder_manage":
            from modules import main_planner
            return main_planner.reminder_change_preview(runtime, a)
        case "browser_page":
            from modules import browser
            return browser.summarize(a["url"])
        case "media_search":
            from modules import media
            if (blocked := runtime.privacy.blocked("web")):
                return blocked
            service = a["service"]
            if service == "music_home":
                return media.open_music()
            if service == "youtube_home":
                return (media.youtube("", browser=a["browser"])
                        if "browser" in a else media.youtube(""))
            if service == "youtube":
                return media.youtube(a["query"])
            return media.spotify(a["query"])
        case "handoff_manage":
            from modules import handoff, requests_state
            if (blocked := runtime.privacy.blocked("web")):
                return blocked
            try:
                return handoff.execute_typed(
                    a["operation"], where=a.get("where"),
                    text=a.get("text", ""), when=a.get("when"))
            except (requests_state.Cancelled, PermissionError):
                raise
            except Exception as exc:
                runtime._record_failure("modules.engine_intents:handoff_manage")
                return handoff.explain_error(exc)
        case "filesend_transfer":
            from modules import filesend
            return filesend.transfer_typed(runtime.profile.slug, a["operation"], a.get("query", ""))
        case "pc_guide_start":
            from modules import pc_guide
            # The only model-owned effect is starting the existing read-only
            # guided-overlay worker. The goal stays user-grounded, while the
            # domain retains profile, screen privacy and Windows checks.
            return pc_guide.handle(runtime.profile, "PC yardımı: " + a["goal"])
        case "notify_manage":
            from modules import notify
            operation = a["operation"]
            if operation in {"enable", "test"} and (blocked := runtime.privacy.blocked("web")):
                return blocked
            return notify.execute_typed(operation, runtime.profile.data["prefs"], runtime.profile.save)
        case "hoca_control":
            from config import load_settings
            from modules import hoca
            settings = load_settings()
            if not bool(settings.get("hoca_enabled", True)):
                return "Hoca modu kapalı. Ayarlardan etkinleştirip tekrar dene."
            try:
                message = hoca.control_typed(
                    runtime.profile, operation=a["operation"], step=a["step"],
                    question=a["question"], answer=a.get("answer", ""),
                    started=a.get("started"), course_id=a.get("course_id"),
                )
            except hoca.HocaError as exc:
                return str(exc)
            if settings.get("hoca_voice_full"):
                try:
                    runtime._session().speech_override = runtime.richtext.speakable(message)
                except Exception:
                    runtime._record_failure("modules.engine_intents:hoca_control_voice")
            return message
        case "hoca_start":
            from modules import requests_state, hoca
            from config import load_settings
            requests_state.check()
            if not bool(load_settings().get("hoca_enabled", True)):
                return "Hoca modu kapalı. Ayarlardan etkinleştirip tekrar dene."
            try:
                source = (hoca._research_source(a["topic"])
                          if a.get("research") is True else None)
                topic=a["topic"]
                kind=a.get("source_kind")
                if kind is not None:
                    from modules import hoca_video
                    if kind=="video":
                        if blocked:=runtime.privacy.blocked("web"):
                            return blocked
                        source=hoca_video.video_source(a["source_ref"])
                    elif kind=="file":
                        source=hoca_video.file_source(a["source_ref"])
                    else:
                        return "Ders kaynağı doğrulanamadı."
                    topic=source["label"]
                requests_state.check()
                kwargs={"level":a.get("level",""),"source":source}
                if "course_name" in a:
                    from modules import hoca_workspace, text_fold
                    from modules.personalization import _LOCK
                    with _LOCK:
                        matches=[c for c in hoca_workspace.list_courses(runtime.profile)
                                 if text_fold.fold(c.get("name"))==text_fold.fold(a["course_name"])]
                        if len(matches)!=1:
                            return ("Bu adla birden fazla ders var; ders adını Çalışma ekranından seç."
                                    if matches else "Bu adla kayıtlı ders bulamadım. Çalışma ekranındaki ders adını söyle.")
                        kwargs["course_id"]=matches[0]["id"]
                lesson = hoca.start(runtime.profile, topic, **kwargs)
                requests_state.check()
                source_line = f" Kaynak: {source['url']}" if source and source.get("url") else ""
                if kind=="video" and source and not source.get("full"):
                    source_line += " Kaynak yalnız videonun başlığı ve açıklaması; konuşmasını bilmiyorum."
                from modules.personalization import _LOCK
                with _LOCK:
                    if hoca.active(runtime.profile) is not lesson:
                        raise hoca.HocaError("Ders değişti; eski anlatım gösterilmedi.")
                    target=(lesson,hoca.current_step(runtime.profile))
                message = (f"Hoca modu: {lesson['topic']}, {len(lesson['steps'])} adım."
                           + source_line + "\n\n" + hoca._lesson_text(runtime.profile,target))
                # Preserve the existing Hoca full-speech preference after the
                # semantic start parser was retired. The same Voice Front still
                # owns the actual playback and selected voice identity.
                if load_settings().get("hoca_voice_full"):
                    try:
                        runtime._session().speech_override = runtime.richtext.speakable(message)
                    except Exception:
                        runtime._record_failure("modules.engine_intents:hoca_start_voice")
                return message
            except hoca.HocaError as exc:
                return str(exc)

        case "tasks_manage":
            from modules import tasks
            operation = a["operation"]
            if operation == "list":
                return ActionOutcome(tasks.list_text(runtime.profile), True)
            if operation == "clear_done":
                return tasks.clear_done_preview(runtime.profile, runtime._session())
            if operation == "add":
                task = tasks.add(runtime.profile, a["text"])
                return ActionOutcome(f"Görev ekledim: {task['text']}.", True)
            if operation == "delete":
                from modules import personalization
                with personalization._LOCK:
                    matches = [task for task in runtime.profile.data.get("tasks", [])
                               if task.get("text") == a["text"]]
                    if len(matches) != 1:
                        return ActionOutcome("Bu adla tek bir görev bulamadım; hiçbir görev silinmedi.", False)
                    return app_actions.voice({"action": "task_delete", "params": {"tid": matches[0]["id"]}},
                        runtime._session(), runtime.profile, runtime.emit, command)
            completed = tasks.complete_exact(runtime.profile, a["text"])
            if completed is None:
                return ActionOutcome("Bu adla tek bir açık görev bulamadım; "
                                     "hiçbir görevi tamamlandı olarak işaretlemedim.", False)
            return ActionOutcome(f"“{completed}” görevini tamamlandı olarak işaretledim.", True)
        case "kb_query":
            from modules import kb
            return kb.answer(runtime.profile, a["question"])
        case "worktrack_read":
            from modules import worktrack
            return worktrack.report(a["kind"], a.get("project"))
        case "filesend_select":
            from modules import filesend
            return filesend.select_pending(runtime.profile.slug, a["index"])
        case "filesend_cancel":
            from modules import filesend
            return filesend.cancel_pending(runtime.profile.slug)
        case "file_organize_undo":
            from modules import requests_state
            requests_state.check()
            restored = runtime.files.undo_organize(runtime.profile.slug)
            return ("Geri alınacak bir düzenleme kaydı yok." if restored is None
                    else f"{restored} dosyayı eski yerine taşıdım.")
        case "study_read":
            from modules import engine_tools
            return engine_tools.study_read(runtime, a["view"])
        case "workbench_followup":
            from modules import workbench
            return workbench.followup_typed(
                runtime.profile.slug, command,
                expected_digest=str(a.get("expected_digest") or ""),
                fmt=a.get("format"),
            )
        case "user_manage":
            from modules import user_command_domain
            return user_command_domain.user_manage(runtime, a)
        case "macro_teach":
            from modules import user_command_domain
            return user_command_domain.macro_teach(runtime, a)
        case "macro_manage":
            from modules import user_command_domain
            return user_command_domain.macro_manage(runtime, a)
        case "learning_manage":
            if a.get('operation') in ('preference.list','preference.reset'):
                from modules import persona
                return persona.manage(runtime.profile,a,session=runtime._session())
            from modules import learning
            return learning.execute_typed(runtime.profile, a)
        case "git_publish":
            from modules import git_publish
            import updater
            if not git_publish.requested(command):
                return "GitHub yayını için tam ‘git yükle’ komutunu yaz."
            try:
                verified = updater.verify_sync()
                if verified.get("sync_state") in ("diverged", "unknown", "offline"):
                    return "GitHub'a yüklemedim: " + str(verified.get("sync_msg") or "durum güvenli değil")
                return git_publish.publish_worktree("kullanıcının onaylı GitHub yayın isteği")
            except Exception as exc:
                runtime._record_failure("modules.engine_intents:git_publish")
                return f"GitHub'a yükleyemedim: {exc}"
        case "system_update":
            import updater
            action = updater.command_request(command)
            if action is None:
                return "Güncelleme için açık ve tam bir kontrol ya da kurulum komutu yaz."
            try:
                note = (updater.install_latest() if action == "install"
                        else updater.check(apply_now=False, force=True))
                if note:
                    return note + (" Jarvis'i kapatıp açınca devreye girer." if action == "install"
                                   else " Kurmak için açıkça ‘güncellemeyi kur’ de.")
                status = updater.status()
                if status["error"] and not status["sha"]:
                    return "Güncellemeye bakamadım: " + status["error"].split(" ", 2)[-1]
                return "Zaten en güncel sürümdesin." + (f" ({status['msg']})" if status["msg"] else "")
            except Exception as exc:
                runtime._record_failure("modules.engine_intents:system_update")
                return f"Güncellemeye bakamadım: {exc}"
        case "app_action":
            result=app_actions.voice(a, runtime._session(), runtime.profile, runtime.emit, command)
            if 'bu işlem kayıtlı değil' in str(result).casefold():
                from modules import goal_executor
                if not goal_executor.active():return goal_executor.run(runtime,command,initial_failure=str(result))
            return result
        case "app_open":
            # Target came from a typed clarify proposal and was re-validated by brain_core_map.
            from modules.command_execution import open_app
            return open_app(runtime, str(a.get("name") or ""))
        case "app_close":
            # Only opens the existing confirmation; close_application runs after approval.
            from modules.command_execution import request_close_app
            return request_close_app(runtime, str(a.get("name") or "")) or "Uygulama adı doğrulanamadı; kapatma işlemi başlatılmadı."
        case "file_action":
            from pathlib import Path
            from modules import nxapi
            operation = str(a.get("operation") or "")
            if operation == "list":
                rows = nxapi.list_files(limit=25).get("files", [])
                if not rows:
                    return "İzinli klasörlerinde dosya bulamadım."
                return "Dosyalar:\n" + "\n".join(
                    f"- {row.get('name') or Path(str(row.get('path') or '')).name} — {row.get('where') or row.get('folder') or ''}".rstrip(" —")
                    for row in rows
                )

            def exact(value):
                if not isinstance(value, str):
                    return None
                checked = nxapi.allowed(value)
                return checked if checked is not None and checked.is_file() else None

            if operation == "compare":
                raw_paths = a.get("paths")
                if not isinstance(raw_paths, (list, tuple)):
                    return "Karşılaştırılacak dosyalar doğrulanamadı."
                paths = [exact(value) for value in raw_paths]
                if any(value is None for value in paths):
                    return "Karşılaştırılacak dosyalardan biri artık erişilebilir değil."
                from modules import main_documents
                return main_documents.execute_file_selection(
                    runtime, {"operation": "compare", "paths": [str(value) for value in paths]})

            path = exact(a.get("path"))
            if path is None:
                return "Bu dosyaya artık erişemiyorum; işlem başlatılmadı."
            path_s = str(path)
            from modules import main_documents
            if operation == "summarize":
                selection = {"operation": "ozet", "paths": [path_s]}
                if a.get("format"):
                    selection["options"] = {"format": a["format"]}
                return main_documents.execute_file_selection(runtime, selection)
            if operation == "analyze":
                question = a.get("question")
                if isinstance(question, str) and question.strip():
                    return main_documents.execute_file_selection(
                        runtime, {"operation": "ask", "paths": [path_s],
                                  "options": {"question": question.strip()}})
                selection = {"operation": "analiz", "paths": [path_s]}
                if a.get("format"):
                    selection["options"] = {"format": a["format"]}
                return main_documents.execute_file_selection(runtime, selection)
            if operation == "open":
                nxapi.open_path(path_s)
                return f"{path.name} dosyasını açtım."
            if operation == "locate":
                row = nxapi.describe_file(path_s) or {}
                where = row.get("where") or row.get("folder") or str(path.parent)
                return f"{path.name} — {where}"
            if operation == "translate":
                return runtime._translate_file(path_s, str(a.get("target") or ""))
            if operation == "convert":
                fmt = str(a.get("format") or "")
                saved = runtime.output.convert_document(path_s, fmt)
                return (f"Dosyayı {fmt.upper()} formatında kaydettim: {saved['path']}" + ('\n' + saved['note'] if saved['note'] else '')) if saved else "Dönüştürme iptal edildi."
            return "Bu dosya işlemi Core tarafından doğrulanmadı."

        case "file_mutate":
            # Natural-language parsing is already complete; only the typed Core payload reaches the executor.
            from modules import file_ops
            return file_ops.execute_typed(
                str(a.get("operation") or ""),
                owner=runtime.profile.slug,
                path=str(a.get("path") or ""),
                folder=str(a.get("folder") or ""),
                name=str(a.get("name") or ""),
                content=str(a.get("content") or ""),
            )

        case "file_organize":
            # Önizleme tek sahibinden: plan gerçek klasörde kurulur, burada HİÇBİR dosya taşınmaz.
            return organize_preview(runtime, str(a.get("folder") or ""))

        case "folder_analyze":
            # PR3C-4: kanonical anahtarlar burada gerçek klasör kimliğine çözülür; salt-okuma + KB
            # dizine ekleme + en çok bir model çağrısı yürütücünün kendi sınırlarıdır.
            from modules import folder_analysis
            return folder_analysis.analyze_turn(runtime.profile, a, command)

        case "watcher_manage":
            # Typed Brain/Core operation enters the domain adapter; no raw utterance is re-parsed.
            from modules import watcher
            return watcher.apply(runtime.profile.slug, a.get("watcher"))

        case "translate":
            text = str(a.get("text") or "").strip()
            target = str(a.get("target") or "").strip() or "Kaynak Türkçe ise İngilizce; diğer dillerde Türkçe"
            if not text:
                return "Çevirmemi istediğin metni sohbet alanına yaz."
            result = runtime.tr.translate(text, target)
            runtime._session().last_doc = (result, "", "ceviri")
            runtime._session().speech_override = "Çeviri hazır, sohbet ekranına yazdım."
            return result

        case "task":
            from modules import goal_executor
            return goal_executor.run(runtime,command)
        case "level_set":
            runtime._session().pending_level = None   # yeni açık istek eski "ses mi parlaklık mı?" sorusunu geçersiz kılar
            level = max(0, min(100, int(a["level"])))
            if a["property"] == "volume":
                if not runtime.system_control.set_volume(level):
                    from modules import session_state
                    session_state.clear_property(runtime._session())
                    return ActionOutcome("Ses seviyesini ayarlayamadım.", False)
                # An accepted Windows API write is NOT proof of the resulting
                # system state. Only a fresh endpoint readback may authorize
                # the success claim or the next-turn level context.
                measured = runtime.system_control.current_volume()
                if type(measured) is int and measured == level:
                    _remember(runtime, "volume")
                    return ActionOutcome(f"Ses seviyesini yüzde {level} yaptım.", True)
                from modules import session_state
                session_state.clear_property(runtime._session())
                return ActionOutcome(
                    "Ses ayarı gönderildi ancak gerçek seviyeyi doğrulayamadım; "
                    "işlemi başarılı saymıyorum.", False)
            if runtime.system_control.set_brightness(level):
                _remember(runtime, "brightness")
                return ActionOutcome(f"Ekran parlaklığını yüzde {level} olarak ayarladım.", True)
            from modules import session_state
            session_state.clear_property(runtime._session())
            return ActionOutcome("Ekran parlaklığını doğrulayamadım.", False)
        case "audio_action":
            # Eski ham "ses" dallarının tek sahibi: durum tersine çevrilmez, seviye adımı aynı owner'da.
            control = runtime.system_control
            action = str(a.get("action") or "")
            if action == "mute":
                if control.is_muted():
                    return ActionOutcome("Ses zaten kapalı (sessizde).", True)
                ok = bool(control.set_mute(True))
                return ActionOutcome("Sesi kapattım, bilgisayar sessizde." if ok else "Sesi kapatamadım.", ok)
            if action == "unmute":
                if not control.set_mute(False):
                    return ActionOutcome("Sesi açamadım.", False)
                lvl = control.current_volume()
                return ActionOutcome("Sessizi kaldırdım." + (f" Ses yüzde {lvl}." if lvl is not None else ""), True)
            if action == "open":
                if control.is_muted():
                    # Do not claim a successful unmute when the OS rejected it.
                    if not control.set_mute(False):
                        return ActionOutcome("Sesi açamadım.", False)
                    lvl = control.current_volume()
                    return ActionOutcome("Sessizi kaldırdım." + (f" Ses yüzde {lvl}." if lvl is not None else ""), True)
                return runtime._volume_step(15, "arttırdım")
            if action == "volume_up":
                return runtime._volume_step(15, "arttırdım")
            if action == "lower":
                return runtime._volume_step(-10, "kıstım")
            return "Ses isteği Core tarafından doğrulanmadı."
        case "media_action":
            action = str(a.get("action") or "")
            if action not in {"next", "prev", "play_pause"}:
                return "Medya isteği Core tarafından doğrulanmadı."
            if not runtime.system_control.media_control(action):
                return ActionOutcome("Medya komutu işletim sistemine gönderilemedi.", False)
            if action == "next":
                return "Sonraki şarkıya geçiliyor."
            if action == "prev":
                return "Önceki şarkıya dönülüyor."
            return "Medya oynatıcısı tetiklendi."
        case "visual_create":
            # Visual kind is a closed Brain proposal revalidated by Core; this opens only the source question.
            from modules import visual_chat
            return visual_chat.begin(runtime, command, str(a.get("kind") or ""))
        case "screen_capture":
            return runtime.desktop.screenshot()
        case "shutdown_request":
            runtime._session().pending_confirm = "shutdown"
            return "Bilgisayarı kapatmamı onaylıyor musun? Evet ya da hayır de."
        case "shutdown_cancel":
            if runtime.system_control.cancel_shutdown() is False:
                return ActionOutcome("Kapatma iptal komutu kabul edilmedi; iptal edildi demiyorum.", False)
            return ActionOutcome("Zamanlanmış bilgisayar kapatma işlemini iptal ettim.", True)
        case "fast_time":
            return "Saat " + runtime.time.strftime("%H:%M")
        case "fast_date":
            return runtime.time.strftime("Bugün %d.%m.%Y, ") + runtime._DAYS[runtime.time.localtime().tm_wday]
        case "fast_system_status":
            return runtime.desktop.system_status()
        case "fast_speech_stop":
            # A speech-only command must never cancel a Core/GoalState job.
            runtime.voice.stop_speaking()
            return "Konuşmayı durdurdum."
        case "screen_analyze":
            if (msg := runtime.privacy.blocked("screen")):
                return msg
            image_path = runtime.os.path.join(runtime.tempfile.gettempdir(), "jarvis_screen.png")
            try:
                if runtime.vision.mode() == "camera":
                    image_path = runtime.vision.snapshot_path() or image_path
                else:
                    runtime.desktop.screenshot(image_path)
                question = str(a.get("question") or "").strip() or (
                    "Ekran görüntüsünü gerçekten görsel olarak analiz et. Önce aktif/öne çıkan pencere veya uygulamanın ne olduğunu, "
                    "sonra görünen ana içerikleri, okunabilen önemli metinleri, uyarı/hata varsa onu anlat. Jarvis'in kendi "
                    "panelindeki CPU, RAM, servis veya sistem durumu kutularını kullanıcı özellikle sistem durumunu sormadıysa "
                    "cevabın ana konusu yapma. Görüntüde ne olduğunu kısa ve somut Türkçe anlat; görüntüde olmayan bilgi uydurma."
                )
                return runtime.ask_image(image_path, question, runtime.profile.system_prompt(channel=runtime._cur_source or 'yazı'))
            except Exception as e:
                runtime._record_failure('main.py:handle')
                from modules import failure_policy
                return "Ekran resmi işlenemedi: " + failure_policy.user_message(e)
            finally:
                try:
                    runtime.os.remove(image_path)
                except OSError:
                    pass
        case "reminder":
            from modules import main_planner
            return main_planner.reminder_core(runtime, a, command, cmd_lower)
        case "notes_read":
            if a.get("which") == "count":
                return ActionOutcome(f"Not defterinde {len(runtime.profile.data.get('items', []))} notun var.", True)
            if a.get("which") == "search":
                from modules import main_planner
                return main_planner.notes_search(runtime, str(a.get("query") or ""), a.get("window"))
            if a.get("which") == "summary":
                from modules import main_planner
                return main_planner.notes_summary(runtime, a.get("id"))
            if a.get("which") == "one":
                note = next((n for n in runtime.profile.data["items"] if str(n.get("id")) == str(a.get("id"))), None)
                if note is not None:
                    from modules import main_planner
                    main_planner.remember_note_target(runtime, note)
                return ActionOutcome(f"Notun: {note['text']}" if note else "Bu notu bulamadım.", note is not None)
            return ActionOutcome(runtime._notes_text(), True)
        case "notes_write":
            from modules import main_planner, personalization, requests_state
            # Atomic check-and-effect with the Profile owner's existing
            # reentrant lock; no second writer, store or authority is created.
            # Without it another request could change the note after digest
            # check but before delete/update.
            with personalization._LOCK:
                matches = [n for n in runtime.profile.data.get("items", [])
                           if isinstance(n, dict) and str(n.get("id")) == str(a.get("id"))]
                if len(matches) != 1:
                    return ActionOutcome("Not hedefi artık tek değil veya bulunamadı; değiştirmedim.", False)
                note = matches[0]
                digest = a.get("expected_note_digest")
                if (not isinstance(digest, str) or len(digest) != 64
                        or main_planner.note_snapshot_digest(note) != digest):
                    return ActionOutcome("Not son gözlemden beri değişti; hiçbir işlem yapılmadı.", False)
                requests_state.check()
                if a.get("operation") == "delete":
                    old = str(note["text"])
                    if not runtime.profile.delete_note_item(note["id"]):
                        return ActionOutcome("Not silme işlemi doğrulanamadı; silindi demiyorum.", False)
                    from modules import session_state
                    session_state.clear_note(runtime._session())
                    return ActionOutcome(f"Notu sildim: {old}", True)
                if a.get("operation") == "update":
                    text = a.get("text")
                    if not isinstance(text, str) or not text.strip():
                        return ActionOutcome("Yeni not metni doğrulanmadı; değiştirmedim.", False)
                    old_text = note["text"]
                    note["text"] = text
                    try:
                        runtime.profile.save()
                    except Exception:
                        runtime._record_failure("modules/engine_intents.py:notes_write_save")
                        note["text"] = old_text
                        raise
                    main_planner.remember_note_target(runtime, note)
                    return ActionOutcome(f"Düzelttim: {note['text']}", True)
                return ActionOutcome("Bu not işlemi Core tarafından doğrulanmadı.", False)
        case "weather":
            location = str(a.get("location") or "").strip()
            pending_reply = a.get("pending_location")
            if pending_reply:
                session = runtime._session()
                if not session.pending_weather_location:
                    return ActionOutcome("Bekleyen hava durumu sorusu artık açık değil.", False)
                if pending_reply == "cancel":
                    session.pending_weather_location = False
                    return "Hava durumu aramasını iptal ettim."
                if not location:
                    return "Hangi şehir için hava durumuna bakayım?"
                session.pending_weather_location = False
            return runtime._weather(location or None)
        case "city_set":
            # BRAIN-03 dilim 1: hedef Brain'in önerisi, biçim Core'un hükmü; burası tek yazma yeri.
            city = str(a.get("location") or "")
            runtime.profile.set_pref("city", city)
            return ActionOutcome(f"Şehrini {city} olarak kaydettim; hava durumuna bu şehre göre bakacağım.", True)
        case "city_reset":
            runtime.profile.data["prefs"].pop("city", None)
            runtime.profile.save()
            return ActionOutcome("Kayıtlı şehrini sildim; artık bulunduğun konuma göre bakacağım.", True)
        case "message_continue":
            pending = runtime._session().pending_msg
            if pending is None or pending.get("stage") not in a["stages"]:
                return ActionOutcome("Bekleyen mesaj adımı değişti. Mesaj işlemi başlatılmadı.", False)
            return runtime._message_step(command, runtime._tr_lower(command)) or "Mesaj yanıtı doğrulanamadı."
        case "message_send":
            # BRAIN-03 dilim 2: alıcı/gövde Core'da doğrulandı; oturum ve gönderim onayı mevcut
            # `pending_msg` protokolünde kalır. Onay kullanıcının KENDİ cevabıdır; burada
            # gönderim başlamaz, gönderim onayı olmadan hiçbir efekt yürümez.
            runtime._session().pending_msg = {"to": str(a.get("recipient") or ""),
                                             "text": str(a.get("body") or ""), "stage": "to"}
            return runtime._message_step(None, "") or "Mesaj isteğini anlayamadım; alıcıyı ve metni söyler misin?"
        case "message_read":
            # Read-only: the model selected the capability, Core validates the
            # closed channel/scope, and the UI reader never sends or invents text.
            from modules import whatsapp_vision
            return whatsapp_vision.read_last_text()
        case "contacts_manage":
            # Kişi defteri yalnız ETKİN kullanıcının profilidir; numara Core'da normalleşti.
            contacts = runtime.profile.data.setdefault("contacts", {})
            if a.get("operation") == "list":
                return ("Kayıtlı kişiler: " + ", ".join(contacts) + "." if contacts
                        else "Kayıtlı kişi yok. \"kişi ekle Ahmet 0532 123 45 67\" diyebilirsin.")
            name, phone = str(a.get("name") or ""), str(a.get("phone") or "")
            if not name or not phone:
                return "Kişi kaydı doğrulanamadı; defter değişmedi."
            contacts[name] = phone
            runtime.profile.save()
            return f"{name} kişisini kaydettim. Artık WhatsApp mesajları daha güvenilir gider."
        case "meeting_prepare":
            from modules import meeting_prep
            if blocked := runtime.privacy.blocked("web"):
                return blocked
            return meeting_prep.handle_typed(runtime.profile, runtime.datetime.now(), hint=a["hint"])
        case "mail_read":
            from modules import engine_tools
            return engine_tools.mail_read_typed(runtime, a["source"])
        case "outlook_draft":
            from modules import outlook
            # Mail is read-only; only the selected reply TEXT is returned.
            # Outlook's send, save, reply and status mutation APIs are absent.
            return outlook.draft_typed(
                runtime.ask, index=a.get("index"), sender=a.get("sender"))
        case "finance_alert_manage":
            from modules import finance_alert_commands
            return finance_alert_commands.execute_typed(runtime.profile.slug, a)
        case "finance_read":
            # Core yalnız biçim hükmü verdi; veri çekme ve biçimlendirme finans domain'inindir.
            from modules import finance
            return finance.answer_request(finance.request_from_slots(a)) or ""
        case "photo_cancel":
            owner = runtime.profile.slug
            current = runtime._pending_photo.get(owner)
            if (runtime._session()._in_multi or not isinstance(current, dict)
                    or str(current.get("path")) != a.get("path")
                    or current.get("t") != a.get("t")
                    or current.get("origin_request_id") != a.get("origin_request_id")):
                return ActionOutcome("Bekleyen fotoğraf değişti veya artık açık değil.", False)
            runtime._pending_photo.pop(owner, None)
            return "Tamam, fotoğrafla bir şey yapmıyorum."
        case "photo_action":
            # Operation and path are Core-validated; the domain executor only applies them.
            from modules import main_documents
            path = str(a.get("photo") or "")
            owner = runtime.profile.slug
            photos = getattr(runtime, "_pending_photo", {})
            snapshot = a.get("pending_photo_snapshot")
            if snapshot is not None:
                from modules.brain_entry import _pending_photo_row
                current = _pending_photo_row(runtime, owner)
                if (not isinstance(snapshot, dict) or current is None
                        or snapshot.get("path") != path
                        or any(current.get(key) != snapshot.get(key)
                               for key in ("path", "t", "origin_request_id"))):
                    return ActionOutcome("Bekleyen fotoğraf değişti veya artık açık değil.", False)
            result = main_documents._photo_action(
                runtime, path, str(a.get("operation") or ""),
                question=str(a.get("question") or ""),
                target=str(a.get("target") or ""),
                note_text=str(a.get("note_text") or ""),
            )
            pending = photos.get(owner)
            if (snapshot is not None and isinstance(pending, dict)
                    and all(pending.get(key) == snapshot.get(key)
                            for key in ("path", "t", "origin_request_id"))):
                photos.pop(owner, None)
            return result
        case _:
            if runtime.vision.mode():
                shot = None
                try:
                    shot = runtime.vision.snapshot_path()
                    if shot:
                        return runtime.ask_image(shot, command, runtime.profile.system_prompt(channel=runtime._cur_source or 'yazı'))
                except Exception as e:
                    runtime._record_failure('main.py:handle')
                    from modules import failure_policy
                    return "Görüntüyü işleyemedim: " + failure_policy.user_message(e)
                finally:
                    if shot:
                        try:
                            runtime.os.remove(shot)
                        except OSError:
                            pass
            raw = runtime.chat(command, runtime._sys_prompt(command), user=runtime.profile.slug)
            from config import load_settings
            from modules import advisory_router, tone_guard
            # Bu yol işlem çalıştıramaz; cevap "onay verir misin" diye biterse
            # kullanıcı yapılacağını sanıyor. Kalıp atılır, cevap korunur.
            return tone_guard.strip_permission_bait(
                advisory_router.finalize(command, raw, settings=load_settings()))
