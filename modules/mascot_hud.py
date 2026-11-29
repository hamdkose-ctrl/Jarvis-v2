"""Native holographic mascot control surface. All effects stay in MascotDock."""
from __future__ import annotations

import math

WIDTH, HEIGHT = 960, 720
CYAN = "#72eaff"
INK = "#061824"
ITEMS = (
    ("sound", "Ses Aç / Kapat", 300, 104),
    ("files", "Dosya", 214, 224),
    ("study", "Çalışma", 214, 365),
    ("chat", "Sohbet", 286, 480),
    ("mic", "Mik Aç / Kapat", 660, 104),
    ("phone", "Telefon", 746, 224),
    ("team", "Ajanlar", 746, 365),
    ("settings", "Ayarlar", 674, 480),
)
PAGES = {"files": "files", "study": "study", "chat": "chat",
         "phone": "phone", "team": "team", "settings": "settings"}


def fit(screens, x, y):
    """Fit the reference proportions to the monitor containing the pointer."""
    from modules.mascot_window import clamp_position
    screen = min(screens, key=lambda r: (
        max(r[0] - x, 0, x - r[2]) ** 2 + max(r[1] - y, 0, y - r[3]) ** 2))
    w = min(WIDTH, max(1, screen[2] - screen[0] - 24))
    h = min(HEIGHT, max(1, screen[3] - screen[1] - 24))
    scale = min(w / WIDTH, h / HEIGHT)
    w, h = max(1, round(WIDTH * scale)), max(1, round(HEIGHT * scale))
    left, top = clamp_position(x - w // 2, y - h // 2, w, h, screens)
    return w, h, left, top


class MascotHUD:
    """One on-demand canvas; the central figure mirrors the existing player."""
    def __init__(self, dock, x, y):
        import tkinter as tk
        from modules.mascot_window import windows_monitors, set_no_activate
        self.dock = dock
        self.window, self.canvas = dock._surface()
        dock.control_menu = self.window
        self.photo = None
        self.frame = None
        self.w, self.h, left, top = fit(windows_monitors(dock.mascot.root), x, y)
        self.scale = self.w / WIDTH
        c = self.canvas
        c.configure(bg=INK, width=self.w, height=self.h)
        self._scene()
        self.figure = c.create_image(*self.xy(480, 320))
        self._logo(480, 28)
        self.text(480, 56, "J A R V I S", size=17)
        self.controls = {}
        for key, label, cx, cy in ITEMS:
            self._orb(key, label, cx, cy)
        self._composer(tk)
        self._small_action("close", "×", 927, 26, dock.dismiss_menu)
        self._small_action("hide", "−", 886, 26, dock.mascot.hide)
        self._small_action("quit", "⏻", 845, 26, dock._quit)
        self.window.geometry(f"{self.w}x{self.h}+{left}+{top}")
        self.window.bind("<Escape>", lambda _e: dock.dismiss_menu())
        self.window.bind("<FocusOut>", lambda _e: self.window.after_idle(
            lambda: dock._menu_focus_out(self.window)))
        self.window.update_idletasks()
        set_no_activate(self.window, False)
        self.window.deiconify()
        self.entry.focus_force()
        self.refresh_flags()
        self.update_frame(getattr(dock.mascot, "_current_frame", None))

    def xy(self, *points):
        return tuple(round(p * self.scale) for p in points)

    def line(self, *points, color=CYAN, width=2, **kw):
        return self.canvas.create_line(*self.xy(*points), fill=color,
                                      width=max(1, width * self.scale),
                                      capstyle="round", joinstyle="round", **kw)

    def oval(self, x, y, r, **kw):
        return self.canvas.create_oval(*self.xy(x-r, y-r, x+r, y+r), **kw)

    def text(self, x, y, text, size=14, color="#e7f9ff", **kw):
        return self.canvas.create_text(*self.xy(x, y), text=text, fill=color,
                                       font=("Segoe UI Semibold", max(1, round(size*self.scale))), **kw)

    def _scene(self):
        """Draw the dark office-inspired backdrop and concentric HUD rings."""
        c = self.canvas
        def rect(x1, y1, x2, y2, color):
            c.create_rectangle(*self.xy(x1, y1, x2, y2), fill=color, outline="")
        rect(0, 0, WIDTH, HEIGHT, "#081621")
        # Ambient central light, dark window mullions, desk and reflective floor.
        for i in range(22):
            t = i/21
            r = 460 - i*14
            color = "#%02x%02x%02x" % (int(8+5*t), int(22+27*t), int(33+32*t))
            self.oval(480, 310, r, fill=color, outline="")
        rect(0, 0, 164, 505, "#0b202c")
        rect(788, 0, 960, 505, "#102b3e")
        for x in (806, 873, 944):
            self.line(x, 0, x, 505, color="#071621", width=7)
        for y in (110, 230, 348):
            self.line(788, y, 960, y, color="#081b28", width=5)
        for x, y, h in ((823, 370, 86), (846, 400, 76), (900, 325, 110), (925, 390, 67)):
            rect(x, y, x+14, y+h, "#18445b")
            self.line(x+5, y+12, x+5, y+h-10, color="#4282a1", width=2)
        for y in (104, 225, 346):
            self.line(0, y, 164, y, color="#36505b", width=6)
            self.line(12, y+5, 148, y+5, color="#ad8054", width=2)
        rect(0, 470, 174, 505, "#0b202c")
        rect(0, 505, WIDTH, HEIGHT, "#0a202d")
        for i in range(12):
            y = 512+i*19
            self.line(0, y, WIDTH, y, color="#132e3b", width=1)
        for x in range(-400, 1400, 150):
            self.line(480, 505, x, HEIGHT, color="#142e3b", width=1)
        for r, color, width in ((282,"#164757",1),(266,"#257589",2),
                                (249,"#3bcde3",3),(222,"#1c6578",1),(201,"#164557",1)):
            self.oval(480, 294, r, outline=color, width=max(1, round(width*self.scale)))
        for start in (15, 95, 185, 265):
            c.create_arc(*self.xy(480-260,294-260,480+260,294+260), start=start,
                         extent=35, style="arc", outline=CYAN, width=max(1,round(4*self.scale)))
        points=[]
        for i in range(100):
            x=272+i*4.2
            points.extend((x, 298+18*math.sin(i/8)*math.sin(i/21)))
        self.line(*points,color="#258ea1",width=1)
        for rx, ry, color, width in ((152,24,"#16556a",1),(132,19,"#2a9eae",2),
                                     (112,14,"#75efff",3),(86,10,"#257a8b",1)):
            c.create_oval(*self.xy(480-rx,520-ry,480+rx,520+ry),outline=color,
                          width=max(1,round(width*self.scale)))

    def _logo(self, x, y):
        self.line(x-15,y-10,x+15,y-10,x,y+15,x-15,y-10,width=2)
        self.line(x-9,y-6,x+9,y-6,x,y+8,x-9,y-6,width=1)

    def _icon(self, key, x, y, tag):
        c=self.canvas
        def l(*p): return self.line(*(v+(x if i%2==0 else y) for i,v in enumerate(p)),width=2.8,tags=tag)
        def o(a,b,r): return self.oval(x+a,y+b,r,outline=CYAN,width=max(1,round(2.5*self.scale)),tags=tag)
        def box(a,b,d,e):
            return c.create_rectangle(*self.xy(x+a,y+b,x+d,y+e),outline=CYAN,
                                      width=max(1,round(2.5*self.scale)),tags=tag)
        if key=="sound":
            l(-20,-7,-10,-7,3,-19,3,19,-10,7,-20,7,-20,-7)
            l(11,-10,16,-5,16,5,11,10);l(17,-19,24,-10,24,10,17,19)
        elif key=="mic":
            c.create_oval(*self.xy(x-8,y-21,x+8,y+7),outline=CYAN,width=max(1,round(3*self.scale)),tags=tag)
            l(-15,-3,-15,5,-10,13,0,16,10,13,15,5,15,-3);l(0,16,0,22,-9,22,9,22)
        elif key=="files":
            l(-23,-13,-7,-13,-2,-7,23,-7,20,18,-23,18,-23,-13)
        elif key=="study":
            for z in (-11,0,11):
                l(-22,z,0,z-11,22,z,0,z+11,-22,z)
        elif key=="chat":
            l(-22,-17,22,-17,22,10,-5,10,-15,20,-15,10,-22,10,-22,-17)
            for a in (-10,0,10): o(a,-3,1.8)
        elif key=="phone":
            l(-17,-21,-7,-19,-3,-10,-10,-4,-4,7,6,13,12,6,22,12,20,21,10,24,-2,19,-15,7,-22,-7,-17,-21)
            l(5,-19,15,-14,20,-4);l(9,-9,13,-5)
        elif key=="team":
            for a,b,r in ((0,-12,8),(-18,-7,5),(18,-7,5)): o(a,b,r)
            l(-14,21,-14,9,-8,3,8,3,14,9,14,21,-14,21)
            l(-24,16,-24,6,-19,2,-14,4);l(14,4,19,2,24,6,24,16)
        elif key=="settings":
            points=[]
            for i in range(32):
                a=math.pi*2*i/32
                r=22 if i%4 in (1,2) else 17
                points.extend((r*math.cos(a),r*math.sin(a)))
            l(*points,*points[:2]);o(0,0,8)

    def _orb(self,key,label,x,y):
        tag="orb_"+key
        self.oval(x,y,58,outline="#155168",width=max(1,round(5*self.scale)),tags=tag)
        rim=self.oval(x,y,54,fill="#0a2635",outline=CYAN,width=max(1,round(2*self.scale)),tags=tag)
        self.oval(x,y,49,outline="#266679",width=1,tags=tag)
        self._icon(key,x,y-11,tag)
        self.text(x,y+30,label,size=11 if key in {"sound","mic"} else 14,tags=tag)
        self.controls[key]=rim
        c=self.canvas
        c.tag_bind(tag,"<Enter>",lambda _e,r=rim:c.itemconfigure(r,fill="#18495a"))
        c.tag_bind(tag,"<Leave>",lambda _e,r=rim:c.itemconfigure(r,fill="#0a2635"))
        c.tag_bind(tag,"<Button-1>",lambda _e,k=key:self.activate(k))

    def _small_action(self, key, symbol, x, y, action):
        tag="small_"+key
        self.oval(x,y,16,fill="#0b2836",outline="#276071",tags=tag)
        self.text(x,y,symbol,size=13,tags=tag)
        self.canvas.tag_bind(tag,"<Button-1>",lambda _e:action())

    def _composer(self,tk):
        c=self.canvas
        outline = (210,580,750,580,785,580,785,615,785,650,750,650,
                   210,650,175,650,175,615,175,580)
        c.create_polygon(*self.xy(*outline),smooth=True,splinesteps=24,fill="#0a2937",
                         outline=CYAN,width=max(1,round(2*self.scale)))
        self._logo(204,615)
        self.entry=tk.Entry(c,bg="#0a2937",fg="#e8f8fc",insertbackground=CYAN,
                            relief="flat",font=("Segoe UI",max(8,round(14*self.scale))),bd=0)
        c.create_window(*self.xy(232,615),window=self.entry,anchor="w",width=round(430*self.scale))
        self.entry.bind("<Return>",lambda _e:self.submit())
        prompt="Jarvis’e ne yapmak istediğini yaz..."
        self.entry.insert(0,prompt)
        self.entry.configure(fg="#9db4c8")
        self.entry.bind("<FocusIn>",lambda _e:self.entry.selection_range(0,"end")
                        if self.entry.get()==prompt else None)
        self.entry.bind("<KeyPress>",lambda _e:self.entry.configure(fg="#e8f8fc"))
        self.prompt=prompt
        self._small_action("attach","＋",690,615,self._attach)
        self._small_action("talk","◉",727,615,self.dock.toggle_talk)
        self._small_action("send","➤",764,615,self.submit)

    def _attach(self):
        self.dock.open(focus=True)
        self.dock.pick_file()

    def submit(self):
        value=self.entry.get().strip()
        if value and value != self.prompt:
            self.dock.open(focus=True)
            self.dock.entry.delete("1.0","end")
            self.dock.entry.insert("1.0",value)
            self.dock.send()
        return "break"

    def activate(self,key):
        if key=="sound":
            self.dock.toggle_output()
        elif key=="mic":
            self.dock.toggle_mic()
        elif key in PAGES:
            self.dock.navigate_hud(PAGES[key])
            return
        self.refresh_flags()

    def refresh_flags(self):
        flags=self.dock.runtime.engine.flags
        for key,flag in (("sound","speak"),("mic","mic")):
            self.canvas.itemconfigure(self.controls[key],outline=CYAN if flags.get(flag,True) else "#3a6976",
                                      dash=() if flags.get(flag,True) else (4,3))

    def update_frame(self,frame):
        if frame is None or self.frame is frame:
            return
        from PIL import Image, ImageTk
        self.frame=frame
        image=frame.convert("RGBA")
        image.thumbnail((round(270*self.scale),round(400*self.scale)),Image.Resampling.LANCZOS)
        # Upscale only the displayed copy; never run a second animation player.
        factor=min(270*self.scale/image.width,400*self.scale/image.height)
        if factor>1:
            image=image.resize((max(1,round(image.width*factor)),max(1,round(image.height*factor))),Image.Resampling.LANCZOS)
        self.photo=ImageTk.PhotoImage(image,master=self.window)
        self.canvas.itemconfigure(self.figure,image=self.photo)
        self.canvas.coords(self.figure,*self.xy(480,520-image.height/(2*self.scale)))
