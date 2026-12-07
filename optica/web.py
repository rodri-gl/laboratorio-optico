"""Servidor local de la interfaz web. Los cálculos corren en los dos programas Python."""

from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import shutil
import socket
import subprocess
import sys
from threading import Lock, Thread, Timer
import time
from urllib.parse import urlsplit
from uuid import uuid4
import webbrowser

from .data import load_json, save_json


ROOT = Path(__file__).resolve().parents[1]
ASSETS = Path(__file__).with_name("web_ui")
CONFIGS = ROOT / "configs"
RUNS = ROOT / "runs" / "web"
PUBLIC = {
    "simulate": ("measurement.h5", "pantalla.csv", "pantalla.json", "deteccion_cad.json"),
    "invert": ("parametros.json", "surface_functions.json", "surfaces.obj", "surfaces.png", "quality.png", "calidad.json",
               "spectral_fit.png", "mapa_calidad.csv", "reconstruction.h5", "diagnostics.json", "datos_vidrio.json", "resultado.html"),
}
STATIC = {"/": ("index.html", "text/html; charset=utf-8"), "/style.css": ("style.css", "text/css; charset=utf-8"),
          "/app.js": ("app.js", "text/javascript; charset=utf-8"), "/viewer.js": ("viewer.js", "text/javascript; charset=utf-8"),
          "/quality.js": ("quality.js", "text/javascript; charset=utf-8"), "/result.js": ("result.js", "text/javascript; charset=utf-8")}
TYPES = {".json": "application/json", ".csv": "text/csv; charset=utf-8", ".png": "image/png"}


def safe_id(value):
    return isinstance(value, str) and len(value) == 32 and all(c in "0123456789abcdef" for c in value)


class Workspace:
    def __init__(self, runs=RUNS, project=ROOT, max_age_s=None):
        self.runs = runs
        self.project = project
        self.jobs = {}
        self.lock = Lock()
        self.max_age_s = max_age_s

    def prune(self):
        """Modo público: borra corridas y cargas más antiguas que max_age_s."""
        if not self.max_age_s:
            return
        limit = time.time() - self.max_age_s
        for base in (self.runs, self.runs / "uploads"):
            if not base.is_dir():
                continue
            for folder in base.iterdir():
                if folder.is_dir() and safe_id(folder.name) and folder.stat().st_mtime < limit:
                    shutil.rmtree(folder, ignore_errors=True)
                    self.jobs.pop(folder.name, None)

    def demo(self, kind):
        base = self.project / "intercambio_demo"
        folder = base / ("medicion" if kind == "simulate" else "reconstruccion")
        return folder

    def report(self, identifier, kind, folder):
        prefix = f"/api/demo/{kind}" if identifier == "demo" else f"/api/files/{identifier}"
        files = {name: f"{prefix}/{name}" for name in PUBLIC[kind] if (folder / name).is_file()}
        result = {"id": identifier, "kind": kind, "state": "done", "files": files}
        if kind == "invert" and "parametros.json" in files:
            result["summary"] = load_json(folder / "parametros.json")
        if kind == "simulate" and "deteccion_cad.json" in files:
            result["cad"] = load_json(folder / "deteccion_cad.json")
        return result

    def _measurement(self, body):
        source = body.get("source")
        if source == "demo":
            path = self.demo("simulate") / "measurement.h5"
        elif safe_id(source) and body.get("sourceType") == "generated":
            job = self.jobs.get(source)
            if not job or job["state"] != "done" or job["kind"] != "simulate":
                raise ValueError("Seleccione una simulación terminada de esta sesión.")
            path = self.runs / source / "output" / "pantalla.csv"
        elif safe_id(source) and body.get("sourceType") == "uploaded":
            folder = self.runs / "uploads" / source
            path = folder / "measurement.h5"
            if not path.is_file():
                path = folder / "pantalla.csv"
        else:
            raise ValueError("Seleccione una pantalla de datos.")
        if not path.is_file():
            raise ValueError("La pantalla de datos no está disponible.")
        return path

    def cad_path(self, identifier):
        if not safe_id(identifier):
            raise ValueError("Selecciona un archivo STEP.")
        path = self.runs / "uploads" / identifier / "laminado.stp"
        if not path.is_file():
            raise ValueError("El STEP ya no está disponible. Vuelve a cargarlo.")
        return path

    def start(self, kind, body):
        with self.lock:
            if any(job["state"] == "running" for job in self.jobs.values()):
                raise RuntimeError("Hay un cálculo en curso. Espere a que termine.")
            self.prune()
            identifier = uuid4().hex
            folder = self.runs / identifier
            output = folder / "output"
            if kind == "simulate":
                seed = body.get("seed", 0)
                if type(seed) is not int or not 0 <= seed <= 2**32-1:
                    raise ValueError("La semilla debe ser un entero entre 0 y 4294967295.")
                if "manual" in body:
                    from .acquisition import scan_settings

                    settings = body["manual"]
                    spectral = load_json(CONFIGS / "spectral.json")
                    counts = [settings[key]["points"] for key in ("x", "y")]
                    _, plan = scan_settings(len(settings["layers"]), "manual", spectral)
                    if any(type(n) is not int or n < 1 for n in counts) or counts[0]*counts[1]*plan["samples"] > 7_000_000:
                        raise ValueError("Reduce los puntos de la cuadrícula para mantener el CSV dentro del rango de la página.")
                    folder.mkdir(parents=True)
                    save_json(folder / "laminado.json", settings)
                    profile = ["--laminate", folder / "laminado.json", "--scan", "manual"]
                else:
                    profile = ["--step", self.cad_path(body.get("step")), "--scan", "cad"]
                    if "noise_std" in body:
                        noise = body["noise_std"]
                        if type(noise) not in (int, float) or not 0 <= noise < float("inf"):
                            raise ValueError("La desviación del ruido debe ser un número finito no negativo.")
                        profile.extend(("--noise-std", noise))
                args = ["simular.py", *profile, "--seed", seed, "--spectral", CONFIGS / "spectral.json",
                        "--output", output, "--csv-portable"]
            else:
                measurement = self._measurement(body)
                args = ["reconstruir.py", measurement, "--output", output, "--plots"]
            job = {"id": identifier, "kind": kind, "state": "running"}
            self.jobs[identifier] = job
            Thread(target=self._run, args=(job, args, output), daemon=True).start()
            return job.copy()

    def _run(self, job, args, output):
        import os

        try:
            command = [sys.executable, str(self.project / args[0]), *map(str, args[1:])]
            run = subprocess.run(command, cwd=self.project, capture_output=True, encoding="utf-8", errors="replace",
                                 env={**os.environ, "PYTHONIOENCODING": "utf-8", "OPENBLAS_NUM_THREADS": "1"},
                                 creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            if run.returncode:
                lines = run.stderr.strip().splitlines()
                raise ValueError(lines[-1] if lines else f"El programa terminó con código {run.returncode}.")
            if job["kind"] == "invert":
                functions = output / "surface_functions.json"
                combined = {"parameters": load_json(output / "parametros.json"),
                            "surface_functions": load_json(functions) if functions.exists() else None}
                save_json(output / "datos_vidrio.json", combined)
                from .portable import export_html

                export_html(output, output / "resultado.html")
            finished = self.report(job["id"], job["kind"], output)
        except (OSError, ValueError, KeyError) as error:
            finished = {**job, "state": "error", "message": str(error)}
        with self.lock:
            job.update(finished)


class LocalServer(ThreadingHTTPServer):
    allow_reuse_address = sys.platform != "win32"

    def __init__(self, port, workspace, host="127.0.0.1", public=False):
        super().__init__((host, port), Handler)
        self.workspace = workspace
        self.public = public
        self.url = f"http://127.0.0.1:{self.server_port}"

    def server_bind(self):
        if sys.platform == "win32":
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        super().server_bind()


class Handler(BaseHTTPRequestHandler):
    def _json(self, payload, status=200):
        data = json.dumps(payload, ensure_ascii=False, allow_nan=False).encode("utf-8")
        self._headers(status, "application/json; charset=utf-8", len(data))
        self.wfile.write(data)

    def _headers(self, status, content_type, length):
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(length))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Cache-Control", "no-store")
        self.end_headers()

    def _file(self, path, content_type=None):
        if not path.is_file():
            self._json({"message": "Archivo no disponible."}, 404)
            return
        content_type = content_type or TYPES.get(path.suffix, "application/octet-stream")
        with path.open("rb") as stream:
            self._headers(200, content_type, path.stat().st_size)
            shutil.copyfileobj(stream, self.wfile)

    def _is_local(self):
        if self.server.public:
            return True
        return self.headers.get("Host") == self.server.url.removeprefix("http://")

    def _same_origin(self):
        origin = self.headers.get("Origin")
        if self.server.public:
            return origin is None or urlsplit(origin).netloc == self.headers.get("Host")
        return (origin or self.server.url) == self.server.url

    def do_GET(self):
        if not self._is_local():
            return self._json({"message": "Use la dirección local impresa en la terminal."}, 403)
        path = urlsplit(self.path).path
        workspace = self.server.workspace
        if path in STATIC:
            name, content_type = STATIC[path]
            return self._file(ASSETS / name, content_type)
        if path == "/api/config":
            return self._json({"manual": load_json(CONFIGS / "laminado_manual.json"),
                               "demo": {kind: workspace.report("demo", kind, workspace.demo(kind)) for kind in PUBLIC}})
        parts = path.strip("/").split("/")
        if len(parts) == 3 and parts[:2] == ["api", "jobs"]:
            with workspace.lock:
                job = workspace.jobs.get(parts[2])
                return self._json(job.copy()) if job else self._json({"message": "Cálculo no encontrado."}, 404)
        if len(parts) == 4 and parts[:2] == ["api", "files"]:
            _, _, identifier, name = parts
            job = workspace.jobs.get(identifier)
            if job and job["state"] == "done" and name in PUBLIC[job["kind"]]:
                return self._file(workspace.runs / identifier / "output" / name)
        if len(parts) == 4 and parts[:2] == ["api", "demo"]:
            _, _, kind, name = parts
            if kind in PUBLIC and name in PUBLIC[kind]:
                return self._file(workspace.demo(kind) / name)
        return self._json({"message": "Recurso no encontrado."}, 404)

    def do_POST(self):
        if not self._is_local() or self.headers.get("X-Optica") != "local" or not self._same_origin():
            return self._json({"message": "Abra la página desde su dirección local."}, 403)
        parts = urlsplit(self.path).path.strip("/").split("/")
        try:
            size = int(self.headers.get("Content-Length", "0"))
            if parts[:2] == ["api", "jobs"] and len(parts) == 3 and parts[2] in PUBLIC:
                if not 0 < size <= 262_144:
                    raise ValueError("El formulario supera el tamaño permitido.")
                return self._json(self.server.workspace.start(parts[2], json.loads(self.rfile.read(size))), 202)
            if parts[:2] == ["api", "upload"] and len(parts) == 3:
                return self._upload(parts[2], size)
        except RuntimeError as error:
            return self._json({"message": str(error)}, 409)
        except (KeyError, ValueError, TypeError, OSError) as error:
            return self._json({"message": str(error)}, 400)
        return self._json({"message": "Recurso no encontrado."}, 404)

    def _upload(self, kind, size):
        uploads = self.server.workspace.runs / "uploads"
        if not 0 < size <= 384*1024**2:
            raise ValueError("El archivo debe contener datos y pesar hasta 384 MiB.")
        if kind in {"csv", "h5", "step"}:
            identifier = uuid4().hex
            folder = uploads / identifier
            folder.mkdir(parents=True)
            target = folder / {"csv": "pantalla.csv", "h5": "measurement.h5", "step": "laminado.stp"}[kind]
        elif safe_id(kind) and (uploads / kind / "pantalla.csv").is_file():
            identifier = kind
            target = uploads / kind / "pantalla.json"
        else:
            raise ValueError("Seleccione un HDF5 o un CSV con su JSON adjunto.")
        with target.open("xb") as stream:
            remaining = size
            while remaining:
                block = self.rfile.read(min(remaining, 256*1024))
                if not block:
                    raise ValueError("La carga del archivo quedó incompleta.")
                stream.write(block)
                remaining -= len(block)
        return self._json({"id": identifier}, 201)


def launch(port=8765, open_browser=True, host="127.0.0.1", public=False):
    workspace = Workspace(max_age_s=6*3600 if public else None)
    with LocalServer(port, workspace, host, public) as server:
        print(f"Reconstrucción óptica · {server.url}" + (f" (modo público en {host}:{server.server_port})" if public else ""), flush=True)
        if open_browser:
            Timer(.25, webbrowser.open, args=(server.url,)).start()
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
