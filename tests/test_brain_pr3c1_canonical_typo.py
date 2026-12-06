"""PR3C-1: canonical yazım toleransı — iki kaybedilen kullanıcı davranışı.

PR #507 sonrası `chromu acar misin` ve `şu pdfyi worde cevir` hiçbir doğrulanmış yeteneğe
bağlanmıyordu (ölçüldü: capability yok, etki yok, genel cümle çiti). Bu dosya toleransı
*yalnız* canonical Understanding katmanında kilitler:

- düzeltilmiş/katlanmış görünüm yürütülebilir komut değildir; ikinci `handle()` geçişi yoktur,
- uygulama hedefi yalnız kapalı `app_identities.APPS` kimliğine katlanmış eşitlik/tek düzenleme
  ile çözüldüğünde `app.open` doğar; çözülemezse etki değil netleştirme sorusu doğar,
- `worde çevir` dil çevirisi değil dosya dönüştürmedir; doğrulanmış dosya referansı yoksa hangi
  dosya olduğu sorulur.

Üretim zinciri sınanır (`brain_entry.prepare → handoff → EngineContext.handle`); canlı kullanıcı
state'i okunmaz ve kullanıcının gerçek dosyalarına yazılmaz.
"""
from __future__ import annotations

import unittest
from pathlib import Path
from unittest.mock import Mock, patch

import test_brain_closeout_a  # noqa: F401  (shared test stubs)
import test_brain_pr3b_legacy_front_door_authority as pr3b
import test_brain_production_entry as fx
from modules import brain_entry, app_identities, nxapi
from modules.brain_contracts import ContextReference, RequestKind
from modules.brain_understanding import (APP_CLOSE_CAPABILITY, APP_OPEN_CAPABILITY, APP_TARGET_MISSING,
                                         FILE_CONVERT, FILE_TARGET_UNRESOLVED)


def file_ref(path, owner=fx.OWNER):
    path = str(path)
    return ContextReference(
        id=path,
        kind="file",
        source="nxapi.file_inventory",
        owner=owner,
        provenance={"inventory_scope": "global_pc", "path": path, "name": Path(path).name},
    )


class AliasVerificationTests(unittest.TestCase):
    """Hedef çözümlemesi kapalı sabit listeye bağlıdır; liste dışı ya da çoklu eşleşme fail-closed."""

    def test_exact_and_one_edit_forms_resolve_to_the_static_alias(self):
        for spoken, alias in (("chrome", "chrome"), ("chromu", "chrome"), ("chrome'u", "chrome"),
                              ("not defterini", "not defteri")):
            with self.subTest(spoken=spoken):
                self.assertEqual(app_identities.verified_alias(spoken), alias)

    def test_an_unknown_or_ambiguous_target_is_not_resolved(self):
        self.assertIsNone(app_identities.verified_alias("qwerty"))
        # Tam eşleşme yokken iki sabit kimlik de tek düzenleme uzaklığındaysa hedef seçilmez.
        with patch("modules.app_identities.APPS", {"alpha": "a.exe", "alpah": "b.exe"}):
            self.assertIsNone(app_identities.verified_alias("alph"))
        # Tam eşleşme tek başına kesin kanıttır.
        with patch("modules.app_identities.APPS", {"alpha": "a.exe", "alpah": "b.exe"}):
            self.assertEqual(app_identities.verified_alias("alpha"), "alpha")

    def test_the_resolver_never_reads_raw_text_paths_or_installed_apps(self):
        # Çözümleme yalnız sabit tablodan okur: kurulu-uygulama taraması (makineye özgü) burada
        # ikinci bir kimlik otoritesi değildir.
        with patch("modules.system_control._match_installed",
                   side_effect=AssertionError("kurulu uygulama taraması çözümleme otoritesi değildir")):
            self.assertEqual(app_identities.verified_alias("chromu"), "chrome")


class _TypoToleranceHarness(pr3b._RawDoorHarness):
    def with_document(self, name="rapor.pdf"):
        path = Path(self.temp.name) / name
        path.write_bytes(b"%PDF-1.4\n")
        rows = [{"path": str(path), "name": name, "ext": path.suffix}]
        original = brain_entry.build_candidates
        candidates = patch.object(
            brain_entry, "build_candidates",
            lambda **kw: original(**{**kw, "file_reader": lambda *, limit: rows[:limit]}),
        )
        candidates.start()
        self.addCleanup(candidates.stop)
        roots = patch.object(nxapi, "_roots", return_value=[Path(self.temp.name)])
        roots.start()
        self.addCleanup(roots.stop)
        return path


class ProductionChainEffectTests(_TypoToleranceHarness):
    def test_a_typoed_app_open_runs_the_verified_core_effect_exactly_once(self):
        entry, out, _handle, _feedback = self.turn("chromu acar misin")
        self.assertIs(entry.understanding.request_kind, RequestKind.CAPABILITY)
        self.ctx.system_control.open_application.assert_called_once_with("chrome")
        self.assertEqual(self.turn_texts, [], "typo turu legacy kapıya ikinci kez düşmemeli")
        self.assertIn("Chrome penceresi açık", out)

    def test_the_correctly_spelled_close_still_opens_the_existing_confirmation(self):
        # Yazım toleransı kapatma yolunu değiştirmez: doğru yazılmış kapatma tek onay sorusudur,
        # uygulama kapatılmaz ve legacy kapıya ikinci geçiş olmaz.
        entry, out, _handle, _feedback = self.turn("chrome'u kapat")
        self.assertEqual(entry.understanding.capability_hint, APP_CLOSE_CAPABILITY)
        self.assertEqual(self.ctx._session().pending_confirm, {"action": "close_app", "name": "chrome'u"})
        self.ctx.system_control.close_application.assert_not_called()
        self.assertEqual(self.turn_texts, [])
        self.assertIn("onaylıyor musun", out)

    def test_a_typoed_file_conversion_asks_the_file_question_without_an_effect(self):
        entry, out, _handle, _feedback = self.turn("şu pdfyi worde cevir")
        self.assertIs(entry.understanding.request_kind, RequestKind.CLARIFY)
        self.assertIn(FILE_TARGET_UNRESOLVED, entry.understanding.ambiguities)
        self.ctx.output.convert_document.assert_not_called()
        self.ctx.tr.translate.assert_not_called()
        self.assertIn("Hangi dosyayı", out)

    def test_a_typoed_file_conversion_with_one_verified_reference_converts_once(self):
        # "şu pdfyi" deiktik hedefi doğrulanmış referans üretmez (fail-closed soru); adı geçen
        # dosya çözümlenir ve dönüştürme tek etkiyle yürür.
        pdf = self.with_document()
        self.ctx.output.convert_document.return_value = {"path": str(pdf.with_suffix(".docx")), "note": ""}
        entry, out, _handle, _feedback = self.turn("rapor.pdf dosyasını worde cevir")
        self.assertIs(entry.understanding.request_kind, RequestKind.CAPABILITY)
        self.assertEqual(entry.understanding.arguments.get("format"), "docx")
        self.ctx.output.convert_document.assert_called_once()
        called_path, called_format = self.ctx.output.convert_document.call_args.args
        self.assertEqual(Path(called_path).resolve(), pdf.resolve())
        self.assertEqual(called_format, "docx")
        self.ctx.tr.translate.assert_not_called()
        self.assertEqual(self.turn_texts, [])
        self.assertIn("DOCX", out)

    def test_the_correctly_spelled_twins_keep_their_effects(self):
        self.turn("chrome'u açar mısın")
        self.ctx.system_control.open_application.assert_called_once_with("chrome'u")
        self.with_document()
        self.ctx.tr.translate_text_document = Mock(return_value="ÇEVİRİ")
        self.turn("rapor.pdf dosyasını İngilizceye çevir")
        self.ctx.tr.translate_text_document.assert_called_once()
        self.ctx.output.convert_document.assert_not_called()


class NegativeAndRegressionLocks(_TypoToleranceHarness):
    def test_a_mispelled_desktop_edit_still_never_reaches_the_goal_runner(self):
        # PR3C-3 bu cümleye kanonical düzenleme yeteneğini verdi: artık Goal değil, önizleme doğar.
        # Kilit hâlâ aynı yönde: yazım toleransı serbest Goal yürütmesi üretemez, önizleme taşımaz.
        # Klasör kimliği Mock sınırdan gelir; gerçek dosya efekti pr3c3'ün geçici kökteki testindedir.
        self.ctx.files.organize_folder.return_value = (Path("Masaüstü"), "Masaüstü")
        self.ctx.files.plan_organize.return_value = [(Path("Masaüstü/a.txt"), Path("Masaüstü/Belgeler/a.txt"))]
        _entry, out, _handle, _ = self.turn("masaüstünü duzenle")
        self.run_goal.assert_not_called()
        self.assertIn("taşıyayım mı", out)
        self.ctx.files.apply_organize.assert_not_called()

    def test_a_meta_question_about_the_typoed_sentence_starts_no_effect(self):
        _entry, _out, _handle, _ = self.turn('"chromu acar misin" ne demek?')
        self.ctx.system_control.open_application.assert_not_called()
        self.ctx.output.convert_document.assert_not_called()
        self.assertEqual(self.turn_texts, [])

    def test_a_multi_step_sentence_is_never_one_app_or_file_effect(self):
        _entry, _out, _handle, _ = self.turn("chromu acar misin ve worde cevir")
        self.ctx.system_control.open_application.assert_not_called()
        self.ctx.output.convert_document.assert_not_called()
        self.assertEqual(self.turn_texts, [])


if __name__ == "__main__":
    unittest.main()
