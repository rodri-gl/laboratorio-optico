"""Interfaz de escritorio para ejecutar los dos programas en secuencia."""

from datetime import datetime
import json
import os
from pathlib import Path
from queue import Empty, Queue
import subprocess
import sys
from tempfile import TemporaryDirectory
from threading import Thread
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from .data import load_json, save_json


PROJECT = Path(__file__).resolve().parents[1]
CONFIGS = PROJECT / "configs"


class Workbench:
    def __init__(self, root):
        self.root = root
        self.root.title("Reconstrucción óptica")
        self.root.geometry("1000x750")
        self.root.minsize(820, 630)
        self.busy = False
        self.events = Queue()
        self.status = tk.StringVar(value="Edite el laminado o abra una pantalla ya medida.")
        self.result = None
        self.image = None
        self.root.protocol("WM_DELETE_WINDOW", self._close)

        layout = ttk.Frame(root, padding=20)
        layout.pack(fill="both", expand=True)
        ttk.Label(layout, text="Reconstrucción óptica", font=("Segoe UI", 21, "bold")).pack(anchor="w")
        ttk.Label(layout, text="Interferometría espectral axial · Laminados transparentes").pack(anchor="w", pady=(2, 14))
        self.tabs = ttk.Notebook(layout)
        self.tabs.pack(fill="both", expand=True)
        simulator = ttk.Frame(self.tabs, padding=14)
        inverter = ttk.Frame(self.tabs, padding=14)
        self.tabs.add(simulator, text="1   Simular medición")
        self.tabs.add(inverter, text="2   Reconstruir")
        self.inverter = inverter
        self._simulation_tab(simulator)
        self._inversion_tab(inverter)
        self.progress = ttk.Progressbar(layout, mode="indeterminate", length=100)
        self.progress.pack(side="right", padx=(12, 0), pady=(12, 0))
        ttk.Label(layout, textvariable=self.status, wraplength=770).pack(side="left", anchor="w", pady=(12, 0))
        self.root.after(150, self._poll)

    def _simulation_tab(self, tab):
        tab.columnconfigure(1, weight=1)
        tab.rowconfigure(4, weight=1)
        self.spectral = tk.StringVar(value=str(CONFIGS / "spectral.json"))
        self.sim_output = tk.StringVar()
        self.to_csv = tk.BooleanVar(value=True)
        self.seed = tk.StringVar(value="318")
        self._path(tab, 0, "Banda espectral", self.spectral, [("JSON", "*.json")])
        self._path(tab, 1, "Destino nuevo", self.sim_output, directory=True, prefix="medicion")
        ttk.Label(tab, text="Laminado · frente, espesores, índices y calibración").grid(row=2, column=0, columnspan=2, sticky="w", pady=(9, 4))
        ttk.Button(tab, text="Cargar JSON…", command=self._load_laminate).grid(row=2, column=2, sticky="e")
        ttk.Label(tab, text="Use expression_mm para fórmulas, o polynomial_mm[i][j] para coeficientes de uⁱvʲ.").grid(
            row=3, column=0, columnspan=3, sticky="w", pady=(0, 5))
        self.laminate = tk.Text(tab, wrap="none", font=("Consolas", 10), undo=True, height=12,
                                background="#f6f8fa", foreground="#1f2937", padx=10, pady=8)
        scroll = ttk.Scrollbar(tab, command=self.laminate.yview)
        self.laminate.configure(yscrollcommand=scroll.set)
        self.laminate.grid(row=4, column=0, columnspan=3, sticky="nsew")
        scroll.grid(row=4, column=3, sticky="ns")
        self._set_laminate(CONFIGS / "laminado_manual.json")
        actions = ttk.Frame(tab)
        actions.grid(row=5, column=0, columnspan=3, sticky="ew", pady=(10, 0))
        ttk.Checkbutton(actions, text="Exportar pantalla CSV + JSON", variable=self.to_csv).pack(side="left")
        ttk.Label(actions, text="Semilla").pack(side="left", padx=(14, 5))
        ttk.Entry(actions, textvariable=self.seed, width=8).pack(side="left")
        self.simulate = ttk.Button(actions, text="Simular y pasar a reconstrucción", command=self._simulate)
        self.simulate.pack(side="right")

    def _inversion_tab(self, tab):
        tab.columnconfigure(1, weight=1)
        tab.rowconfigure(6, weight=1)
        self.measurement = tk.StringVar()
        self.priors = tk.StringVar(value=str(CONFIGS / "spatial_unknown.json"))
        self.inv_output = tk.StringVar()
        self.threshold = tk.StringVar()
        self._path(tab, 0, "Pantalla medida", self.measurement, [("Pantalla HDF5 / CSV", "*.h5 *.csv")])
        self._path(tab, 1, "Priors independientes", self.priors, [("JSON", "*.json")])
        self._path(tab, 2, "Destino nuevo", self.inv_output, directory=True, prefix="reconstruccion")
        ttk.Label(tab, text="Alerta geométrica local (mm)").grid(row=3, column=0, sticky="w", pady=5)
        ttk.Entry(tab, textvariable=self.threshold, width=12).grid(row=3, column=1, sticky="w", padx=8)
        self.invert = ttk.Button(tab, text="Reconstruir superficies", command=self._invert)
        self.invert.grid(row=3, column=2, sticky="e")
        self.summary = tk.StringVar(value="Las curvas, los espesores y la calidad se generan a partir de la pantalla.")
        ttk.Label(tab, textvariable=self.summary, justify="left", wraplength=770).grid(
            row=4, column=0, columnspan=3, sticky="w", pady=(12, 4))
        actions = ttk.Frame(tab)
        actions.grid(row=5, column=0, columnspan=3, sticky="w", pady=(0, 5))
        self.result_actions = []
        for title, name in [("Superficies 3D", "surfaces.png"), ("Calidad", "quality.png"), ("Espectro", "spectral_fit.png")]:
            button = ttk.Button(actions, text=title, command=lambda image=name: self._preview(image), state="disabled")
            button.pack(side="left", padx=(0, 6))
            self.result_actions.append((button, name))
        if os.name == "nt":
            self.open_output = ttk.Button(actions, text="Abrir resultados", command=self._open_output, state="disabled")
            self.open_output.pack(side="left")
        self.preview = ttk.Label(tab, anchor="center")
        self.preview.grid(row=6, column=0, columnspan=3, sticky="nsew")

    def _path(self, tab, row, label, value, types=None, directory=False, prefix=""):
        ttk.Label(tab, text=label).grid(row=row, column=0, sticky="w", pady=4)
        ttk.Entry(tab, textvariable=value).grid(row=row, column=1, sticky="ew", padx=8)

        def choose():
            if directory:
                parent = filedialog.askdirectory(title="Seleccione la carpeta contenedora")
                if parent:
                    value.set(str(self._destination(prefix, Path(parent))))
            else:
                path = filedialog.askopenfilename(filetypes=types)
                if path:
                    value.set(path)

        ttk.Button(tab, text="Elegir…", command=choose).grid(row=row, column=2, sticky="e")

    def _set_laminate(self, path):
        self.laminate.delete("1.0", "end")
        self.laminate.insert("1.0", path.read_text(encoding="utf-8"))

    def _load_laminate(self):
        selected = filedialog.askopenfilename(filetypes=[("Laminado JSON", "*.json")])
        if selected:
            try:
                self._set_laminate(Path(selected))
            except (OSError, UnicodeError) as error:
                messagebox.showerror("Laminado", str(error))

    def _destination(self, prefix, parent=None):
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        return (parent or PROJECT / "runs") / f"{prefix}_{stamp}"

    def _simulate(self):
        try:
            laminate = json.loads(self.laminate.get("1.0", "end"))
            seed = int(self.seed.get())
            if seed < 0:
                raise ValueError("La semilla debe ser un entero no negativo")
        except ValueError as error:
            messagebox.showerror("Revise el laminado", str(error))
            return
        destination = Path(self.sim_output.get().strip()) if self.sim_output.get().strip() else self._destination("medicion")
        args = ["simular.py", "--spectral", self.spectral.get(), "--output", str(destination), "--seed", str(seed)]
        screen = destination / ("pantalla.csv" if self.to_csv.get() else "measurement.h5")
        if self.to_csv.get():
            args.append("--csv")
        self._start(args, "Simulando la medición…", screen, laminate)

    def _invert(self):
        if not self.measurement.get().strip() or not self.priors.get().strip():
            messagebox.showerror("Reconstrucción", "Seleccione una pantalla y un archivo de priors.")
            return
        destination = Path(self.inv_output.get().strip()) if self.inv_output.get().strip() else self._destination("reconstruccion")
        args = ["reconstruir.py", self.measurement.get(), "--priors", self.priors.get(), "--output", str(destination), "--plots"]
        if self.threshold.get().strip():
            args += ["--max-local-deviation-mm", self.threshold.get().strip().replace(",", ".")]
        self._start(args, "Reconstruyendo superficies…", destination)

    def _start(self, args, status, result, laminate=None):
        if self.busy:
            return
        self.busy = True
        self.status.set(status)
        self.progress.start(15)
        for button in (self.simulate, self.invert):
            button.configure(state="disabled")
        Thread(target=self._run, args=(args, result, laminate), daemon=True).start()

    def _run(self, args, result, laminate):
        try:
            with TemporaryDirectory(prefix="optica_gui_") as directory:
                if laminate is not None:
                    local = Path(directory) / "laminado.json"
                    save_json(local, laminate)
                    args += ["--laminate", str(local)]
                # Los scripts se ejecutan por ruta absoluta; conservan el directorio actual de la interfaz.
                env = {**os.environ, "PYTHONIOENCODING": "utf-8", "OPENBLAS_NUM_THREADS": "1"}
                execution = subprocess.run([sys.executable, str(PROJECT / args[0]), *args[1:]], capture_output=True,
                                           text=True, encoding="utf-8", errors="replace", env=env,
                                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            failure = execution.stderr.strip().splitlines()[-1] if execution.returncode and execution.stderr.strip() else ""
            if execution.returncode and not failure:
                failure = f"El programa terminó con código {execution.returncode}."
        except (OSError, ValueError, TypeError) as error:
            failure = str(error)
        self.events.put((result, laminate is not None, failure))

    def _poll(self):
        try:
            result, simulated, failure = self.events.get_nowait()
        except Empty:
            self.root.after(150, self._poll)
            return
        self.busy = False
        self.progress.stop()
        for button in (self.simulate, self.invert):
            button.configure(state="normal")
        if failure:
            self.status.set(failure)
        elif simulated:
            self.status.set(f"Pantalla guardada en {result}")
            self.measurement.set(str(result))
            self.tabs.select(self.inverter)
        else:
            self.status.set(f"Resultados guardados en {result}")
            self._show_result(result)
        self.root.after(150, self._poll)

    def _show_result(self, result):
        self.result = result
        summary = load_json(result / "parametros.json")
        indices = ", ".join(f"{v:.6g}" if v is not None else "indeterminado" for v in summary["indices_by_medium"][1:-1])
        thickness = ", ".join(f"{d['median_mm']:.4f}" for d in summary["axial_thickness"]) or "indeterminado"
        self.summary.set(f"{summary['reconstructed_pixels']}/{summary['observed_pixels']} píxeles reconstruidos · "
                         f"{summary['geometric_alert_pixels']} alertas geométricas\n"
                         f"Índices por capa: {indices}   |   Espesores axiales medianos (mm): {thickness}")
        for button, name in self.result_actions:
            button.configure(state="normal" if (result / name).exists() else "disabled")
        if os.name == "nt":
            self.open_output.configure(state="normal")
        self._preview("surfaces.png" if (result / "surfaces.png").exists() else "quality.png")

    def _open_output(self):
        if self.result is not None:
            os.startfile(self.result)

    def _preview(self, filename):
        image = tk.PhotoImage(file=str(self.result / filename))
        factor = max(1, (image.width()+779)//780, (image.height()+319)//320)
        self.image = image.subsample(factor)
        self.preview.configure(image=self.image)

    def _close(self):
        if self.busy:
            self.status.set("Espere a que termine el cálculo antes de cerrar la interfaz.")
        else:
            self.root.destroy()


def launch():
    root = tk.Tk()
    Workbench(root)
    root.mainloop()
