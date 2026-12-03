"""Tkinter interface: Play, Library and Settings. Long jobs run in threads and report back through a queue."""
from __future__ import annotations

import queue
import shutil
import subprocess
import threading
import tkinter as tk
from tkinter import messagebox, ttk

from . import __version__
from .auth import offline_account
from .launcher import play_instance
from .library import add_instance, find_instance, load_instances, remove_instance
from .mojang import install_version, list_versions
from .paths import HOME, ensure_dirs
from .settings import Settings, load_settings


class App:
    def __init__(self, root: tk.Tk) -> None:
        ensure_dirs()
        self.root = root
        self.settings = load_settings()
        self.events: queue.Queue = queue.Queue()
        self.versions: list[dict] = []
        self.tasks = 0
        self.action_buttons: list[ttk.Button] = []

        root.title(f"UltraLauncher {__version__}")
        root.geometry("760x500")
        root.minsize(680, 440)

        notebook = ttk.Notebook(root)
        notebook.pack(fill="both", expand=True, padx=8, pady=8)
        self.play_tab = ttk.Frame(notebook, padding=12)
        self.library_tab = ttk.Frame(notebook, padding=12)
        self.settings_tab = ttk.Frame(notebook, padding=12)
        notebook.add(self.play_tab, text="Play")
        notebook.add(self.library_tab, text="Library")
        notebook.add(self.settings_tab, text="Settings")

        self._build_play()
        self._build_library()
        self._build_settings()

        self.status = tk.StringVar(value="Loading version list...")
        ttk.Label(root, textvariable=self.status, anchor="w").pack(fill="x", padx=8)
        self.bar = ttk.Progressbar(root, mode="determinate")
        self.bar.pack(fill="x", padx=8, pady=(4, 8))

        self.refresh_instances()
        self.run_async(lambda progress: list_versions(), on_done=self._versions_loaded)
        self.root.after(100, self._poll)

    # ----- layout -----

    def _build_play(self) -> None:
        tab = self.play_tab
        ttk.Label(tab, text="Instance").grid(row=0, column=0, sticky="w")
        self.play_choice = ttk.Combobox(tab, state="readonly")
        self.play_choice.grid(row=0, column=1, sticky="ew", padx=8, pady=4)
        self.play_button = ttk.Button(tab, text="Play", command=self.on_play)
        self.play_button.grid(row=1, column=0, columnspan=2, sticky="ew", pady=12, ipady=6)
        self.action_buttons.append(self.play_button)
        ttk.Label(
            tab, wraplength=620, justify="left",
            text="Pressing Play downloads anything missing for the chosen version, then starts it. "
                 "Accounts are offline: your username is used directly.",
        ).grid(row=2, column=0, columnspan=2, sticky="w")
        tab.columnconfigure(1, weight=1)

    def _build_library(self) -> None:
        tab = self.library_tab
        left = ttk.Frame(tab)
        left.pack(side="left", fill="both", expand=True)
        ttk.Label(left, text="Your instances").pack(anchor="w")
        self.instance_list = tk.Listbox(left, height=12, exportselection=False)
        self.instance_list.pack(fill="both", expand=True, pady=4)
        delete = ttk.Button(left, text="Delete selected", command=self.on_delete)
        delete.pack(fill="x")

        right = ttk.Frame(tab, padding=(16, 0, 0, 0))
        right.pack(side="left", fill="y")
        ttk.Label(right, text="New instance name").pack(anchor="w")
        self.new_name = ttk.Entry(right, width=26)
        self.new_name.pack(fill="x")
        ttk.Label(right, text="Minecraft version").pack(anchor="w", pady=(10, 0))
        self.new_version = ttk.Combobox(right, state="readonly", width=24)
        self.new_version.pack(fill="x")
        self.show_snapshots = tk.BooleanVar(value=False)
        ttk.Checkbutton(right, text="Show snapshots", variable=self.show_snapshots,
                        command=self.refresh_version_choices).pack(anchor="w", pady=4)
        create = ttk.Button(right, text="Create instance", command=self.on_create)
        create.pack(fill="x", pady=(8, 2))
        download = ttk.Button(right, text="Download version only", command=self.on_download)
        download.pack(fill="x")
        self.action_buttons += [delete, create, download]

    def _build_settings(self) -> None:
        tab = self.settings_tab
        self.setting_vars: dict[str, tk.StringVar] = {}
        rows = [("Username (offline)", "username"), ("Java executable", "java_path"),
                ("Memory (MB)", "memory_mb"), ("Extra JVM arguments", "jvm_args")]
        for row, (label, key) in enumerate(rows):
            ttk.Label(tab, text=label).grid(row=row, column=0, sticky="w", pady=4)
            var = tk.StringVar(value=str(getattr(self.settings, key)))
            ttk.Entry(tab, textvariable=var, width=44).grid(row=row, column=1, sticky="ew", padx=8)
            self.setting_vars[key] = var
        tab.columnconfigure(1, weight=1)
        buttons = ttk.Frame(tab)
        buttons.grid(row=len(rows), column=0, columnspan=2, sticky="w", pady=12)
        ttk.Button(buttons, text="Save", command=self.on_save_settings).pack(side="left")
        ttk.Button(buttons, text="Open data folder", command=self.on_open_folder).pack(side="left", padx=8)
        ttk.Label(tab, text=f"Data folder: {HOME}", wraplength=620).grid(
            row=len(rows) + 1, column=0, columnspan=2, sticky="w")

    # ----- state refresh -----

    def refresh_instances(self) -> None:
        names = [i.name for i in load_instances()]
        self.instance_list.delete(0, "end")
        for name in names:
            self.instance_list.insert("end", name)
        self.play_choice["values"] = names
        if self.play_choice.get() not in names:
            self.play_choice.set(names[0] if names else "")

    def refresh_version_choices(self) -> None:
        wanted = {"release", "snapshot"} if self.show_snapshots.get() else {"release"}
        ids = [v["id"] for v in self.versions if v["type"] in wanted]
        self.new_version["values"] = ids
        if self.new_version.get() not in ids:
            self.new_version.set(ids[0] if ids else "")

    def _versions_loaded(self, entries: list[dict]) -> None:
        self.versions = entries
        self.refresh_version_choices()
        self.status.set("Ready")

    def _on_launched(self, result) -> None:
        pid, log = result
        self.status.set(f"Minecraft is running (PID {pid}). Log: {log}")

    # ----- actions -----

    def on_play(self) -> None:
        name = self.play_choice.get()
        if not name:
            messagebox.showinfo("UltraLauncher", "Create an instance in the Library tab first.")
            return
        try:
            instance = find_instance(name)
            account = offline_account(self.settings.username)
        except ValueError as exc:
            messagebox.showerror("UltraLauncher", str(exc))
            return
        self.run_async(lambda progress: play_instance(instance, self.settings, account, progress),
                       on_done=self._on_launched)

    def on_create(self) -> None:
        version = self.new_version.get()
        if not version:
            messagebox.showwarning("UltraLauncher", "The version list has not loaded yet.")
            return
        try:
            instance = add_instance(self.new_name.get(), version)
        except ValueError as exc:
            messagebox.showerror("UltraLauncher", str(exc))
            return
        self.new_name.delete(0, "end")
        self.refresh_instances()
        self.play_choice.set(instance.name)
        self.status.set(f"Created '{instance.name}' ({version})")

    def on_delete(self) -> None:
        selection = self.instance_list.curselection()
        if not selection:
            return
        name = self.instance_list.get(selection[0])
        if not messagebox.askyesno("Delete instance",
                                   f"Delete '{name}' and its saves, mods and options?"):
            return
        try:
            remove_instance(name, delete_files=True)
        except ValueError as exc:
            messagebox.showerror("UltraLauncher", str(exc))
        self.refresh_instances()

    def on_download(self) -> None:
        version = self.new_version.get()
        if not version:
            return
        self.run_async(lambda progress: install_version(version, progress),
                       on_done=lambda _files: self.status.set(f"{version} is installed"))

    def on_save_settings(self) -> None:
        try:
            memory = int(self.setting_vars["memory_mb"].get())
            if not 512 <= memory <= 65536:
                raise ValueError("Memory must be between 512 and 65536 MB")
            username = self.setting_vars["username"].get().strip()
            offline_account(username)  # validates the name
            settings = Settings(
                username=username,
                java_path=self.setting_vars["java_path"].get().strip() or "java",
                memory_mb=memory,
                jvm_args=self.setting_vars["jvm_args"].get().strip(),
            )
        except ValueError as exc:
            messagebox.showerror("UltraLauncher", str(exc))
            return
        settings.save()
        self.settings = settings
        self.status.set("Settings saved")

    def on_open_folder(self) -> None:
        opener = shutil.which("xdg-open")
        if opener:
            subprocess.Popen([opener, str(HOME)])
        else:
            messagebox.showinfo("UltraLauncher", f"Data folder: {HOME}")

    # ----- background work -----

    def run_async(self, task, on_done=None) -> None:
        self.tasks += 1
        self._sync_buttons()

        def worker() -> None:
            try:
                result = task(self._progress)
            except Exception as exc:  # surface any failure to the user
                self.events.put(("error", f"{type(exc).__name__}: {exc}"))
            else:
                self.events.put(("done", result, on_done))

        threading.Thread(target=worker, daemon=True).start()

    def _progress(self, message: str, fraction: float | None = None) -> None:
        self.events.put(("progress", message, fraction))

    def _sync_buttons(self) -> None:
        state = "disabled" if self.tasks else "normal"
        for button in self.action_buttons:
            button.configure(state=state)

    def _finish(self) -> None:
        self.tasks -= 1
        self._sync_buttons()
        self.bar.stop()
        self.bar.configure(mode="determinate", value=0)

    def _poll(self) -> None:
        try:
            while True:
                event = self.events.get_nowait()
                kind = event[0]
                if kind == "progress":
                    _, message, fraction = event
                    self.status.set(message)
                    if fraction is None:
                        self.bar.configure(mode="indeterminate")
                        self.bar.start(12)
                    else:
                        self.bar.stop()
                        self.bar.configure(mode="determinate", value=fraction * 100)
                elif kind == "done":
                    _, result, callback = event
                    self._finish()
                    if callback:
                        callback(result)
                else:
                    self._finish()
                    self.status.set("Something went wrong")
                    messagebox.showerror("UltraLauncher", event[1])
        except queue.Empty:
            pass
        self.root.after(100, self._poll)


def run() -> None:
    root = tk.Tk()
    App(root)
    root.mainloop()
