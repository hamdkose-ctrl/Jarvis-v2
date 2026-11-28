"""Compact desktop access to the existing Jarvis bridge; Tk stays on its owning thread."""
from __future__ import annotations

import queue
import re
import sys
import threading
import textwrap
import time
import uuid
from pathlib import Path
from urllib.parse import urlsplit

from modules.diagnostics import record_failure as _record_failure

STATUS = {
    "idle": "Hazır", "greeting": "Hazır", "listening": "Dinliyorum",
    "thinking": "Düşünüyorum", "working": "İşlem sürüyor", "speaking": "Konuşuyorum",
}
JOB_STATUS = {
    "running": "Sürüyor", "queued": "Sırada", "approval": "Onay bekliyor",
    "question": "Yanıt bekliyor", "paused": "Duraklatıldı", "done": "Tamamlandı",
    "partial": "Kısmi", "failed": "Başarısız", "cancelled": "İptal edildi",
    "blocked": "Engellendi", "interrupted": "Kesintiye uğradı",
}
TERMINAL = {"done", "partial", "failed", "blocked", "cancelled"}
LINK = re.compile(r"https?://[^\s<>\])]+")
MAX_FILE_BYTES = 200_000_000
BG, CARD, BORDER = "#0b1420", "#162638", "#30475c"
TEXT, MUTED, ACCENT = "#eef6ff", "#9db4c8", "#70d9ed"
HOVER, DANGER, EDITOR = "#253e52", "#f0a4a9", "#111e2c"


def rounded_panel(canvas, width, height, radius=16):
    """Draw the native glass-panel silhouette with a single rounded outline."""
    canvas.delete("panel")
    x, y, right, bottom = 1, 1, width - 2, height - 2
    r = max(2, min(radius, (right - x) // 2, (bottom - y) // 2))
    canvas.create_polygon(x+r, y, right-r, y, right, y, right, y+r,
                          right, bottom-r, right, bottom, right-r, bottom,
                          x+r, bottom, x, bottom, x, bottom-r, x, y+r, x, y,
                          smooth=True, splinesteps=24, fill=BG, outline=BORDER,
                          width=1, tags="panel")
    canvas.tag_lower("panel")


def parse_hotkey(value: str) -> tuple[int, int] | None:
    parts = str(value).upper().replace(" ", "").split("+")
    modifiers = {"ALT": 1, "CTRL": 2, "SHIFT": 4}
    keys = parts[:-1]
    if (not 1 <= len(keys) <= 3 or len(set(keys)) != len(keys)
            or any(k not in modifiers for k in keys)
            or not re.fullmatch("[A-Z0-9]", parts[-1])):
        return None
    return 0x4000 | sum(modifiers[k] for k in keys), ord(parts[-1])


def hotkey_loop(shortcut, stop, events):
    """Own the WM_HOTKEY queue on a dedicated thread, never on Tk's message pump."""
    import ctypes
    from ctypes import wintypes

    user32 = ctypes.windll.user32
    msg = wintypes.MSG()
    if not user32.RegisterHotKey(None, 1, *shortcut):
        events.put("hotkey_unavailable")
        return
    events.put("hotkey_registered")
    try:
        while not stop.wait(.05):
            if user32.PeekMessageW(ctypes.byref(msg), None, 0x0312, 0x0312, 1):
                events.put("compose")
    finally:
        user32.UnregisterHotKey(None, 1)


def file_command(text, paths):
    """Use the same quoted-path command syntax as the web composer."""
    if not paths:
        return text
    if any('"' in str(path) or "\r" in str(path) or "\n" in str(path) for path in paths):
        raise ValueError("Dosya adı bu komutta kullanılamıyor.")
    names = " ".join(f'"{path}"' for path in paths)
    return names + " " + (text or "dosyasını özetle")


def reply_links(text):
    links = []
    for match in LINK.findall(text):
        link = match.rstrip(".,;:!?\"'")
        try:
            parts = urlsplit(link)
            if parts.scheme == "https" and parts.hostname and not parts.username and not parts.password:
                links.append(link)
        except ValueError:
            continue
    return list(dict.fromkeys(links))[:8]


def eligible_job_actions(job):
    state = job.get("record_state", job.get("state"))
    if state == "approval" and job.get("approval"):
        return ("approve", "cancel")
    if state == "question":
        return ("answer", "cancel") if job.get("kind") == "goal" else ("cancel",)
    if state in {"running", "queued", "paused"}:
        return ("cancel",)
    return ()


class MascotDock:
    """Native composer and result card attached to the mascot, with a bounded UI event pump."""

    def __init__(self, mascot):
        self.mascot = mascot
        self.runtime = mascot.runtime
        self.messages = self.runtime.hub.subscribe(desktop=True)
        self.local = queue.Queue()
        self.owner = self.runtime._p().slug
        self.last_reply = ""
        self.notice = ""
        self._talk = None
        self.active_rid = ""
        self.pending = False
        self.attachment = None
        self.selected_job = None
        self.jobs = []
        self.files = []
        self.file_inflight = False
        self.job_fingerprints = None
        self.next_jobs = time.monotonic() + 2
        self.opened_at = time.time()
        self.jobs_inflight = False
        self.generation = 0
        self.view = "reply"
        self.hotkey_registered = False
        self.stop_key = None
        self.key_thread = None
        self.panel = None
        self.control_menu = None
        self.bubble = None
        self.bubble_close = None
        self.bubble_view = "reply"
        self.bubble_photo = None
        self._bubble_layout = None
        self._bubble_bounds = None
        self.shown_state = ""
        self.hotkey = str(mascot._settings().get("mascot_hotkey") or "Ctrl+Alt+J")
        self._register_hotkey()

    def _register_hotkey(self):
        if self.stop_key:
            self.stop_key.set()
        if self.key_thread:
            self.key_thread.join(timeout=.15)
        self.hotkey_registered = False
        self.stop_key = threading.Event()
        shortcut = parse_hotkey(self.hotkey)
        if shortcut and sys.platform.startswith("win"):
            self.key_thread = threading.Thread(target=hotkey_loop, args=(shortcut, self.stop_key, self.local),
                                               name="jarvis-mascot-hotkey", daemon=True)
            self.key_thread.start()

    def close(self):
        self.dismiss_menu()
        if self.stop_key:
            self.stop_key.set()
        self.runtime.hub.unsubscribe(self.messages, desktop=True)

    def _surface(self):
        import tkinter as tk
        from modules.mascot_window import KEY_HEX

        window = tk.Toplevel(self.mascot.root)
        window.withdraw()
        window.overrideredirect(True)
        window.attributes("-topmost", True)
        if sys.platform.startswith("win"):
            window.attributes("-transparentcolor", KEY_HEX)
        canvas = tk.Canvas(window, bg=KEY_HEX, bd=0, highlightthickness=0)
        canvas.pack(fill="both", expand=True)
        return window, canvas

    def _create(self):
        import tkinter as tk

        self.panel, canvas = self._surface()
        self.panel.bind("<Escape>", lambda _e: self.panel.withdraw())
        body = tk.Frame(canvas, bg=BG)
        content = canvas.create_window(17, 12, window=body, anchor="nw")

        def resize(event):
            rounded_panel(canvas, event.width, event.height)
            canvas.itemconfigure(content, width=event.width - 34, height=event.height - 24)

        canvas.bind("<Configure>", resize)
        head = tk.Frame(body, bg=BG)
        head.pack(fill="x", pady=(0, 12))
        self._button(head, "×", self.panel.withdraw).pack(side="right")
        identity = tk.Frame(head, bg=BG)
        identity.pack(side="left", fill="x", expand=True)
        tk.Label(identity, text="◈  JARVIS", bg=BG, fg=ACCENT,
                 font=("Segoe UI Semibold", 16)).pack(anchor="w")
        self.status = tk.Label(identity, bg=BG, fg=MUTED, anchor="w", font=("Segoe UI", 9),
                               wraplength=250, justify="left")
        self.status.pack(anchor="w", pady=(2, 0))
        self.speech_button = self._button(head, "Sesi kes", self.stop_speech)
        self.cancel_button = self._button(head, "Durdur", self.stop_turn)

        self.results = tk.Frame(body, bg=CARD, padx=9, pady=8)
        self.attachment_label = tk.Label(body, bg=BG, fg=ACCENT, anchor="w", font=("Segoe UI", 9))
        self.composer = tk.Frame(body, bg=EDITOR, highlightbackground=BORDER,
                                 highlightcolor=ACCENT, highlightthickness=1, padx=10, pady=8)
        self.composer.pack(side="bottom", fill="x")
        editor = tk.Frame(self.composer, bg=EDITOR)
        editor.pack(fill="x")
        self.entry = tk.Text(editor, bg=EDITOR, fg=TEXT, insertbackground=ACCENT,
                             selectbackground=HOVER, relief="flat", bd=0, height=3,
                             wrap="word", font=("Segoe UI", 12), highlightthickness=0,
                             padx=2, pady=3, undo=True)
        self.entry.pack(fill="x")
        placeholder = tk.Label(editor, text="Jarvis’e ne yapmak istediğini yaz…", bg=EDITOR,
                               fg=MUTED, font=("Segoe UI", 11))

        def update_placeholder(*_):
            if self.entry.get("1.0", "end-1c") or self.entry.focus_get() == self.entry:
                placeholder.place_forget()
            else:
                placeholder.place(x=2, y=5, anchor="nw")
            if self.entry.edit_modified():
                self.entry.edit_modified(False)

        def submit(_event):
            self.send()
            return "break"

        def newline(_event):
            self.entry.insert("insert", "\n")
            return "break"

        self.entry.bind("<<Modified>>", update_placeholder)
        self.entry.bind("<FocusIn>", update_placeholder)
        self.entry.bind("<FocusOut>", update_placeholder)
        self.entry.bind("<Return>", submit)
        self.entry.bind("<Shift-Return>", newline)
        self.entry.bind("<Button-1>", lambda _e: self._focus_entry())
        placeholder.bind("<Button-1>", lambda _e: self._focus_entry())
        self.entry.edit_modified(False)
        update_placeholder()

        tools = tk.Frame(self.composer, bg=EDITOR)
        tools.pack(fill="x", pady=(6, 0))
        self._button(tools, "＋  Dosya", self.pick_file).pack(side="left")
        self._button(tools, "◉  Konuş", self.toggle_talk).pack(side="left", padx=4)
        self._button(tools, "Gönder  ↑", self.send, accent=True).pack(side="right")
        footer = self.footer = tk.Frame(body, bg=BG)
        footer.pack(side="bottom", fill="x", pady=(0, 8))
        self._button(footer, "▤  İşler", self.show_jobs).pack(side="left")
        self._button(footer, "⌕  Dosya bul", self.find_files).pack(side="left", padx=4)
        self._button(footer, "⋯", self._menu).pack(side="right")
        self.back = self._button(footer, "Yanıt", lambda: self.switch("reply"))
        self._render()
        self._update_actions()

    @staticmethod
    def _button(parent, label, command, accent=False):
        import tkinter as tk

        return tk.Button(parent, text=label, command=command,
                         bg=ACCENT if accent else parent.cget("bg"),
                         fg=BG if accent else TEXT,
                         activebackground=HOVER, activeforeground=TEXT, cursor="hand2",
                         font=("Segoe UI Semibold", 10), relief="flat", bd=0, padx=11, pady=7,
                         highlightthickness=0, takefocus=True)

    def _menu(self):
        self.show_menu(self.panel.winfo_pointerx(), self.panel.winfo_pointery())

    def _menu_items(self):
        flags = self.runtime.engine.flags
        items = [
            ("✎", "Yaz", "Yeni mesaj", lambda: self.open(focus=True)),
            ("◉", "Konuş", "Başlat / bitir", self.toggle_talk),
            ("▤", "İşler", "Görevler ve sonuçlar", self._open_jobs),
            ("⌕", "Dosya bul", "Belgelerde ara", self._open_files),
        ]
        if self.last_reply:
            items.append(("↶", "Son yanıt", "Cevabı yeniden aç", self.open_reply))
        items.extend([
            ("◉", "Mikrofon", "Açık" if flags.get("mic", True) else "Kapalı", self.toggle_mic),
            ("■", "Sesi kes", "Konuşmayı durdur", self.stop_speech),
            ("⌘", "Kısayol", "Tuşları değiştir", self.change_shortcut),
            ("▣", "Komut Merkezi", "Ana arayüz", self.open_console),
            ("−", "Gizle", "Maskotu gizle", self.mascot.hide),
            ("⌖", "Konum", "Konumu sıfırla", self.mascot.reset_position),
        ])
        return items

    def _open_jobs(self):
        self.show_jobs()
        self.open(focus=True)

    def _open_files(self):
        self.open(focus=True)
        self.find_files()

    def dismiss_menu(self):
        menu, self.control_menu = self.control_menu, None
        if menu is not None:
            menu.destroy()

    def _menu_focus_out(self, menu):
        if self.control_menu is not menu:
            return
        focused = menu.focus_get()
        if focused is None or focused.winfo_toplevel() is not menu:
            self.dismiss_menu()

    def show_menu(self, x, y):
        """Native rounded control palette on the mascot's Tk thread."""
        import tkinter as tk
        from modules.mascot_window import clamp_position, windows_monitors, set_no_activate

        self.dismiss_menu()
        menu, canvas = self._surface()
        self.control_menu = menu
        items = self._menu_items()
        width, height = 352, 116 + ((len(items) + 1) // 2) * 60
        body = tk.Frame(canvas, bg=BG)
        content = canvas.create_window(12, 10, window=body, anchor="nw")

        def resize(event):
            rounded_panel(canvas, event.width, event.height)
            canvas.itemconfigure(content, width=event.width - 24, height=event.height - 20)

        canvas.bind("<Configure>", resize)
        header = tk.Frame(body, bg=BG)
        header.pack(fill="x", pady=(0, 8))
        tk.Label(header, text="◈  JARVIS", bg=BG, fg=ACCENT,
                 font=("Segoe UI Semibold", 14)).pack(side="left")
        self._button(header, "×", self.dismiss_menu).pack(side="right")
        grid = tk.Frame(body, bg=BG)
        grid.pack(fill="x")
        grid.grid_columnconfigure(0, weight=1, uniform="control")
        grid.grid_columnconfigure(1, weight=1, uniform="control")

        def invoke(action):
            self.dismiss_menu()
            action()

        first = None
        for i, (symbol, label, hint, action) in enumerate(items):
            button = tk.Button(grid, text=f"{symbol}  {label}\n{hint}", command=lambda a=action: invoke(a),
                               bg=CARD, fg=TEXT, activebackground=HOVER, activeforeground=TEXT,
                               anchor="w", justify="left", relief="flat", bd=0, padx=10, pady=5,
                               font=("Segoe UI", 9), cursor="hand2", takefocus=True,
                               highlightthickness=1, highlightbackground=CARD, highlightcolor=ACCENT)
            button.grid(row=i // 2, column=i % 2, padx=3, pady=3, sticky="nsew")
            button.bind("<Enter>", lambda _e, w=button: w.configure(bg=HOVER))
            button.bind("<Leave>", lambda _e, w=button: w.configure(bg=CARD))
            button.bind("<Return>", lambda _e, w=button: (w.invoke(), "break")[1])
            if first is None:
                first = button

        footer = tk.Frame(body, bg=BG)
        footer.pack(fill="x", pady=(8, 0))
        tk.Label(footer, text=self.hotkey, bg=BG, fg=MUTED, font=("Segoe UI", 9)).pack(side="left")
        quit_button = self._button(footer, "⏻  Kapat", lambda: invoke(self._quit))
        quit_button.configure(fg=DANGER)
        quit_button.pack(side="right")
        left, top = clamp_position(x - width // 2, y - height // 2, width, height,
                                   windows_monitors(self.mascot.root))
        menu.geometry(f"{width}x{height}+{left}+{top}")
        menu.bind("<Escape>", lambda _e: self.dismiss_menu())
        menu.bind("<FocusOut>", lambda _e: menu.after_idle(lambda: self._menu_focus_out(menu)))
        menu.update_idletasks()
        set_no_activate(menu, False)
        menu.deiconify()
        if first is not None:
            first.focus_force()

    def _quit(self):
        threading.Thread(target=self.runtime._shutdown, kwargs={"reason": "maskot menüsü"},
                         daemon=True).start()

    def _position(self, window, w, h):
        from modules.mascot_window import clamp_position, windows_monitors

        x = self.mascot.window.winfo_x()
        width, height = self.mascot.size
        y = self.mascot.window.winfo_y() + height - h
        screens = windows_monitors(self.mascot.root)
        left, y = clamp_position(x - w - 12, y, w, h, screens)
        if left + w > x:
            left, y = clamp_position(x + width + 12, y, w, h, screens)
        window.geometry(f"{w}x{h}+{left}+{y}")

    def _place_card(self):
        if self.view != "reply":
            height = 466
        elif self.last_reply:
            lines = sum(max(1, len(textwrap.wrap(row, width=47))) for row in self.last_reply.splitlines()[:14])
            height = min(500, 340 + lines * 18)
        else:
            height = 260
        self._position(self.panel, 464, height + (24 if self.attachment is not None else 0))

    def panel_visible(self):
        return self.panel is not None and bool(self.panel.winfo_viewable())

    def bubble_visible(self):
        return self.bubble is not None and bool(self.bubble.winfo_viewable())

    def open(self, *, focus=False):
        from modules.mascot_window import set_no_activate

        self.dismiss_menu()
        if self.panel is None:
            self._create()
        self.dismiss_bubble()
        self._place_card()
        if self.panel_visible() and not focus:
            return
        self.panel.update_idletasks()
        set_no_activate(self.panel, not focus)
        self.panel.deiconify()
        if focus:
            self.entry.focus_force()

    def show_bubble(self, text, *, seconds=None, view="reply"):
        """Show a short, non-activating caption over the hood."""
        if self.mascot._hidden or self.panel_visible() or self.runtime._main_window_open():
            return
        excerpt = textwrap.shorten(" ".join(str(text).split()), width=160, placeholder="…")
        if not excerpt:
            return
        self.bubble_view = view
        if self.bubble is None:
            self.bubble, self.bubble_canvas = self._surface()
            self.bubble_canvas.bind("<Button-1>", lambda _e: self.open_bubble())
        if self.bubble_close is not None:
            self.bubble.after_cancel(self.bubble_close)
        canvas = self.bubble_canvas
        canvas.delete("all")
        font = ("Segoe UI", 11, "bold" if view is None else "normal")
        item = canvas.create_text(0, 0, text=excerpt, width=280, anchor="nw", fill=TEXT,
                                  justify="center", font=font, tags="message")
        # Limit the desktop preview by measured height, not just character count.
        # The complete reply remains in last_reply and the reply card.
        left, top, right, bottom = canvas.bbox(item)
        while bottom - top > 100 and len(excerpt) > 20:
            excerpt = textwrap.shorten(excerpt.rstrip("…"), width=max(12, len(excerpt) - 12),
                                       placeholder="…")
            canvas.itemconfigure(item, text=excerpt)
            left, top, right, bottom = canvas.bbox(item)
        text_width, text_height = right - left, bottom - top
        body_width = max(122, text_width + 24)
        body_height = max(30, text_height + 14)
        self._bubble_layout = (item, body_width, body_height, text_width, text_height)
        self._bubble_bounds = None
        self._follow_bubble()
        timeout = seconds if seconds is not None else min(12, max(5, len(excerpt) / 24))
        self.bubble_close = self.bubble.after(round(timeout * 1000), self._expire_bubble)

    def _follow_bubble(self):
        """Anchor to the mapped image, not the hidden root or stale requested geometry."""
        if self._bubble_layout is None or self.mascot._hidden:
            return
        from PIL import ImageTk
        from modules import mascot_bubble
        from modules.mascot_window import set_no_activate, windows_monitors

        window, label = self.mascot.window, self.mascot.label
        if not window.winfo_viewable() or not label.winfo_viewable():
            # The next normal UI tick will position a pending startup caption.
            return
        bounds = (label.winfo_rootx(), label.winfo_rooty(),
                  label.winfo_width(), label.winfo_height())
        if bounds[2] <= 1 or bounds[3] <= 1:
            return
        if bounds != self._bubble_bounds:
            item, body_width, body_height, text_width, text_height = self._bubble_layout
            x, y, trail, anchor = mascot_bubble.place(
                bounds, body_width, body_height, windows_monitors(self.mascot.root))
            art, inset = mascot_bubble.artwork(body_width, body_height, trail, anchor)
            self.bubble_photo = ImageTk.PhotoImage(art, master=self.bubble)
            canvas = self.bubble_canvas
            canvas.delete("bubble_background")
            bg = canvas.create_image(0, 0, image=self.bubble_photo, anchor="nw",
                                     tags="bubble_background")
            canvas.tag_lower(bg)
            canvas.coords(item, inset + (body_width - text_width) // 2,
                          (body_height - text_height) // 2)
            canvas.tag_raise(item)
            w, h = art.size
            self.bubble.geometry(f"{w}x{h}+{x}+{y}")
            self._bubble_bounds = bounds
        if not self.bubble_visible():
            self.bubble.update_idletasks()
            set_no_activate(self.bubble, True)
            self.bubble.deiconify()

    def open_reply(self):
        self.switch("reply")
        self.open(focus=True)

    def open_bubble(self):
        if self.bubble_view is None:
            self.dismiss_bubble()
        elif self.bubble_view == "jobs":
            self.show_jobs()
            self.open(focus=True)
        else:
            self.open_reply()

    def _expire_bubble(self):
        self.bubble_close = None
        self._bubble_layout = self._bubble_bounds = None
        self.bubble.withdraw()

    def dismiss_bubble(self):
        self._bubble_layout = self._bubble_bounds = None
        if self.bubble is not None:
            if self.bubble_close is not None:
                self.bubble.after_cancel(self.bubble_close)
                self.bubble_close = None
            self.bubble.withdraw()

    def _update_actions(self):
        for widget, shown in ((self.speech_button, self.mascot._state == "speaking"),
                              (self.cancel_button, bool(self.active_rid)
                               and self.mascot._state in {"thinking", "working"})):
            if shown and not widget.winfo_manager():
                widget.pack(side="right", padx=(3, 0))
            elif not shown and widget.winfo_manager():
                widget.pack_forget()

    def open_console(self):
        if self.panel is not None:
            self.panel.withdraw()
        self.runtime._show_main()

    def _focus_entry(self):
        from modules.mascot_window import set_no_activate

        set_no_activate(self.panel, False)
        self.entry.focus_force()

    def change_shortcut(self):
        from tkinter import simpledialog

        if self.panel is None:
            self._create()
        value = simpledialog.askstring("Klavye kısayolu", "Bir tuş birleşimi gir (Ctrl+Alt+J).",
                                       initialvalue=self.hotkey, parent=self.mascot.window)
        if value is None:
            return
        if parse_hotkey(value) is None:
            self._set_notice("Kısayol için Ctrl, Alt veya Shift ile bir harf ya da rakam seç.")
            self.open(focus=True)
            return
        if value != self.hotkey:
            self.hotkey = value
            self.mascot._save(mascot_hotkey=value)
            self._register_hotkey()

    def _set_notice(self, text):
        self.notice = str(text)
        if self.panel is not None:
            self.status.configure(text=(self.notice or self._status_text())[:120])

    def _status_text(self):
        flags = self.runtime.engine.flags
        if flags.get("sleep"):
            return "Uykuda"
        if self.mascot._state == "idle" and not flags.get("mic", True):
            return "Mikrofon kapalı"
        return STATUS.get(self.mascot._state, "Hazır")

    def stop_speech(self):
        self.runtime.bridge.stop_speaking()
        self._set_notice("Ses durduruldu.")

    def stop_turn(self):
        self._set_notice(self.runtime.bridge.stop_task()["msg"])

    def toggle_talk(self):
        """One click starts one utterance; the next finishes it without muting."""
        if self._talk is not None and not self._talk[1].is_set():
            self._talk[0].set()
            return
        self._talk = None
        finish, done = threading.Event(), threading.Event()
        try:
            if self.runtime.bridge.listen_once(finish=finish, done=done):
                self._talk = (finish, done)
            else:
                self.show_bubble("Mikrofon kapalı.", seconds=3, view=None)
        except (ValueError, RuntimeError) as exc:
            self.show_bubble(str(exc), seconds=5, view=None)

    def toggle_mic(self):
        state = self.runtime.bridge.set_flag("mic", not self.runtime.engine.flags.get("mic", True))
        self._set_notice("Mikrofon açık." if state.get("mic") else "Mikrofon kapalı.")

    def pick_file(self):
        from tkinter import filedialog

        path = filedialog.askopenfilename(parent=self.panel, title="Jarvis için dosya seç")
        if path:
            self.attachment = Path(path)
            self.attachment_label.configure(text=f"{self.attachment.name}  ×")
            self.attachment_label.pack(fill="x", before=self.composer, pady=(0, 4))
            self.attachment_label.bind("<Button-1>", lambda _e: self.clear_file())
            self._place_card()

    def clear_file(self):
        self.attachment = None
        if self.panel is not None:
            self.attachment_label.pack_forget()
            self._place_card()

    def _run(self, tag, function, callback=None):
        profile = self.runtime._p()
        if profile.slug != self.owner:
            return
        generation = self.generation

        def work():
            from modules import llm
            token = self.runtime._bridge_profile.set(profile)
            # İşler paneli `team_center.jobs_snapshot` çağırıyor; o yol `_key_context`
            # ister (service_store.identity). Dock bunu kurmadığı için her yenilemede
            # PermissionError yazıyordu (canlı: mascot_dock.py:jobs, 29 Kasım 00:41).
            key_token = llm._key_context.set(profile.slug)
            try:
                if self.runtime.engine.pc_profile().slug != profile.slug:
                    raise ValueError("Etkin kullanıcı değişti.")
                result = function()
                self.local.put((tag, profile.slug, generation, callback, result, None))
            except Exception as exc:  # noqa: BLE001 - background UI action stays recoverable
                _record_failure("modules/mascot_dock.py:" + tag)
                error = str(exc) if isinstance(exc, ValueError) else "İşlem tamamlanamadı."
                self.local.put((tag, profile.slug, generation, callback, None, error))
            finally:
                llm._key_context.reset(key_token)
                self.runtime._bridge_profile.reset(token)

        threading.Thread(target=work, name="jarvis-mascot-" + tag, daemon=True).start()

    def send(self):
        text, attachment = self.entry.get("1.0", "end-1c").strip(), self.attachment
        if self.pending or (not text and attachment is None):
            return
        if self.view == "job" and self.selected_job and self.selected_job.get("state") == "question" and not attachment:
            self.control_job("answer", text)
            return
        rid = uuid.uuid4().hex
        self.active_rid, self.pending = rid, True

        def submit():
            from modules import nxapi

            path = None
            if attachment is not None:
                path = nxapi.allowed(attachment)
                if path is None or not path.is_file():
                    raise ValueError("Belgeler, Masaüstü veya Jarvis dosyalarından bir dosya seç.")
                if not 0 < path.stat().st_size <= MAX_FILE_BYTES:
                    raise ValueError("Dosya boş veya 200 MB’tan büyük.")
            return self.runtime.bridge.send(file_command(text, [path] if path else []), rid)

        def sent(accepted):
            if self.entry.get("1.0", "end-1c").strip() == text:
                self.entry.delete("1.0", "end")
            if self.attachment == attachment:
                self.clear_file()
            self.switch("reply")
            if self.active_rid == rid:
                if not accepted:
                    self.active_rid = ""
                self._set_notice("İstek alındı…" if accepted else "Kontrol isteği iletildi.")

        self._run("send", submit, sent)

    def find_files(self):
        from tkinter import simpledialog

        if self.file_inflight:
            return
        query = simpledialog.askstring("Dosya bul", "Dosya adı veya içerikten bir kelime yaz.", parent=self.panel)
        if not query or not query.strip():
            return
        self.file_inflight = True
        term = query.strip().casefold()
        self._set_notice("Dosyalar aranıyor…")

        def lookup():
            rows = self.runtime.bridge.files_list().get("files", [])
            named = [row for row in rows if term in str(row.get("name", "")).casefold()]
            indexed = self.runtime.bridge.files_search(query) if len(named) < 5 else []
            return list({row["path"]: row for row in [*named, *indexed] if row.get("path")}.values())[:5]

        def found(rows):
            self.files = rows
            self.switch("files")
            self._set_notice("Dosyalar" if rows else "Eşleşen dosya bulunamadı.")

        self._run("files", lookup, found)

    def _file_action(self, path, *, reveal=False):
        self._run("file-open", lambda: self.runtime.bridge.file_open(path, reveal))

    def show_jobs(self):
        self.switch("jobs")
        self._refresh_jobs()

    def _refresh_jobs(self):
        if self.jobs_inflight:
            return
        self.jobs_inflight = True
        from modules import team_center

        owner = self.owner
        self._run("jobs", lambda: team_center.jobs_snapshot(owner)[0], self._receive_jobs)

    def _receive_jobs(self, snapshot):
        rows = [job for job in snapshot if job.get("id")]
        seen = {(job["kind"], job["id"]): job.get("state") for job in rows}
        if self.job_fingerprints is not None:
            for job in rows:
                old = self.job_fingerprints.get((job["kind"], job["id"]))
                was_active = old in {"running", "queued", "paused", "approval", "question"}
                new_job = old is None and (job.get("created", 0) or 0) >= self.opened_at
                if (was_active or new_job) and job.get("state") in TERMINAL | {"approval", "question"} and old != job.get("state"):
                    notice = JOB_STATUS.get(job["state"], "Ayrıntı hazır")
                    self._set_notice("İş · " + notice)
                    if self.mascot._state == "idle" and not self.bubble_visible():
                        self.show_bubble("İş · " + notice, seconds=5, view="jobs")
                    if job.get("state") == "done":
                        self.mascot.celebrate()
                    break
        old_rows = self.jobs
        self.job_fingerprints, self.jobs = seen, rows
        if self.panel is not None and self.view == "jobs" and old_rows != rows:
            self._render()
        elif self.view == "job" and self.selected_job:
            selected = self.selected_job
            current = next((j for j in rows if (j["kind"], j["id"]) == (selected["kind"], selected["id"])), None)
            if current != selected:
                self.selected_job = current
                self.switch("job" if current else "jobs")

    def control_job(self, action, answer=""):
        job = self.selected_job
        if not job or action not in eligible_job_actions(job) or self.pending:
            return
        self.pending = True
        if action == "answer" and not answer.strip():
            self.pending = False
            self._set_notice("Önce aşağıya yanıtını yaz.")
            return

        def done(message):
            self._set_notice(message)
            if action == "answer":
                self.entry.delete("1.0", "end")
            self._refresh_jobs()

        self._run("control", lambda: self.runtime.bridge.team_control(
            job["kind"], job["id"], action, job.get("control", ""), answer, job.get("approval_id", "")), done)

    def _download(self, job, step, name):
        from tkinter import filedialog
        import base64

        dest = filedialog.asksaveasfilename(parent=self.panel, initialfile=name)
        if not dest:
            return

        def save():
            payload = self.runtime.bridge.team_artifact(job["kind"], job["id"], step["id"], name)
            if payload.get("owner") != self.runtime.engine.pc_profile().slug:
                raise ValueError("Etkin kullanıcı değişti.")
            data = base64.b64decode(payload["content"], validate=True)
            target = Path(dest)
            created = False
            try:
                # The picker confirms a destination; never replace a concurrent arrival.
                with target.open("xb") as stream:
                    created = True
                    stream.write(data)
            except FileExistsError as exc:
                raise ValueError("Bu adla dosya var. Farklı bir ad seç.") from exc
            except OSError:
                if created:
                    target.unlink(missing_ok=True)
                raise
            return target.name

        self._run("download", save, lambda name: self._set_notice(f"Kaydedildi · {name}"))

    def switch(self, view):
        self.view = view
        if self.panel is not None:
            self._render()

    def _render(self):
        import tkinter as tk

        for widget in self.results.winfo_children():
            widget.destroy()
        self.back.pack_forget()
        self.status.configure(text=(self.notice or self._status_text())[:120])
        if self.view == "reply" and not self.last_reply:
            self.results.pack_forget()
            self._place_card()
            return
        self.results.pack(fill="both", expand=True, pady=(0, 9))
        if self.view != "reply":
            self.back.pack(side="right")
        self._place_card()
        if self.view == "files":
            if not self.files:
                self._result_text("Eşleşen dosya bulunamadı.")
            for file in self.files:
                row = tk.Frame(self.results, bg=CARD)
                row.pack(fill="x", padx=5, pady=1)
                tk.Label(row, text=file["name"][:34], bg=CARD, fg=TEXT).pack(side="left")
                self._button(row, "Klasörde", lambda p=file["path"]: self._file_action(p, reveal=True)).pack(side="right")
                self._button(row, "Aç", lambda p=file["path"]: self._file_action(p)).pack(side="right")
            return
        if self.view == "jobs":
            for job in self.jobs[:6]:
                label = JOB_STATUS.get(job.get("state"), "İş")
                title = " ".join(str(job.get("request", "")).split())[:45]
                self._button(self.results, f"{label}  ·  {title}", lambda j=job: self._select(j)).pack(fill="x", padx=5, pady=2)
            if not self.jobs:
                self._result_text("Yakın zamanda kayıtlı iş yok.")
            return
        if self.view == "job" and self.selected_job:
            job = self.selected_job
            steps = job.get("steps", [])
            status = JOB_STATUS.get(job.get("state"), "İş durumu")
            message = job.get("approval") or job.get("question") or "\n\n".join(
                str(step["text"]) for step in steps if step.get("text")) or job.get("request") or ""
            self._result_text(status + "\n\n" + message)
            commands = tk.Frame(self.results, bg=CARD)
            commands.pack(fill="x", padx=5)
            labels = {"approve": "Onayla", "cancel": "İptal et", "answer": "Yanıtla"}
            self._button(commands, "Ayrıntı", lambda: self._open_job_in_console(job)).pack(side="right")
            for action in eligible_job_actions(job):
                handler = self._focus_entry if action == "answer" else (lambda a=action: self.control_job(a))
                self._button(commands, labels[action], handler).pack(side="left", padx=2)
            downloads = [(step, name) for step in steps for name in step.get("downloads", [])]
            for step, name in downloads[:3]:
                self._button(self.results, f"Kaydet · {name[:46]}", lambda s=step, n=name: self._download(job, s, n)).pack(fill="x", padx=5)
            return
        self._result_text(self.last_reply)
        if self.last_reply:
            strip = tk.Frame(self.results, bg=CARD)
            strip.pack(fill="x", padx=5)
            self._button(strip, "Kopyala", self.copy_reply).pack(side="right")
            for i, url in enumerate(reply_links(self.last_reply)[:3], 1):
                self._button(strip, f"Kaynak {i}", lambda link=url: self._open_link(link)).pack(side="left", padx=3)

    def _open_job_in_console(self, job):
        ident, kind = job.get("id", ""), job.get("kind", "")
        if (self.runtime.engine.pc_profile().slug == self.owner and kind in {"goal", "task"}
                and re.fullmatch(r"[a-f0-9]{12,32}", ident)):
            self.panel.withdraw()
            self.runtime._self_action("nav", f"team|{kind}-{ident}")

    def _open_link(self, url):
        import webbrowser

        if self.runtime.engine.pc_profile().slug == self.owner and url in reply_links(self.last_reply):
            webbrowser.open(url)

    def _result_text(self, value):
        import tkinter as tk

        body = tk.Frame(self.results, bg=CARD)
        body.pack(fill="both", expand=True)
        box = tk.Text(body, height=7, width=44, wrap="word", bg=CARD, fg=TEXT, relief="flat",
                      padx=12, pady=10, font=("Segoe UI", 11), cursor="arrow", takefocus=True,
                      highlightthickness=0)
        scroll = tk.Scrollbar(body, orient="vertical", command=box.yview)

        def scrolled(first, last):
            scroll.set(first, last)
            needed = float(first) > 0 or float(last) < 1
            if needed and not scroll.winfo_manager():
                scroll.pack(side="right", fill="y", before=box)
            elif not needed and scroll.winfo_manager():
                scroll.pack_forget()

        box.configure(yscrollcommand=scrolled, spacing3=3)
        box.pack(side="left", fill="both", expand=True)
        box.insert("1.0", value)
        box.configure(state="disabled")

    def _select(self, job):
        self.selected_job = job
        self.switch("job")

    def copy_reply(self):
        self.panel.clipboard_clear()
        self.panel.clipboard_append(self.last_reply)
        self._set_notice("Yanıt kopyalandı.")

    def tick(self):
        owner = self.runtime._p().slug
        if owner != self.owner:
            self.owner = owner
            self.generation += 1
            self.last_reply = self.active_rid = self.notice = ""
            if self._talk is not None:
                self._talk[0].set()
                self._talk = None
            self.jobs = []
            self.files = []
            self.file_inflight = False
            self.selected_job = self.job_fingerprints = None
            self.jobs_inflight = self.pending = False
            self.clear_file()
            self.dismiss_menu()
            self.dismiss_bubble()
            if self.panel is not None:
                self.entry.delete("1.0", "end")
                self.switch("reply")
                self.panel.withdraw()
        if time.monotonic() >= self.next_jobs:
            self.next_jobs = time.monotonic() + (3 if self.view in {"job", "jobs"} and self.panel is not None and self.panel.winfo_viewable() else 10)
            self._refresh_jobs()
        for _ in range(40):
            try:
                message = self.messages.get_nowait()
            except queue.Empty:
                break
            self._event(message)
        for _ in range(20):
            try:
                item = self.local.get_nowait()
            except queue.Empty:
                break
            if item == "compose":
                self.mascot.show()
                self.open(focus=True)
                continue
            if item == "hotkey_registered":
                self.hotkey_registered = True
                continue
            if item == "hotkey_unavailable":
                self.hotkey_registered = False
                if not self.runtime._tray:
                    self.mascot.show()
                self._set_notice("Kısayol başka bir uygulamada kullanılıyor.")
                continue
            tag, owner, generation, callback, result, error = item
            if owner != self.owner or generation != self.generation:
                continue
            if tag in {"send", "control"}:
                self.pending = False
            if tag == "jobs":
                self.jobs_inflight = False
            if tag == "files":
                self.file_inflight = False
            if error:
                if tag == "send":
                    self.active_rid = ""
                self._set_notice(error)
            elif callback:
                callback(result)
        if self._bubble_layout is not None:
            self._follow_bubble()
        if self.panel is not None:
            if not self.notice and self.status.cget("text") != self._status_text():
                self.status.configure(text=self._status_text())
            self._update_actions()

    def _event(self, event):
        if event.get("user") != self.owner:
            return
        kind, value, rid = event.get("k"), str(event.get("t") or ""), event.get("rid")
        if kind == "user" and rid and event.get("x") == "ses":
            self.active_rid = rid
        if kind == "assistant" and value:
            self.last_reply = value
            if self.view == "reply" and self.panel is not None:
                self._render()
            if rid and rid == self.active_rid:
                self.active_rid = ""
            self.show_bubble(value)
            self._set_notice("")
        elif kind == "state" and value in STATUS:
            if rid == self.active_rid and value == "idle":
                self.active_rid = ""
            if not self.active_rid or (value != "idle" and (not rid or rid == self.active_rid)):
                self._set_notice("")
            if value != self.shown_state and value in {"listening", "thinking"}:
                self.show_bubble(STATUS[value] + "…", seconds=5, view=None)
            self.shown_state = value
        elif kind == "step" and rid and rid == self.active_rid:
            self._set_notice(value[:100])
        elif kind == "reconcile":
            self._refresh_jobs()
        elif kind == "activity" and "|Hedef|" in str(event.get("x") or ""):
            self.next_jobs = min(self.next_jobs, time.monotonic() + 1)
        elif kind == "system" and value and self.panel is not None:
            self._set_notice(value[:120])
