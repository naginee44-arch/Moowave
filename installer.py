import ctypes
import os
import shutil
import subprocess
import sys
import threading
import time
import tkinter as tk
from tkinter import filedialog, messagebox
import winreg

try:
    ctypes.windll.shcore.SetProcessDpiAwareness(2)
except Exception:
    try:
        ctypes.windll.user32.SetProcessDPIAware()
    except Exception:
        pass

APP_NAME = "MooWave"
APP_VERSION = "2.5.33"
PUBLISHER = "MooWave Studio"
CREATE_NO_WINDOW = 0x08000000

if getattr(sys, "frozen", False):
    RESOURCE_DIR = sys._MEIPASS  # type: ignore[attr-defined]
else:
    RESOURCE_DIR = os.path.dirname(os.path.abspath(__file__))

PAYLOAD_EXE = os.path.join(RESOURCE_DIR, "MooWave.exe")
if not os.path.exists(PAYLOAD_EXE):
    PAYLOAD_EXE = os.path.join(RESOURCE_DIR, "dist", "MooWave.exe")

ICON_ICO = os.path.join(RESOURCE_DIR, "assets", "moowave.ico")
ICON_PNG_96 = os.path.join(RESOURCE_DIR, "assets", "moowave_96.png")

DEFAULT_INSTALL_DIR = os.path.join(
    os.environ.get("LOCALAPPDATA", os.path.expanduser("~")),
    "Programs",
    APP_NAME,
)
UNINSTALL_REG_KEY = rf"Software\Microsoft\Windows\CurrentVersion\Uninstall\{APP_NAME}"


def create_shortcut(lnk_path: str, target_path: str, icon_path: str, work_dir: str, desc: str):
    os.makedirs(os.path.dirname(lnk_path), exist_ok=True)
    ps = (
        "$ws = New-Object -ComObject WScript.Shell; "
        f"$s = $ws.CreateShortcut('{lnk_path.replace(chr(39), chr(39)*2)}'); "
        f"$s.TargetPath = '{target_path.replace(chr(39), chr(39)*2)}'; "
        f"$s.WorkingDirectory = '{work_dir.replace(chr(39), chr(39)*2)}'; "
        f"$s.IconLocation = '{icon_path.replace(chr(39), chr(39)*2)},0'; "
        f"$s.Description = '{desc.replace(chr(39), chr(39)*2)}'; "
        "$s.Save()"
    )
    subprocess.run(
        ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", ps],
        creationflags=CREATE_NO_WINDOW,
        check=False,
    )


def get_desktop_dir() -> str:
    ps = "[Environment]::GetFolderPath('Desktop')"
    try:
        out = subprocess.check_output(
            ["powershell", "-NoProfile", "-Command", ps],
            text=True,
            creationflags=CREATE_NO_WINDOW,
        ).strip()
        if out and os.path.isdir(out):
            return out
    except Exception:
        pass
    return os.path.join(os.path.expanduser("~"), "Desktop")


def get_start_menu_dir() -> str:
    return os.path.join(
        os.environ.get("APPDATA", os.path.expanduser("~")),
        "Microsoft",
        "Windows",
        "Start Menu",
        "Programs",
        APP_NAME,
    )


def register_uninstaller(install_dir: str, exe_path: str, icon_path: str, uninstall_bat: str):
    try:
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, UNINSTALL_REG_KEY) as key:
            winreg.SetValueEx(key, "DisplayName", 0, winreg.REG_SZ, f"{APP_NAME} (FiveM Farm Helper)")
            winreg.SetValueEx(key, "DisplayVersion", 0, winreg.REG_SZ, APP_VERSION)
            winreg.SetValueEx(key, "Publisher", 0, winreg.REG_SZ, PUBLISHER)
            winreg.SetValueEx(key, "InstallLocation", 0, winreg.REG_SZ, install_dir)
            winreg.SetValueEx(key, "DisplayIcon", 0, winreg.REG_SZ, icon_path)
            winreg.SetValueEx(key, "UninstallString", 0, winreg.REG_SZ, f'"{uninstall_bat}"')
            winreg.SetValueEx(key, "NoModify", 0, winreg.REG_DWORD, 1)
            winreg.SetValueEx(key, "NoRepair", 0, winreg.REG_DWORD, 1)
    except Exception:
        pass


def write_uninstaller_bat(install_dir: str, desktop_lnk: str, start_dir: str) -> str:
    bat_path = os.path.join(install_dir, "Uninstall_MooWave.bat")
    content = (
        "@echo off\r\n"
        "taskkill /F /IM MooWave.exe >nul 2>&1\r\n"
        f'if exist "{desktop_lnk}" del /F /Q "{desktop_lnk}"\r\n'
        f'if exist "{start_dir}" rmdir /S /Q "{start_dir}"\r\n'
        f'reg delete "HKCU\\{UNINSTALL_REG_KEY}" /f >nul 2>&1\r\n'
        "echo Uninstalling MooWave...\r\n"
        f'start "" cmd /c "timeout /t 2 /nobreak >nul & rmdir /S /Q ""{install_dir}"""\r\n'
    )
    with open(bat_path, "w", encoding="ascii", errors="ignore") as f:
        f.write(content)
    return bat_path


class InstallerApp:
    def __init__(self, root: tk.Tk):
        self.root = root
        self.root.title(f"ติดตั้ง {APP_NAME} v{APP_VERSION}")
        self.root.geometry("480x440")
        self.root.resizable(False, False)
        self.root.configure(bg="#0b1120")

        if os.path.exists(ICON_ICO):
            try:
                self.root.iconbitmap(ICON_ICO)
            except Exception:
                pass

        # Center on screen
        self.root.update_idletasks()
        sw = self.root.winfo_screenwidth()
        sh = self.root.winfo_screenheight()
        self.root.geometry(f"480x440+{(sw - 480) // 2}+{(sh - 440) // 2}")

        self.install_dir_var = tk.StringVar(value=DEFAULT_INSTALL_DIR)
        self.desktop_var = tk.BooleanVar(value=True)
        self.startmenu_var = tk.BooleanVar(value=True)
        self.launch_var = tk.BooleanVar(value=True)
        self._logo = None
        if os.path.exists(ICON_PNG_96):
            try:
                self._logo = tk.PhotoImage(file=ICON_PNG_96)
            except Exception:
                pass

        self._build_ui()

    def _build_ui(self):
        bg = "#0b1120"
        card = "#111827"

        # Hero header
        hero = tk.Frame(self.root, bg="#0f172a", padx=20, pady=18)
        hero.pack(fill="x")

        if self._logo is not None:
            tk.Label(hero, image=self._logo, bg="#0f172a").pack(side="left", padx=(0, 16))

        txt = tk.Frame(hero, bg="#0f172a")
        txt.pack(side="left", fill="both", expand=True)

        tk.Label(
            txt,
            text=f"{APP_NAME}",
            font=("Segoe UI", 20, "bold"),
            bg="#0f172a",
            fg="#38bdf8",
            anchor="w",
        ).pack(fill="x", pady=(6, 2))

        tk.Label(
            txt,
            text=f"เวอร์ชัน {APP_VERSION}  •  FiveM Farm Auto-Helper",
            font=("Segoe UI", 9),
            bg="#0f172a",
            fg="#94a3b8",
            anchor="w",
        ).pack(fill="x")

        tk.Label(
            txt,
            text="Overlay แปะปุ่ม • อ่านเวลาจากจอ • กด H เปิดเมนู • เล่นอีกจอได้",
            font=("Segoe UI", 8),
            bg="#0f172a",
            fg="#4ade80",
            anchor="w",
        ).pack(fill="x", pady=(6, 0))

        body = tk.Frame(self.root, bg=bg, padx=20, pady=14)
        body.pack(fill="both", expand=True)

        # Install directory picker
        tk.Label(
            body,
            text="โฟลเดอร์สำหรับติดตั้งโปรแกรม:",
            font=("Segoe UI", 9, "bold"),
            bg=bg,
            fg="#e2e8f0",
            anchor="w",
        ).pack(fill="x", pady=(0, 4))

        path_row = tk.Frame(body, bg=bg)
        path_row.pack(fill="x", pady=(0, 12))

        tk.Entry(
            path_row,
            textvariable=self.install_dir_var,
            font=("Consolas", 9),
            bg=card,
            fg="#f8fafc",
            insertbackground="#38bdf8",
            relief="flat",
            highlightthickness=1,
            highlightbackground="#334155",
            highlightcolor="#38bdf8",
        ).pack(side="left", fill="x", expand=True, ipady=6, padx=(0, 6))

        tk.Button(
            path_row,
            text="เลือก...",
            font=("Segoe UI", 9),
            bg="#1e293b",
            fg="#e2e8f0",
            activebackground="#334155",
            activeforeground="white",
            relief="flat",
            padx=12,
            pady=5,
            cursor="hand2",
            command=self._browse_dir,
        ).pack(side="right")

        # Options card
        opts = tk.Frame(body, bg=card, padx=14, pady=10, highlightthickness=1, highlightbackground="#1e293b")
        opts.pack(fill="x", pady=(0, 14))

        for text, var in (
            ("สร้างไอคอนทางลัดบนหน้าจอ (Desktop)", self.desktop_var),
            ("เพิ่มในเมนู Start (Start Menu)", self.startmenu_var),
            ("เปิดโปรแกรม MooWave ทันทีหลังติดตั้งเสร็จ", self.launch_var),
        ):
            tk.Checkbutton(
                opts,
                text=text,
                variable=var,
                bg=card,
                fg="#e2e8f0",
                selectcolor="#0b1120",
                activebackground=card,
                activeforeground="white",
                font=("Segoe UI", 9),
                anchor="w",
            ).pack(fill="x", pady=2)

        # Progress bar (custom canvas)
        self.status_lbl = tk.Label(
            body,
            text="พร้อมติดตั้ง MooWave ลงในเครื่องของคุณ",
            font=("Segoe UI", 9),
            bg=bg,
            fg="#94a3b8",
            anchor="w",
        )
        self.status_lbl.pack(fill="x", pady=(0, 6))

        self.progress_canvas = tk.Canvas(body, height=8, bg="#1e293b", highlightthickness=0)
        self.progress_canvas.pack(fill="x", pady=(0, 14))
        self.progress_bar = self.progress_canvas.create_rectangle(0, 0, 0, 8, fill="#38bdf8", outline="")

        # Action button
        self.install_btn = tk.Button(
            body,
            text="ติดตั้ง MooWave เลย",
            font=("Segoe UI", 11, "bold"),
            bg="#16a34a",
            fg="white",
            activebackground="#15803d",
            activeforeground="white",
            relief="flat",
            pady=10,
            cursor="hand2",
            command=self._start_install,
        )
        self.install_btn.pack(fill="x")

    def _browse_dir(self):
        chosen = filedialog.askdirectory(initialdir=self.install_dir_var.get())
        if chosen:
            self.install_dir_var.set(chosen)

    def _set_progress(self, pct: float, msg: str, color: str = "#38bdf8"):
        def _apply():
            w = self.progress_canvas.winfo_width() or 440
            self.progress_canvas.coords(self.progress_bar, 0, 0, int(w * pct), 8)
            self.progress_canvas.itemconfig(self.progress_bar, fill=color)
            self.status_lbl.config(text=msg, fg=color if pct >= 1.0 else "#cbd5e1")

        self.root.after(0, _apply)

    def _start_install(self):
        if not os.path.exists(PAYLOAD_EXE):
            messagebox.showerror("ไม่พบไฟล์", f"ไม่พบไฟล์ตัวโปรแกรม: {PAYLOAD_EXE}")
            return
        self.install_btn.config(state="disabled", text="กำลังติดตั้ง...", bg="#334155")
        threading.Thread(target=self._do_install, daemon=True).start()

    def _do_install(self):
        try:
            install_dir = self.install_dir_var.get().strip() or DEFAULT_INSTALL_DIR
            self._set_progress(0.15, "กำลังปิด MooWave ตัวเก่าและเตรียมโฟลเดอร์...")
            # Close any running MooWave.exe (works even on elevated instances because Setup runs as Admin!)
            for _ in range(3):
                subprocess.run(
                    ["taskkill", "/F", "/IM", "MooWave.exe"],
                    creationflags=CREATE_NO_WINDOW,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                )
                time.sleep(0.30)
            os.makedirs(install_dir, exist_ok=True)

            self._set_progress(0.45, "กำลังคัดลอก MooWave.exe และไอคอน...")
            dst_exe = os.path.join(install_dir, "MooWave.exe")
            dst_ico = os.path.join(install_dir, "moowave.ico")
            last_err = None
            for attempt in range(8):
                try:
                    shutil.copy2(PAYLOAD_EXE, dst_exe)
                    last_err = None
                    break
                except PermissionError as e:
                    last_err = e
                    subprocess.run(
                        ["taskkill", "/F", "/IM", "MooWave.exe"],
                        creationflags=CREATE_NO_WINDOW,
                        stdout=subprocess.DEVNULL,
                        stderr=subprocess.DEVNULL,
                    )
                    time.sleep(0.40)
            if last_err is not None:
                raise last_err
            if os.path.exists(ICON_ICO):
                shutil.copy2(ICON_ICO, dst_ico)

            desktop_lnk = os.path.join(get_desktop_dir(), f"{APP_NAME}.lnk")
            start_dir = get_start_menu_dir()
            start_lnk = os.path.join(start_dir, f"{APP_NAME}.lnk")

            self._set_progress(0.75, "กำลังสร้างทางลัดและลงทะเบียนโปรแกรม...")
            if self.desktop_var.get():
                create_shortcut(desktop_lnk, dst_exe, dst_ico, install_dir, "MooWave FiveM Farm Helper")

            uninstall_bat = write_uninstaller_bat(install_dir, desktop_lnk, start_dir)
            if self.startmenu_var.get():
                create_shortcut(start_lnk, dst_exe, dst_ico, install_dir, "MooWave FiveM Farm Helper")
                create_shortcut(
                    os.path.join(start_dir, f"Uninstall {APP_NAME}.lnk"),
                    uninstall_bat,
                    dst_ico,
                    install_dir,
                    f"ถอนการติดตั้ง {APP_NAME}",
                )

            register_uninstaller(install_dir, dst_exe, dst_ico, uninstall_bat)

            self._set_progress(1.0, "ติดตั้ง MooWave เสร็จสมบูรณ์!", "#4ade80")
            time.sleep(0.4)

            if self.launch_var.get():
                subprocess.Popen([dst_exe], cwd=install_dir)

            def _done():
                self.install_btn.config(
                    state="normal",
                    text="เสร็จสิ้น — ปิดหน้าต่างนี้",
                    bg="#2563eb",
                    activebackground="#1d4ed8",
                    command=self.root.destroy,
                )

            self.root.after(0, _done)
        except Exception as exc:
            self._set_progress(0.0, f"เกิดข้อผิดพลาด: {exc}", "#f87171")
            self.root.after(
                0,
                lambda: self.install_btn.config(state="normal", text="ลองติดตั้งอีกครั้ง", bg="#16a34a"),
            )


def main():
    root = tk.Tk()
    InstallerApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
