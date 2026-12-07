"""Genera docs/lab/: el laboratorio web que corre en el navegador con Pyodide (GitHub Pages).

Copia la interfaz de optica/web_ui, cambia las llamadas al servidor por el puente
tools/browser_lab/bridge.js y empaqueta el código Python en lab.zip.

    python tools/build_browser_lab.py            # Pyodide desde el CDN de jsDelivr
    python tools/build_browser_lab.py --pyodide-url http://127.0.0.1:8000/pyodide/   # pruebas sin red
"""

import argparse
from pathlib import Path
import shutil
import zipfile

ROOT = Path(__file__).resolve().parents[1]
UI = ROOT / "optica" / "web_ui"
TEMPLATES = Path(__file__).with_name("browser_lab")
PYODIDE_VERSION = "314.0.8"
PYODIDE_URL = f"https://cdn.jsdelivr.net/pyodide/v{PYODIDE_VERSION}/full/"
PACKAGE = ["optica", "configs", "intercambio_demo", "simular.py", "reconstruir.py"]
SKIP = {"__pycache__", ".pyc"}


def replace(text, old, new, count=1):
    if text.count(old) != count:
        raise SystemExit(f"No se encontró exactamente {count} vez/veces: {old[:60]!r}")
    return text.replace(old, new)


def build(output, pyodide_url):
    output.mkdir(parents=True, exist_ok=True)

    page = (UI / "index.html").read_text(encoding="utf-8")
    page = replace(page, 'href="/style.css"', 'href="style.css"')
    page = replace(page, 'src="/app.js"', 'src="app.js"')
    page = replace(page, '<title>Laboratorio óptico</title>',
                   '<title>Laboratorio óptico · en el navegador</title>\n  <link rel="icon" href="data:,">')
    # En el navegador el ingreso manual es la entrada principal; STEP queda para la versión de escritorio.
    page = replace(page, '<button type="button" data-method="cad" class="active" aria-pressed="true">',
                   '<button type="button" data-method="cad" aria-pressed="false">')
    page = replace(page, '<button type="button" data-method="manual" aria-pressed="false">',
                   '<button type="button" data-method="manual" class="active" aria-pressed="true">')
    page = replace(page, '<form id="cad-input">',
                   '<form id="cad-input" hidden>\n          <p class="hint">La versión en el navegador no lee archivos STEP. '
                   'Para cargar el CAD usa la versión de Windows (Releases del repositorio) o GitHub Codespaces.</p>')
    page = replace(page, '<form id="manual-input" hidden>', '<form id="manual-input">')
    page = replace(page, '<footer>Interferometría espectral de reflexión <span>·</span> Modelo axial</footer>',
                   '<footer>Interferometría espectral de reflexión <span>·</span> Modelo axial <span>·</span> '
                   'Python en tu navegador (Pyodide) <span>·</span> <a href="../">Proyecto</a></footer>')
    (output / "index.html").write_text(page, encoding="utf-8")

    app = (UI / "app.js").read_text(encoding="utf-8")
    app = replace(app, 'import { SurfaceViewer } from "/viewer.js";',
                  'import { labFetch } from "./bridge.js";\nimport { SurfaceViewer } from "./viewer.js";')
    app = replace(app, 'from "/result.js";', 'from "./result.js";')
    app = replace(app, "const response = await fetch(url, options);", "const response = await labFetch(url, options);")
    app = replace(app, "const response = await fetch(url);", "const response = await labFetch(url);")
    (output / "app.js").write_text(app, encoding="utf-8")

    result = (UI / "result.js").read_text(encoding="utf-8")
    result = replace(result, 'from "/viewer.js";', 'from "./viewer.js";')
    result = replace(result, 'from "/quality.js";', 'from "./quality.js";')
    (output / "result.js").write_text(result, encoding="utf-8")

    for name in ("viewer.js", "quality.js", "style.css"):
        text = (UI / name).read_text(encoding="utf-8")
        if 'from "/' in text:
            raise SystemExit(f"{name} importa una ruta absoluta; actualiza este programa.")
        (output / name).write_text(text, encoding="utf-8")

    shutil.copyfile(TEMPLATES / "bridge.js", output / "bridge.js")
    worker = (TEMPLATES / "lab-worker.js").read_text(encoding="utf-8")
    (output / "lab-worker.js").write_text(replace(worker, "__PYODIDE_URL__", pyodide_url, count=2), encoding="utf-8")

    with zipfile.ZipFile(output / "lab.zip", "w", zipfile.ZIP_DEFLATED) as archive:
        for item in PACKAGE:
            source = ROOT / item
            files = [source] if source.is_file() else sorted(p for p in source.rglob("*") if p.is_file())
            for path in files:
                if SKIP.intersection(path.parts) or path.suffix in SKIP:
                    continue
                archive.write(path, path.relative_to(ROOT).as_posix())
    print(f"Laboratorio en el navegador generado en {output} (Pyodide {pyodide_url})")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--output", type=Path, default=ROOT / "docs" / "lab")
    parser.add_argument("--pyodide-url", default=PYODIDE_URL)
    args = parser.parse_args()
    build(args.output, args.pyodide_url if args.pyodide_url.endswith("/") else args.pyodide_url + "/")
