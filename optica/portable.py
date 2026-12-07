"""Empaqueta un resultado del laboratorio en un HTML sin dependencias externas."""

from base64 import b64encode
import json
from pathlib import Path
import re

from .data import load_json


ASSETS = Path(__file__).with_name("web_ui")
TEXT_FILES = {
    "surfaces.obj": "text/plain",
    "mapa_calidad.csv": "text/csv",
    "surface_functions.json": "application/json",
    "calidad.json": "application/json",
    "diagnostics.json": "application/json",
}
FIGURES = ("spectral_fit.png", "quality.png")


def _module(filename, exports):
    source = (ASSETS / filename).read_text(encoding="utf-8")
    source = re.sub(r"^import .+;\s*$", "", source, flags=re.MULTILINE)
    source = re.sub(r"^export ", "", source, flags=re.MULTILINE)
    return f"const {{{exports}}} = (() => {{\n{source}\nreturn {{{exports}}};\n}})();"


def export_html(results, target):
    """Publica las vistas y archivos derivados en una sola página local."""
    summary = load_json(results / "parametros.json")
    functions = results / "surface_functions.json"
    combined = {"parameters": summary, "surface_functions": load_json(functions) if functions.is_file() else None}
    payload = {"combined": combined, "documents": {}, "figures": {}}
    for name, media in TEXT_FILES.items():
        path = results / name
        if path.is_file():
            payload["documents"][name] = {"media": media, "text": path.read_text(encoding="utf-8")}
    for name in FIGURES:
        path = results / name
        if path.is_file():
            encoded = b64encode(path.read_bytes()).decode("ascii")
            payload["figures"][name] = f"data:image/png;base64,{encoded}"
    encoded_payload = json.dumps(payload, ensure_ascii=False, allow_nan=False, separators=(",", ":")).replace("<", "\\u003c")

    base = (ASSETS / "index.html").read_text(encoding="utf-8")
    result = base.split("<!-- result:start -->", 1)[1].split("<!-- result:end -->", 1)[0]
    result = result.replace('<section id="result" class="screen" hidden>', '<section id="result" class="screen">', 1)
    result = re.sub(r"<!-- online:start -->.*?<!-- online:end -->", "", result, flags=re.DOTALL)
    styles = (ASSETS / "style.css").read_text(encoding="utf-8")
    scripts = "\n".join([_module("viewer.js", "SurfaceViewer"), _module("quality.js", "QualityView"),
                          _module("result.js", "showResult")])
    with target.open("x", encoding="utf-8", newline="\n") as stream:
        stream.write(f'''<!doctype html>
<html lang="es">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; img-src data: blob:">
<title>Resultado · Laboratorio óptico</title>
<style>{styles}</style>
</head>
<body>
<header class="masthead"><div class="wrap topbar"><div class="brand"><span class="brand-mark" aria-hidden="true"><i></i><i></i><i></i></span> Laboratorio óptico</div><span class="top-link">Resultado exportado</span></div></header>
<main class="wrap">{result}<footer>Interferometría espectral de reflexión · Modelo axial</footer></main>
<script id="result-data" type="application/json">{encoded_payload}</script>
<script>
{scripts}
const payload = JSON.parse(document.getElementById("result-data").textContent);
const objectURL = (text, type) => URL.createObjectURL(new Blob([text], {{type}}));
const files = {{...payload.figures, "datos_vidrio.json": objectURL(JSON.stringify(payload.combined, null, 2), "application/json")}};
for (const [name, document] of Object.entries(payload.documents)) files[name] = objectURL(document.text, document.media);
const mesh = payload.documents["surfaces.obj"]?.text ?? null;
const quality = payload.documents["calidad.json"] ? JSON.parse(payload.documents["calidad.json"].text) : null;
showResult({{combined: payload.combined, mesh, quality, files}});
</script>
</body>
</html>
''')
