"""Launcher window: check the gun, calibrate, try the demo, start the driver for a game.

It only starts the demo and the driver as separate programs and shows what they print.
"""
import glob
import json
import os
import queue
import subprocess
import sys
import threading
import tkinter as tk
from tkinter import ttk

from .paths import app_dir, tool_command

BG, PANEL, EDGE = "#0d1226", "#161d38", "#2a3358"
FG, MUTED, BLUE, RED, GREEN = "#ffffff", "#9aa4c4", "#2f9bff", "#ff483c", "#62ea7b"
VERSION = "0.6.0"


def resource(name):
    base = getattr(sys, "_MEIPASS", app_dir())
    return os.path.join(base, "packaging", name)


def profiles():
    found = []
    for path in sorted(glob.glob(os.path.join(app_dir(), "profiles", "*.json"))):
        try:
            with open(path, encoding="utf-8") as f:
                name = json.load(f).get("name") or os.path.basename(path)
        except (OSError, ValueError):
            continue
        found.append((name, path))
    return found


class Launcher:
    def __init__(self):
        if sys.platform.startswith("win"):
            try:
                import ctypes
                ctypes.windll.shcore.SetProcessDpiAwareness(1)
                ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("pmgun.lightgun.launcher")
            except Exception:
                pass
        self.root = root = tk.Tk()
        root.title("Polymega GC01 Light Gun")
        root.configure(bg=BG)
        root.resizable(False, False)
        self.scale = max(1.0, root.winfo_fpixels("1i") / 96.0)
        try:
            if sys.platform.startswith("win"):
                root.iconbitmap(resource("polymega.ico"))
            self.icon = tk.PhotoImage(file=resource("polymega.png")).subsample(4)
        except tk.TclError:
            self.icon = None
        self.proc = None
        self.lines = queue.Queue()
        self.buttons = []
        self.build()
        root.protocol("WM_DELETE_WINDOW", self.close)
        root.after(100, self.pump)
        self.say("Plug the gun into a USB port, then press 1.")

    # -- layout
    def px(self, n):
        return int(round(n * self.scale))

    def font(self, size, bold=False):
        return ("Segoe UI" if sys.platform.startswith("win") else "DejaVu Sans", size, "bold" if bold else "normal")

    def button(self, parent, text, command, color=BLUE, width=None):
        b = tk.Button(parent, text=text, command=command, font=self.font(11, True), fg=FG, bg=color,
                      activebackground=FG, activeforeground=BG, disabledforeground="#5b6382",
                      relief="flat", bd=0, padx=self.px(14), pady=self.px(9), cursor="hand2", width=width)
        return b

    def build(self):
        root, px = self.root, self.px
        w = px(640)
        # header: the white tracking border around a dark screen, as the driver draws it
        head = tk.Canvas(root, width=w, height=px(118), bg=BG, highlightthickness=0)
        head.pack()
        head.create_rectangle(px(14), px(14), w - px(14), px(108), fill=FG, outline="")
        head.create_rectangle(px(22), px(22), w - px(22), px(100), fill=BG, outline="")
        if self.icon:
            head.create_image(px(60), px(61), image=self.icon)
        head.create_text(px(102), px(50), anchor="w", text="Polymega GC01 Light Gun", fill=FG, font=self.font(18, True))
        head.create_text(px(103), px(78), anchor="w", fill=MUTED, font=self.font(9),
                         text="PC driver %s  -  unofficial, not affiliated with Playmaji or Sinden" % VERSION)

        steps = tk.Frame(root, bg=BG)
        steps.pack(fill="x", padx=px(14), pady=(px(4), px(8)))
        for i, (text, command) in enumerate((("1  Check gun", self.check), ("2  Calibrate", self.calibrate),
                                             ("3  Try the demo", self.demo))):
            b = self.button(steps, text, command)
            b.grid(row=0, column=i, sticky="ew", padx=(0 if i == 0 else px(8), 0))
            steps.columnconfigure(i, weight=1, uniform="steps")
            self.buttons.append(b)

        play = tk.Frame(root, bg=PANEL, highlightbackground=EDGE, highlightthickness=1)
        play.pack(fill="x", padx=px(14), pady=(0, px(8)))
        tk.Label(play, text="4  Play a game", bg=PANEL, fg=FG, font=self.font(11, True)).grid(
            row=0, column=0, sticky="w", padx=px(12), pady=(px(10), px(4)), columnspan=3)
        tk.Label(play, text="Controls for", bg=PANEL, fg=MUTED, font=self.font(10)).grid(row=1, column=0, sticky="w", padx=(px(12), px(6)))
        self.profiles = profiles()
        self.profile = tk.StringVar(value=self.profiles[0][0] if self.profiles else "")
        style = ttk.Style()
        try:
            style.theme_use("clam")
        except tk.TclError:
            pass
        style.configure("Gun.TCombobox", fieldbackground=BG, background=EDGE, foreground=FG, arrowcolor=FG,
                        bordercolor=EDGE, lightcolor=EDGE, darkcolor=EDGE, selectbackground=BG, selectforeground=FG)
        style.map("Gun.TCombobox", fieldbackground=[("readonly", BG)], foreground=[("readonly", FG)])
        self.combo = ttk.Combobox(play, textvariable=self.profile, values=[n for n, _ in self.profiles],
                                  state="readonly", style="Gun.TCombobox", font=self.font(10), width=30)
        self.combo.grid(row=1, column=1, sticky="w", pady=px(4))
        self.dry = tk.BooleanVar(value=False)
        tk.Checkbutton(play, text="Practice run: show the border, send nothing to the game", variable=self.dry,
                       bg=PANEL, fg=MUTED, selectcolor=BG, activebackground=PANEL, activeforeground=FG,
                       font=self.font(9)).grid(row=2, column=0, columnspan=2, sticky="w", padx=px(8))
        self.start = self.button(play, "Start driver", self.toggle_driver, GREEN, width=12)
        self.start.configure(fg=BG)
        self.start.grid(row=1, column=2, rowspan=2, sticky="e", padx=px(12), pady=(0, px(10)))
        play.columnconfigure(1, weight=1)

        self.log = tk.Text(root, height=11, width=10, bg="#080b18", fg="#cfd6f0", insertbackground=FG, relief="flat",
                           font=("Consolas" if sys.platform.startswith("win") else "DejaVu Sans Mono", 9),
                           padx=px(8), pady=px(6), state="disabled", wrap="word",
                           highlightbackground=EDGE, highlightthickness=1)
        self.log.pack(fill="both", padx=px(14))

        foot = tk.Frame(root, bg=BG)
        foot.pack(fill="x", padx=px(14), pady=px(10))
        self.status = tk.Label(foot, text="", bg=BG, fg=MUTED, font=self.font(9), anchor="w")
        self.status.pack(side="left", fill="x", expand=True)
        folder = tk.Button(foot, text="Open folder", command=self.open_folder, font=self.font(9), fg=MUTED, bg=BG,
                           activebackground=PANEL, activeforeground=FG, relief="flat", bd=0, cursor="hand2")
        folder.pack(side="right")
        root.update_idletasks()
        root.geometry("+%d+%d" % ((root.winfo_screenwidth() - root.winfo_width()) // 2,
                                  max(0, (root.winfo_screenheight() - root.winfo_height()) // 2 - 40)))

    # -- output
    def say(self, text):
        self.log.configure(state="normal")
        self.log.insert("end", text.rstrip() + "\n")
        if int(self.log.index("end-1c").split(".")[0]) > 400:
            self.log.delete("1.0", "100.0")
        self.log.see("end")
        self.log.configure(state="disabled")

    def pump(self):
        try:
            while True:
                item = self.lines.get_nowait()
                if item is None:
                    self.finished()
                else:
                    self.say(item)
        except queue.Empty:
            pass
        self.root.after(100, self.pump)

    # -- running a tool
    def running(self):
        return self.proc is not None and self.proc.poll() is None

    def launch(self, tool, args, what):
        if self.running():
            self.say("Something is still running. Stop it first.")
            return False
        flags = 0x08000000 if sys.platform.startswith("win") else 0        # no console window
        try:
            self.proc = subprocess.Popen(tool_command(tool) + args, cwd=app_dir(), stdin=subprocess.PIPE,
                                         stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                                         errors="replace", bufsize=1, creationflags=flags)
        except OSError as error:
            self.say("Could not start: %s" % error)
            return False
        self.what = tool
        self.status.configure(text=what)
        for b in self.buttons:
            b.configure(state="disabled")
        if tool != "driver":
            self.start.configure(state="disabled")
        threading.Thread(target=self.reader, args=(self.proc,), daemon=True).start()
        return True

    def reader(self, proc):
        for line in proc.stdout:
            self.lines.put(line)
        proc.wait()
        self.lines.put(None)

    def finished(self):
        self.status.configure(text="")
        for b in self.buttons:
            b.configure(state="normal")
        self.start.configure(state="normal", text="Start driver", bg=GREEN, fg=BG)
        self.proc = None

    # -- actions
    def check(self):
        self.say("--- checking the gun")
        self.launch("driver", ["--check"], "Checking...")

    def calibrate(self):
        self.say("--- calibration: sweep the gun, then shoot each target (Esc cancels)")
        self.launch("demo", ["--start", "calibrate", "--exit-after-cal"], "Calibrating...")

    def demo(self):
        self.say("--- demo (Q or Esc quits)")
        self.launch("demo", [], "Demo running...")

    def toggle_driver(self):
        if self.running() and self.what == "driver":
            self.say("--- stopping the driver")
            try:
                self.proc.stdin.write("quit\n")
                self.proc.stdin.flush()
            except (OSError, ValueError):
                self.proc.terminate()
            return
        args = ["--control-stdin", "--calibrate-if-needed"]
        path = dict(self.profiles).get(self.profile.get())
        if path:
            args += ["--profile", path]
        if self.dry.get():
            args.append("--dry-run")
        self.say("--- driver: %s%s" % (self.profile.get() or "default controls", " (practice run)" if self.dry.get() else ""))
        if self.launch("driver", args, "Driver running: start or switch to your game."):
            self.start.configure(text="Stop driver", bg=RED, fg=FG)

    def open_folder(self):
        folder = app_dir()
        if sys.platform.startswith("win"):
            os.startfile(folder)
        else:
            subprocess.Popen(["xdg-open", folder])

    def close(self):
        if self.running():
            try:
                self.proc.stdin.write("quit\n")
                self.proc.stdin.flush()
                self.proc.wait(timeout=3)
            except Exception:
                self.proc.terminate()
        self.root.destroy()


def main():
    Launcher().root.mainloop()
    return 0
