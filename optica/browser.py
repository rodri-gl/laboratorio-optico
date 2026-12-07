"""Puente para ejecutar el laboratorio web dentro del navegador con Pyodide.

No abre sockets ni procesos. Reutiliza el enrutamiento, las validaciones y los
programas de ``optica.web``: cada petición de la página se entrega a un
``Handler`` sin red, y los programas ``simular.py`` y ``reconstruir.py`` se
ejecutan en el mismo intérprete en lugar de un subproceso.
"""

import io
import os
import runpy
import sys
import traceback
from types import SimpleNamespace

os.environ.setdefault("MPLBACKEND", "Agg")

from . import web  # noqa: E402

_pending = []


class _DeferredThread:
    """Guarda el cálculo para ejecutarlo después de responder a la petición."""

    def __init__(self, target, args=(), kwargs=None, daemon=None):
        self._call = (target, args, kwargs or {})

    def start(self):
        _pending.append(self._call)


def _run_script(command, cwd=None, **_):
    script, *args = [str(part) for part in command[1:]]
    saved = sys.argv, os.getcwd(), sys.stderr, sys.stdout
    errors = io.StringIO()
    code = 0
    sys.argv, sys.stderr, sys.stdout = [script, *args], errors, io.StringIO()
    try:
        if cwd:
            os.chdir(cwd)
        runpy.run_path(script, run_name="__main__")
    except SystemExit as stop:
        if stop.code not in (None, 0):
            code = stop.code if isinstance(stop.code, int) else 1
            if not isinstance(stop.code, int):
                errors.write(f"{stop.code}\n")
    except Exception as error:  # el mensaje final es el que muestra la página
        traceback.print_exc(file=errors)
        errors.write(f"{error}\n")
        code = 1
    finally:
        sys.argv, _, sys.stderr, sys.stdout = saved
        os.chdir(saved[1])
    return SimpleNamespace(returncode=code, stderr=errors.getvalue(), stdout="")


web.Thread = _DeferredThread
web.subprocess = SimpleNamespace(run=_run_script)


class _Server:
    public = True
    url = "http://laboratorio.local"

    def __init__(self):
        self.workspace = web.Workspace()


class _Request(web.Handler):
    def __init__(self, server, path, headers, body):  # sin BaseHTTPRequestHandler.__init__
        self.server = server
        self.path = path
        self.headers = headers
        self.rfile = io.BytesIO(body)
        self.wfile = io.BytesIO()
        self.status = 500
        self.content_type = "application/octet-stream"

    def send_response(self, code, message=None):
        self.status = code

    def send_header(self, keyword, value):
        if keyword == "Content-Type":
            self.content_type = value

    def end_headers(self):
        pass


_server = _Server()


def handle(method, path, body=None):
    """Atiende una petición de la página. Devuelve (estado, tipo de contenido, bytes)."""
    if body is not None and hasattr(body, "to_bytes"):
        body = body.to_bytes()
    body = bytes(body or b"")
    headers = {"Host": "laboratorio.local", "X-Optica": "local", "Content-Length": str(len(body))}
    request = _Request(_server, path, headers, body)
    if method == "POST":
        request.do_POST()
    else:
        request.do_GET()
    return request.status, request.content_type, request.wfile.getvalue()


def pending():
    return len(_pending)


def run_pending():
    """Ejecuta los cálculos pendientes. Bloquea el intérprete hasta terminar."""
    while _pending:
        target, args, kwargs = _pending.pop(0)
        target(*args, **kwargs)
