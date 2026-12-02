"""WhatsApp arayüz araması: kişi seçmez, onaysız mesaj göndermez."""
import sys
import types
import unittest
from unittest import mock

from modules import whatsapp_ui


def _win32gui():
    fake = types.SimpleNamespace()
    fake.EnumWindows = lambda visit, param: (
        visit(11, None),                      # WhatsApp penceresi
        visit(12, None),                      # ilgisiz pencere
    )
    fake.GetWindowText = lambda handle: "WhatsApp" if handle == 11 else "Not Defteri"
    fake.GetClassName = lambda handle: "WinUIDesktopWin32WindowClass" if handle == 11 else "Notepad"
    fake.IsWindowVisible = lambda handle: handle == 11
    fake.ShowWindow = lambda handle, how: None
    fake.SetForegroundWindow = lambda handle: 1
    return fake


class Window(unittest.TestCase):
    def test_finds_whatsapp_window(self):
        with mock.patch.dict(sys.modules, {"win32gui": _win32gui()}):
            self.assertEqual(whatsapp_ui.window(), {"handle": 11, "title": "WhatsApp"})

    def test_missing_window_is_reported(self):
        fake = _win32gui()
        fake.GetWindowText = lambda handle: "Not Defteri"
        fake.GetClassName = lambda handle: "Notepad"
        with mock.patch.dict(sys.modules, {"win32gui": fake}):
            self.assertIsNone(whatsapp_ui.window())
            self.assertEqual(whatsapp_ui.show()["status"], "no_window")


class Safety(unittest.TestCase):
    def test_send_without_confirm_only_asks(self):
        result = whatsapp_ui.send_text("merhaba")
        self.assertEqual(result["status"], "needs_confirm")
        self.assertIn("Onay", result["text"])

    def test_empty_query_is_refused(self):
        self.assertEqual(whatsapp_ui.open_search("  ")["status"], "empty")

    def test_empty_message_is_refused(self):
        self.assertEqual(whatsapp_ui.send_text("", confirm=True)["status"], "empty")


class Search(unittest.TestCase):
    def test_search_types_name_but_sends_nothing(self):
        gui = mock.MagicMock()
        pressed = []
        gui.hotkey = lambda *keys: pressed.append(keys)
        gui.press = lambda key: pressed.append((key,))
        with mock.patch.dict(sys.modules, {"win32gui": _win32gui(),
                                           "pyautogui": gui}), \
             mock.patch.object(whatsapp_ui, "show", return_value={"status": "done", "text": ""}), \
             mock.patch.object(whatsapp_ui.time, "sleep", lambda *_: None), \
             mock.patch("modules.pc_hands.write_clipboard", lambda text: True):
            result = whatsapp_ui.open_search("bitanem")
        self.assertEqual(result["status"], "done")
        self.assertNotIn(("enter",), pressed)          # gönderme yok


class Wiring(unittest.TestCase):
    """Rehberde numara yoksa WhatsApp arayüzünde aranır; onay iki adımlı."""

    def test_missing_phone_searches_whatsapp_instead_of_giving_up(self):
        from modules import messaging
        with mock.patch.object(whatsapp_ui, "open_search", return_value={"status": "done"}) as search,              mock.patch.object(whatsapp_ui, "remember_pending") as remember:
            answer = messaging.send_whatsapp("bitanem", "merhaba")
        self.assertTrue(search.called)
        self.assertTrue(remember.called)
        self.assertIn("gönder", answer)

    def test_confirm_command_is_recognised(self):
        from modules import fast_commands
        for phrase in ("gönder", "onaylıyorum"):
            self.assertEqual(fast_commands.resolve(phrase), ("whatsapp_send", {}))

    def test_other_commands_are_not_hijacked(self):
        from modules import fast_commands
        self.assertNotEqual(fast_commands.resolve("youtube aç"), ("whatsapp_send", {}))

    def test_pending_round_trip_and_send_needs_confirm(self):
        whatsapp_ui.remember_pending("bitanem", "merhaba")
        try:
            self.assertEqual(whatsapp_ui.pending()["text"], "merhaba")
            self.assertEqual(whatsapp_ui.send_pending()["status"], "needs_confirm")
        finally:
            whatsapp_ui.clear_pending()
        self.assertIsNone(whatsapp_ui.pending())


class OpenChat(unittest.TestCase):
    """The resolved chat is opened and verified before confirmation/send."""

    def test_exact_row_is_clicked_and_the_header_verified(self):
        gui = mock.MagicMock()
        gui.click = mock.MagicMock()
        headers = iter(("", "Bi Tanem"))
        with mock.patch.object(whatsapp_ui, "show", return_value={"status": "done", "text": ""}), \
             mock.patch.object(whatsapp_ui, "open_search", return_value={"status": "done", "text": ""}), \
             mock.patch("modules.whatsapp_vision.chat_header", side_effect=lambda: next(headers)), \
             mock.patch("modules.whatsapp_vision.visible_contact_rows",
                        return_value=[{"text": "Bi Tanem 02:40", "x": 120, "y": 240}]), \
             mock.patch("modules.whatsapp_vision.visible_contact_names",
                        return_value=["Bi Tanem", "Bi Tanem 02:40"]), \
             mock.patch.object(whatsapp_ui, "_window_rect", return_value=(0, 0, 900, 800)), \
             mock.patch.object(whatsapp_ui.time, "sleep", lambda *_: None), \
             mock.patch.dict(sys.modules, {"pyautogui": gui}):
            result = whatsapp_ui.open_chat("bitanem")
        self.assertEqual(result["status"], "done")
        self.assertEqual(result["name"], "Bi Tanem")
        gui.click.assert_called_once_with(120, 240)

    def test_no_exact_row_is_not_clicked(self):
        gui = mock.MagicMock()
        with mock.patch.object(whatsapp_ui, "show", return_value={"status": "done", "text": ""}), \
             mock.patch.object(whatsapp_ui, "open_search", return_value={"status": "done", "text": ""}), \
             mock.patch("modules.whatsapp_vision.chat_header", return_value=""), \
             mock.patch("modules.whatsapp_vision.visible_contact_rows",
                        return_value=[{"text": "Başka Kişi", "x": 120, "y": 240}]), \
             mock.patch("modules.whatsapp_vision.visible_contact_names", return_value=["Başka Kişi"]), \
             mock.patch.object(whatsapp_ui, "_window_rect", return_value=(0, 0, 900, 800)), \
             mock.patch.object(whatsapp_ui.time, "sleep", lambda *_: None), \
             mock.patch.dict(sys.modules, {"pyautogui": gui}):
            result = whatsapp_ui.open_chat("bitanem")
        self.assertNotEqual(result["status"], "done")
        gui.click.assert_not_called()


class SearchQuery(unittest.TestCase):
    """Yeni sözleşme (T1): tam ad korunur; ek atması aday doğrulamasıyla yapılır."""

    def test_first_candidate_is_the_full_name(self):
        self.assertEqual(whatsapp_ui.search_query("bitaneme"), "bitaneme")
        self.assertEqual(whatsapp_ui.search_query("Fatma"), "fatma")
        self.assertEqual(whatsapp_ui.search_query("Mehmet Ali Yılmaz"), "mehmet ali yilmaz")

    def test_suffix_variant_exists_for_fallback(self):
        self.assertIn("bitanem", whatsapp_ui.search_variants("bitaneme"))
        self.assertIn("tanem", whatsapp_ui.search_variants("bir taneme"))

    def test_apostrophe_is_a_suffix_boundary(self):
        self.assertEqual(whatsapp_ui.search_variants("Zeynep'e"), ["zeynep"])

    def test_short_names(self):
        self.assertEqual(whatsapp_ui.search_variants("Ay"), ["ay"])
        self.assertEqual(whatsapp_ui.open_search("a")["status"], "empty")


class Raising(unittest.TestCase):
    """Öne alma: SetForegroundWindow sessizce engellense de pencere gerçekten öne gelir."""

    def _fake(self, succeed_on=None):
        state = {"fg": 99, "calls": []}
        fake = types.SimpleNamespace()
        fake.GetWindowText = lambda h: "WhatsApp"
        fake.GetClassName = lambda h: "WinUIDesktopWin32WindowClass"
        fake.IsWindowVisible = lambda h: True
        fake.GetWindowRect = lambda h: (0, 0, 900, 800)
        fake.EnumWindows = lambda visit, param: (visit(11, None), True)[1]
        fake.ShowWindow = lambda h, how: state["calls"].append("show")
        fake.BringWindowToTop = lambda h: state["calls"].append("bring")
        fake.SwitchToThisWindow = lambda h, top: state["calls"].append("switch")
        fake.GetForegroundWindow = lambda: state["fg"]

        def setfg(handle):
            state["calls"].append("setfg")
            if succeed_on == "switch" and "switch" not in state["calls"]:
                raise OSError("engellendi")
            state["fg"] = handle if succeed_on in ("setfg", "bring", "switch") else 99
        fake.SetForegroundWindow = setfg
        return fake, state

    def test_show_reports_failure_without_typing(self):
        fake, state = self._fake(succeed_on=None)
        with mock.patch.dict(sys.modules, {"win32gui": fake, "win32con": types.SimpleNamespace(SW_RESTORE=9),
                                           "win32api": types.SimpleNamespace(GetCurrentThreadId=lambda: 1),
                                           "win32process": types.SimpleNamespace(GetWindowThreadProcessId=lambda h: (2, 0),
                                                                                 AttachThreadInput=lambda *a: None)}),              mock.patch.object(whatsapp_ui.time, "sleep", lambda *_: None):
            result = whatsapp_ui.show()
        self.assertEqual(result["status"], "failed")
        self.assertIn("hiçbir şey yazmadım", result["text"])

    def test_show_succeeds_when_raising_works(self):
        fake, state = self._fake(succeed_on="setfg")
        with mock.patch.dict(sys.modules, {"win32gui": fake, "win32con": types.SimpleNamespace(SW_RESTORE=9),
                                           "win32api": types.SimpleNamespace(GetCurrentThreadId=lambda: 1),
                                           "win32process": types.SimpleNamespace(GetWindowThreadProcessId=lambda h: (2, 0),
                                                                                 AttachThreadInput=lambda *a: None)}),              mock.patch.object(whatsapp_ui.time, "sleep", lambda *_: None):
            self.assertEqual(whatsapp_ui.show()["status"], "done")


class MainWindowSelection(unittest.TestCase):
    """The GDI+ helper is a separate window and must never be clicked through."""

    def test_gdi_helper_is_not_selected(self):
        fake = types.SimpleNamespace()
        handles = {21: ("GDI+ Window (WhatsApp.Root.exe)", "GDI+ Hook Window Class", (0, 0, 1, 1)),
                   31: ("WhatsApp", "WinUIDesktopWin32WindowClass", (10, 20, 900, 800))}
        fake.GetWindowText = lambda h: handles[h][0]
        fake.GetClassName = lambda h: handles[h][1]
        fake.GetWindowRect = lambda h: handles[h][2]
        fake.IsWindowVisible = lambda h: True
        fake.EnumWindows = lambda visit, param: (visit(21, None), visit(31, None), True)[2]
        with mock.patch.dict(sys.modules, {"win32gui": fake}):
            self.assertEqual(31, whatsapp_ui.window()["handle"])

    def test_tiny_offscreen_rect_is_restored_before_use(self):
        state = {"rect": (-25600, -25600, -25441, -25573), "moved": 0}
        fake = types.SimpleNamespace()
        fake.GetWindowRect = lambda h: state["rect"]
        fake.ShowWindow = lambda h, how: state.__setitem__("rect", (-25600, -25600, -25441, -25573))
        fake.GetSystemMetrics = lambda index: 1920 if index == 0 else 1080
        def move(handle, x, y, width, height, repaint):
            state["moved"] += 1
            state["rect"] = (x, y, x + width, y + height)
        fake.MoveWindow = move
        with mock.patch.dict(sys.modules, {"win32gui": fake, "win32con": types.SimpleNamespace(SW_RESTORE=9)}), \
             mock.patch.object(whatsapp_ui.time, "sleep", lambda *_: None):
            whatsapp_ui._ensure_visible(31)
        self.assertEqual(1, state["moved"])
        self.assertGreaterEqual(state["rect"][2] - state["rect"][0], 300)


class SendVerification(unittest.TestCase):
    """Canlı bulgu (1 Aralık 00:30): odak arama kutusundayken yapıştırma hiçbir yere düşmedi,
    Jarvis yine de "gönderme komutunu uyguladım" dedi. Artık Enter, metin ekranda görülmeden
    basılmaz; görülmezse gönderilmediği söylenir."""

    @staticmethod
    def _gui():
        gui = mock.MagicMock()
        pressed = []
        gui.hotkey = lambda *keys: pressed.append(("hotkey",) + keys)
        gui.press = lambda key: pressed.append((key,))
        return gui, pressed

    def _run(self, screen, text="merhaba"):
        gui, pressed = self._gui()
        with mock.patch.object(whatsapp_ui, "show", return_value={"status": "done", "text": ""}), \
             mock.patch.object(whatsapp_ui, "_window_rect", return_value=None), \
             mock.patch.dict(sys.modules, {"pyautogui": gui}), \
             mock.patch("modules.pc_hands.write_clipboard", lambda value: True), \
             mock.patch.object(whatsapp_ui.time, "sleep", lambda *_: None), \
             mock.patch.object(whatsapp_ui, "_screen_text", return_value=screen):
            result = whatsapp_ui.send_text(text, confirm=True)
        return result, pressed

    def test_text_that_never_landed_is_not_reported_as_sent(self):
        result, pressed = self._run("arama: bitaneme")
        self.assertEqual(result["status"], "failed")
        self.assertNotIn(("enter",), pressed)
        self.assertIn("göndermedim", result["text"])
        self.assertNotIn("uyguladım", result["text"])

    def test_enter_is_pressed_only_after_the_text_is_visible(self):
        result, pressed = self._run("Bi Tanem ... merhaba ... Bir mesaj yazın")
        self.assertEqual(result["status"], "done")
        self.assertIn(("enter",), pressed)
        self.assertIn("teslimi doğrulayamıyorum", result["text"])

    def test_an_unreadable_screen_never_presses_enter(self):
        result, pressed = self._run(None)
        self.assertEqual(result["status"], "needs_user")
        self.assertNotIn(("enter",), pressed)
        self.assertIn("Enter", result["text"])

    def test_an_unverified_send_keeps_the_pending_message(self):
        import tempfile
        from pathlib import Path
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "bekleyen.json"
            gui, pressed = self._gui()
            with mock.patch.object(whatsapp_ui, "_pending_path", return_value=path), \
                 mock.patch.object(whatsapp_ui, "open_chat",
                                   return_value={"status": "done", "text": "açtım", "name": "bitanem"}), \
                 mock.patch.object(whatsapp_ui, "show", return_value={"status": "done", "text": ""}), \
                 mock.patch.object(whatsapp_ui, "_window_rect", return_value=None), \
                 mock.patch.dict(sys.modules, {"pyautogui": gui}), \
                 mock.patch("modules.pc_hands.write_clipboard", lambda value: True), \
                 mock.patch.object(whatsapp_ui.time, "sleep", lambda *_: None), \
                 mock.patch.object(whatsapp_ui, "_screen_text", return_value="bos"):
                whatsapp_ui.remember_pending("bitanem", "merhaba")
                result = whatsapp_ui.send_pending(confirm=True)
                self.assertEqual(result["status"], "failed")
                self.assertEqual("merhaba", whatsapp_ui.pending()["text"])
        self.assertNotIn(("enter",), pressed)

    def test_pending_send_opens_the_verified_chat_before_typing(self):
        import tempfile
        from pathlib import Path
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "bekleyen.json"
            with mock.patch.object(whatsapp_ui, "_pending_path", return_value=path), \
                 mock.patch.object(whatsapp_ui, "open_chat",
                                   return_value={"status": "done", "text": "açtım", "name": "bitanem"}) as opened, \
                 mock.patch.object(whatsapp_ui, "send_text",
                                   return_value={"status": "done", "text": "gönderdim"}) as sent:
                whatsapp_ui.remember_pending("bitanem", "merhaba")
                result = whatsapp_ui.send_pending(confirm=True)
        opened.assert_called_once_with("bitanem")
        sent.assert_called_once_with("merhaba", confirm=True)
        self.assertEqual("done", result["status"])

    def test_pending_send_does_not_type_if_the_chat_cannot_open(self):
        import tempfile
        from pathlib import Path
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "bekleyen.json"
            with mock.patch.object(whatsapp_ui, "_pending_path", return_value=path), \
                 mock.patch.object(whatsapp_ui, "open_chat",
                                   return_value={"status": "needs_user", "text": "açamadım"}), \
                 mock.patch.object(whatsapp_ui, "send_text") as sent:
                whatsapp_ui.remember_pending("bitanem", "merhaba")
                result = whatsapp_ui.send_pending(confirm=True)
                self.assertEqual("merhaba", whatsapp_ui.pending()["text"])
        self.assertEqual("needs_user", result["status"])
        sent.assert_not_called()

    def test_the_whatsapp_window_is_raised_before_typing(self):
        gui, pressed = self._gui()
        order = []
        with mock.patch.object(whatsapp_ui, "show",
                               side_effect=lambda: order.append("show") or {"status": "done", "text": ""}), \
             mock.patch.object(whatsapp_ui, "_window_rect", return_value=None), \
             mock.patch.dict(sys.modules, {"pyautogui": gui}), \
             mock.patch("modules.pc_hands.write_clipboard", lambda value: order.append("clip") or True), \
             mock.patch.object(whatsapp_ui.time, "sleep", lambda *_: None), \
             mock.patch.object(whatsapp_ui, "_screen_text", return_value="merhaba"):
            whatsapp_ui.send_text("merhaba", confirm=True)
        self.assertEqual("show", order[0])
        self.assertIn(("enter",), pressed)

    def test_the_message_box_is_clicked_before_pasting(self):
        gui, pressed = self._gui()
        clicks = []
        gui.click = lambda x, y: clicks.append((x, y))
        with mock.patch.object(whatsapp_ui, "show", return_value={"status": "done", "text": ""}), \
             mock.patch.object(whatsapp_ui, "_window_rect", return_value=(100, 100, 900, 700)), \
             mock.patch.dict(sys.modules, {"pyautogui": gui}), \
             mock.patch("modules.pc_hands.write_clipboard", lambda value: True), \
             mock.patch.object(whatsapp_ui.time, "sleep", lambda *_: None), \
             mock.patch.object(whatsapp_ui, "_compose_text", return_value="merhaba"):
            whatsapp_ui.send_text("merhaba", confirm=True)
        self.assertEqual(1, len(clicks))
        self.assertEqual(540, clicks[0][0])
        self.assertEqual(665, clicks[0][1])

    def test_a_missing_window_types_nothing(self):
        gui, pressed = self._gui()
        with mock.patch.object(whatsapp_ui, "show", return_value={"status": "no_window", "text": "yok"}), \
             mock.patch.dict(sys.modules, {"pyautogui": gui}), \
             mock.patch("modules.pc_hands.write_clipboard", lambda value: True), \
             mock.patch.object(whatsapp_ui.time, "sleep", lambda *_: None):
            result = whatsapp_ui.send_text("merhaba", confirm=True)
        self.assertEqual("no_window", result["status"])
        self.assertEqual([], pressed)

    def test_screen_reading_is_scoped_to_the_whatsapp_window(self):
        seen = {}

        def fake_read(bbox=None):
            seen["bbox"] = bbox
            return [{"text": "merhaba"}]

        with mock.patch.object(whatsapp_ui, "_window_rect", return_value=(10, 20, 800, 600)), \
             mock.patch("modules.pc_vision.read_screen", fake_read):
            self.assertEqual("merhaba", whatsapp_ui._screen_text())
        self.assertEqual((10, 20, 800, 600), seen["bbox"])

    def test_visibility_folds_case_and_turkish_letters(self):
        with mock.patch.object(whatsapp_ui, "_screen_text", return_value="MERHABA dünya"):
            self.assertTrue(whatsapp_ui._screen_visible("Merhaba Dünya"))

    def test_visibility_tolerates_ocr_dropping_one_word(self):
        screen = "toplantı beş dakika erteleniyc"
        with mock.patch.object(whatsapp_ui, "_screen_text", return_value=screen):
            self.assertTrue(whatsapp_ui._screen_visible("toplantı beş dakika erteleniyor"))

    def test_a_single_stray_word_is_not_the_message(self):
        with mock.patch.object(whatsapp_ui, "_screen_text", return_value="arama merhaba"):
            self.assertFalse(whatsapp_ui._screen_visible("merhaba toplantı yarın sabah"))

if __name__ == "__main__":
    unittest.main()
