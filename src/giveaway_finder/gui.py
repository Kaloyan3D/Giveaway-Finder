from __future__ import annotations

import asyncio
import os
import queue
import subprocess
import sys
import threading
import tkinter as tk
from pathlib import Path
from tkinter import messagebox, ttk

from .orchestration.runner import RunResult, run_search
from .paths import ensure_runtime_dirs


class GiveawayFinderGUI(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("Bulgarian Giveaway Finder")
        self.geometry("780x610")
        self.minsize(680, 520)
        self.cancel_event = threading.Event()
        self.events: queue.Queue = queue.Queue()
        self.worker: threading.Thread | None = None
        self.last_output: Path | None = None
        self._build()
        self.after(100, self._drain_events)

    def _build(self) -> None:
        outer = ttk.Frame(self, padding=18)
        outer.pack(fill="both", expand=True)
        ttk.Label(outer, text="Bulgarian Giveaway Finder", font=("Segoe UI", 20, "bold")).pack(anchor="w")
        ttk.Label(outer, text="Wide public-web giveaway discovery using deterministic rules — no AI.").pack(anchor="w", pady=(2, 15))
        controls = ttk.Frame(outer)
        controls.pack(fill="x")
        self.start_button = ttk.Button(controls, text="START SEARCH", command=self.start)
        self.start_button.pack(side="left")
        self.stop_button = ttk.Button(controls, text="STOP", command=self.stop, state="disabled")
        self.stop_button.pack(side="left", padx=8)
        ttk.Button(controls, text="OPEN OUTPUT FOLDER", command=self.open_output).pack(side="left")
        self.open_excel_button = ttk.Button(controls, text="OPEN EXCEL", command=self.open_excel, state="disabled")
        self.open_excel_button.pack(side="left", padx=8)
        self.deep = tk.BooleanVar(value=False)
        ttk.Checkbutton(controls, text="Deep search", variable=self.deep).pack(side="right")
        self.force_fresh = tk.BooleanVar(value=False)
        ttk.Checkbutton(controls, text="Force fresh pages", variable=self.force_fresh).pack(side="right", padx=10)
        self.status = tk.StringVar(value="Status: Ready")
        ttk.Label(outer, textvariable=self.status, font=("Segoe UI", 11, "bold")).pack(anchor="w", pady=(18, 8))
        counters = ttk.Frame(outer)
        counters.pack(fill="x")
        self.counter_vars = {k: tk.StringVar(value=f"{label}: 0") for k, label in (("giveaways", "Potential results"), ("pages", "Pages checked"), ("urls", "URLs discovered"), ("errors", "Errors"))}
        for variable in self.counter_vars.values():
            ttk.Label(counters, textvariable=variable).pack(side="left", padx=(0, 28))
        self.progressbar = ttk.Progressbar(outer, mode="indeterminate")
        self.progressbar.pack(fill="x", pady=14)
        ttk.Label(outer, text="Activity").pack(anchor="w")
        log_frame = ttk.Frame(outer)
        log_frame.pack(fill="both", expand=True, pady=(4, 0))
        self.log = tk.Text(log_frame, height=20, wrap="word", state="disabled", font=("Consolas", 9))
        scroll = ttk.Scrollbar(log_frame, command=self.log.yview)
        self.log.configure(yscrollcommand=scroll.set)
        self.log.pack(side="left", fill="both", expand=True)
        scroll.pack(side="right", fill="y")

    def start(self) -> None:
        if self.worker and self.worker.is_alive(): return
        self.cancel_event.clear()
        self.start_button.configure(state="disabled")
        self.stop_button.configure(state="normal")
        self.open_excel_button.configure(state="disabled")
        self.progressbar.start(12)
        self._append("Search started.")
        def work():
            try:
                result = asyncio.run(run_search(deep=self.deep.get(), force_fresh=self.force_fresh.get(), progress=lambda p, m, c: self.events.put(("progress", p, m, c)), cancelled=self.cancel_event.is_set))
                self.events.put(("done", result))
            except Exception as exc:
                self.events.put(("error", str(exc)))
        self.worker = threading.Thread(target=work, daemon=True)
        self.worker.start()

    def stop(self) -> None:
        self.cancel_event.set()
        self.stop_button.configure(state="disabled")
        self._append("Stopping gracefully; partial results will be exported.")

    def _drain_events(self) -> None:
        try:
            while True:
                event = self.events.get_nowait()
                if event[0] == "progress":
                    _, phase, message, counters = event
                    self.status.set(f"Status: {phase}")
                    if message: self._append(message)
                    labels = {"giveaways": "Potential results", "pages": "Pages checked", "urls": "URLs discovered", "errors": "Errors"}
                    for key, value in counters.items(): self.counter_vars[key].set(f"{labels[key]}: {value}")
                elif event[0] == "done": self._finish(event[1])
                elif event[0] == "error": self._error(event[1])
        except queue.Empty:
            pass
        self.after(100, self._drain_events)

    def _finish(self, result: RunResult) -> None:
        self.progressbar.stop(); self.start_button.configure(state="normal"); self.stop_button.configure(state="disabled")
        self.last_output = result.output_path; self.open_excel_button.configure(state="normal")
        self.status.set("Status: Search cancelled" if result.cancelled else "Status: Search complete")
        message = (
            f"Active giveaways found: {result.stats.active}\n"
            f"New / External active: {result.stats.external_active}\n"
            f"Needs review: {result.stats.review}\n"
            f"External needs review: {result.stats.external_review}\n"
            f"Social candidates: {result.stats.social_candidates}\n\n"
            f"Excel saved:\n{result.output_path}"
        )
        self._append(message.replace("\n", " | "))
        messagebox.showinfo("Bulgarian Giveaway Finder", message)

    def _error(self, message: str) -> None:
        self.progressbar.stop(); self.start_button.configure(state="normal"); self.stop_button.configure(state="disabled")
        self.status.set("Status: Error"); self._append(f"Error: {message}"); messagebox.showerror("Search failed", f"The run could not finish.\n\n{message}\n\nSee the logs folder for details.")

    def _append(self, text: str) -> None:
        self.log.configure(state="normal"); self.log.insert("end", text + "\n"); self.log.see("end"); self.log.configure(state="disabled")

    def open_output(self) -> None: self._open(ensure_runtime_dirs() / "output")
    def open_excel(self) -> None:
        if self.last_output: self._open(self.last_output)
    @staticmethod
    def _open(path: Path) -> None:
        if hasattr(os, "startfile"): os.startfile(str(path))
        elif sys.platform == "darwin": subprocess.Popen(["open", str(path)])
        else: subprocess.Popen(["xdg-open", str(path)])


def launch_gui() -> None:
    ensure_runtime_dirs()
    GiveawayFinderGUI().mainloop()
