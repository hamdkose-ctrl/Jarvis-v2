"""Chat composer attachments are request-scoped context, never quoted text."""
from __future__ import annotations

import json
import os
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

from modules import brain_entry, engine_queue, nxapi
from web_chat import WebChat

OWNER = "alice"
RID = "a" * 32


class ChatAttachmentValidationTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name) / OWNER
        self.root.mkdir()
        self.patch = patch.multiple(
            nxapi,
            upload_dir=Mock(side_effect=lambda owner=None: (
                self.root if owner in (None, OWNER)
                else Path(self.temp.name) / str(owner))),
            profile_upload_allowed=Mock(side_effect=lambda path, owner=None: (
                (owner is None or owner == OWNER)
                and Path(path).resolve().is_relative_to(self.root.resolve()))),
        )
        self.patch.start()
        self.addCleanup(self.patch.stop)

    def file(self, name="a.pdf", payload=b"pdf"):
        path = self.root / name
        path.write_bytes(payload)
        return path

    def test_valid_attachment_returns_stored_name_and_canonical_path(self):
        path = self.file()
        rows = nxapi.chat_attachments(OWNER, [{"path": str(path), "name": "forged.docx"}])
        self.assertEqual(rows, ({"name": "a.pdf", "path": str(path.resolve())},))

    def test_core_accepts_the_exact_current_owner_upload_but_not_another_owner(self):
        from modules import brain_core_map
        path = self.file()
        with patch("modules.nxapi._roots", return_value=[]), \
                patch("modules.llm.current_user", return_value=OWNER):
            self.assertEqual(nxapi.allowed(path), path.resolve())
            self.assertEqual(
                brain_core_map.core_plan("files.read", {
                    "operation": "summarize", "path": str(path)}),
                ("file_action", {"operation": "summarize", "path": str(path)}))
        with patch("modules.nxapi._roots", return_value=[]), \
                patch("modules.llm.current_user", return_value="bob"):
            self.assertIsNone(nxapi.allowed(path))

    def test_none_and_empty_are_no_attachments(self):
        self.assertEqual(nxapi.chat_attachments(OWNER, None), ())
        self.assertEqual(nxapi.chat_attachments(OWNER, []), ())

    def test_path_outside_the_owner_upload_root_is_rejected(self):
        outside = Path(self.temp.name) / "outside.pdf"
        outside.write_bytes(b"pdf")
        with self.assertRaises(ValueError):
            nxapi.chat_attachments(OWNER, [{"path": str(outside)}])

    def test_extra_keys_nul_and_non_string_path_are_rejected(self):
        path = self.file()
        for item in ({"path": str(path), "kind": "x"},
                     {"path": str(path) + "\x00x"},
                     {"path": 3}):
            with self.subTest(item=item), self.assertRaises(ValueError):
                nxapi.chat_attachments(OWNER, [item])

    def test_empty_oversized_duplicate_and_too_many_are_rejected(self):
        empty = self.file("empty.pdf", b"")
        with self.assertRaises(ValueError):
            nxapi.chat_attachments(OWNER, [{"path": str(empty)}])
        big = self.file("big.pdf")
        with open(big, "r+b") as handle:
            handle.truncate(200_000_001)
        with self.assertRaises(ValueError):
            nxapi.chat_attachments(OWNER, [{"path": str(big)}])
        small = self.file()
        with self.assertRaises(ValueError):
            nxapi.chat_attachments(OWNER, [{"path": str(small)}, {"path": str(small)}])
        many = [self.file(f"f{i}.pdf") for i in range(11)]
        with self.assertRaises(ValueError):
            nxapi.chat_attachments(OWNER, [{"path": str(p)} for p in many])

    def test_symlink_is_rejected_when_the_platform_allows_creating_one(self):
        target = self.file()
        link = self.root / "link.pdf"
        try:
            os.symlink(target, link)
        except (OSError, NotImplementedError):
            self.skipTest("symlink creation is unavailable")
        with self.assertRaises(ValueError):
            nxapi.chat_attachments(OWNER, [{"path": str(link)}])


class AttachmentContextTests(unittest.TestCase):
    def test_brain_reference_carries_owner_request_and_display_metadata(self):
        refs = brain_entry._attachment_refs(OWNER, RID, [
            {"path": "C:/Users/alice/.jarvis/uploads/alice/a.pdf", "name": "a.pdf"},
            {"path": "C:/Users/alice/.jarvis/uploads/alice/b.pdf"},
        ])
        self.assertEqual([r.kind for r in refs], ["file", "file"])
        self.assertTrue(all(r.owner == OWNER for r in refs))
        self.assertEqual(refs[0].provenance["name"], "a.pdf")
        self.assertEqual(refs[1].provenance["name"], "b.pdf")
        self.assertEqual(refs[0].provenance["origin_request_id"], RID)

    def test_model_slots_expose_names_and_folders_but_not_paths(self):
        from modules.brain_model_understanding import _attached_file_count, _file_slots
        refs = brain_entry._attachment_refs(OWNER, RID, [
            {"path": "C:/Users/alice/.jarvis/uploads/alice/a.pdf", "name": "a.pdf"},
            {"path": "C:/Users/alice/.jarvis/uploads/alice/b.pdf", "name": "b.pdf"},
        ])
        rows, by_slot, _labels = _file_slots(SimpleNamespace(references=refs))
        self.assertEqual([row["slot"] for row in rows], ["file_0", "file_1"])
        self.assertEqual([row["name"] for row in rows], ["a.pdf", "b.pdf"])
        self.assertTrue(all(row["attached"] is True for row in rows))
        self.assertEqual(_attached_file_count(SimpleNamespace(references=refs)), 2)
        self.assertNotIn("Users", json.dumps(rows))
        self.assertEqual([slot for slot, _ in by_slot], ["file_0", "file_1"])


class BrainAttachmentPreparationTests(unittest.TestCase):
    def prepare(self, text, attachments):
        refs = brain_entry._attachment_refs(OWNER, RID, attachments)
        semantic = SimpleNamespace(
            owner=OWNER, request_id=RID, references=refs,
            capability_hint="", ambiguities=(), reason_codes=())
        accepted = SimpleNamespace(
            owner=OWNER, request_id=RID, references=refs,
            capability_hint="", ambiguities=(), reason_codes=("MODEL_DECIDED",))
        active = SimpleNamespace(owner=OWNER, request_id=RID, references=())
        runtime = SimpleNamespace(flags={}, profile=SimpleNamespace(slug=OWNER))
        semantic_pass = Mock(return_value=((), refs, semantic))
        with patch.multiple(
                brain_entry,
                _runtime_owner=Mock(return_value=OWNER),
                _verify_activation=Mock(),
                _build_context=Mock(return_value=active),
                _state_refs=Mock(return_value=()),
                exact_state_gate=Mock(return_value=SimpleNamespace(
                    matched=False, reason_code="NO_MATCH")),
                deterministic_fast_gate=Mock(return_value=SimpleNamespace(matched=False)),
                _semantic_pass=semantic_pass,
                apply_model_understanding=Mock(return_value=accepted),
        ):
            result = brain_entry.prepare(
                runtime, owner=OWNER, request_id=RID, text=text,
                source="yazı", attachments=attachments, model_understanding=True)
        return result, semantic_pass

    def test_explicit_attachment_suppresses_global_file_inventory_scan(self):
        attachment = [{"path": "C:/Users/alice/.jarvis/uploads/alice/ek_alfa.pdf",
                       "name": "ek_alfa.pdf"}]
        result, semantic = self.prepare(
            "ek_alfa.pdf dosyasını özetle", attachment)
        self.assertFalse(semantic.call_args.kwargs["allow_file_scan"])
        self.assertEqual(result.references[0].source, "engine_queue.attachments")

    def test_named_file_without_attachment_still_uses_bounded_scan(self):
        result, semantic = self.prepare(
            "ek_alfa.pdf dosyasını özetle", [])
        self.assertTrue(semantic.call_args.kwargs["allow_file_scan"])
        self.assertEqual(result.references, ())

    def test_attachment_pass_drops_cached_and_older_file_candidates(self):
        attachment, = brain_entry._attachment_refs(
            OWNER, RID, [{"path": "C:/uploads/alice/ek_alfa.pdf"}])
        cached, = brain_entry._attachment_refs(
            OWNER, RID, [{"path": "C:/Users/alice/Desktop/ek_alfa.pdf"}])
        build = Mock(return_value=(cached,))
        observation = SimpleNamespace(owner=OWNER, request_id=RID)
        with patch.multiple(
                brain_entry,
                build_candidates=build,
                resolve_references=Mock(return_value=(cached,)),
                neutral_observation=Mock(return_value=observation),
        ):
            _, references, _ = brain_entry._semantic_pass(
                SimpleNamespace(profile=None), owner=OWNER, request_id=RID,
                text="ek_alfa.pdf dosyasını özetle",
                active=SimpleNamespace(owner=OWNER, request_id=RID),
                allow_file_scan=False, model_only=True,
                attachments=(attachment,))
        reader = build.call_args.kwargs["file_reader"]
        self.assertEqual(tuple(reader(limit=5)), ())
        self.assertEqual(references, (attachment,))


class WebChatAttachmentTests(unittest.TestCase):
    def runtime(self, submit=None):
        profile = SimpleNamespace(name="Alice", slug=OWNER)
        engine = SimpleNamespace(submit=submit or Mock(return_value=True))
        return SimpleNamespace(_p=lambda: profile, engine=engine), engine

    def test_send_keeps_text_and_passes_validated_attachments_separately(self):
        runtime, engine = self.runtime()
        files = ({"name": "a.pdf", "path": "C:/uploads/alice/a.pdf"},)
        chat = WebChat()
        chat._runtime = runtime
        with patch.object(nxapi, "chat_attachments", return_value=files) as validate:
            self.assertTrue(chat.send("özetle", RID, [{"path": "C:/uploads/alice/a.pdf"}]))
        validate.assert_called_once_with(OWNER, [{"path": "C:/uploads/alice/a.pdf"}])
        engine.submit.assert_called_once_with(
            "özetle", "yazı", "Alice", rid=RID, attachments=files)

    def test_send_rejects_unvalidated_attachment_before_queueing(self):
        runtime, engine = self.runtime()
        chat = WebChat()
        chat._runtime = runtime
        with patch.object(nxapi, "chat_attachments", side_effect=ValueError("bad attachment")):
            with self.assertRaises(ValueError):
                chat.send("özetle", RID, [{"path": "C:/outside.pdf"}])
        engine.submit.assert_not_called()


class QueueAttachmentChannelTests(unittest.TestCase):
    def runtime(self):
        profile = SimpleNamespace(name="Alice", slug=OWNER)
        class Runtime:
            events = None
            profile = None
            secrets = SimpleNamespace(token_hex=lambda n: RID)
            requests_state = SimpleNamespace(register=Mock(return_value=True),
                                              is_cancelled=Mock(return_value=False))
            def pc_profile(self): return self.profile
            def slugify(self, value): return OWNER
            def _tr_lower(self, value): return str(value).lower()
            def _record_failure(self, where): pass
            def _emit_for(self, *args, **kwargs): pass
        runtime = Runtime()
        runtime.events = __import__("queue").Queue()
        runtime.profile = profile
        return runtime

    def test_attachment_channel_is_the_seven_tuple_not_the_chat_text(self):
        runtime = self.runtime()
        files = ({"name": "a.pdf", "path": "C:/uploads/alice/a.pdf"},)
        with patch("modules.brain_entry.fast_lane", return_value=None), \
             patch("modules.engine_queue._notify_waiting_while_busy", return_value=False):
            self.assertTrue(engine_queue.submit(
                runtime, "özetle", "yazı", "Alice", rid=RID, attachments=files))
        self.assertEqual(runtime.events.get_nowait(),
                         ("command", "özetle", "yazı", "Alice", RID, None, files))

    def test_file_panel_source_cannot_accept_chat_attachments(self):
        runtime = self.runtime()
        self.assertFalse(engine_queue.submit(
            runtime, "özetle", "dosyalar", "Alice", rid=RID,
            attachments=[{"path": "C:/uploads/alice/a.pdf"}]))
        self.assertTrue(runtime.events.empty())

    def test_non_sequence_attachments_are_rejected(self):
        runtime = self.runtime()
        self.assertFalse(engine_queue.submit(
            runtime, "özetle", "yazı", "Alice", rid=RID, attachments="C:/x.pdf"))
        self.assertTrue(runtime.events.empty())


if __name__ == "__main__":
    unittest.main()
