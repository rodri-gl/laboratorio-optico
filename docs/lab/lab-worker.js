// Ejecuta el paquete optica dentro del navegador con Pyodide.
// La página le envía peticiones /api/... y recibe las mismas respuestas que daría el servidor local.
// Es un module worker: Pyodide 314 ya no admite workers clásicos.
import { loadPyodide } from "https://cdn.jsdelivr.net/pyodide/v314.0.8/full/pyodide.mjs";
const PYODIDE_URL = "https://cdn.jsdelivr.net/pyodide/v314.0.8/full/";

const progress = message => self.postMessage({ type: "progress", message });

const ready = (async () => {
  progress("Descargando Python para el navegador…");
  const pyodide = await loadPyodide({ indexURL: PYODIDE_URL });
  progress("Instalando numpy, scipy, h5py y matplotlib…");
  await pyodide.loadPackage(["numpy", "scipy", "h5py", "matplotlib"]);
  progress("Cargando el laboratorio…");
  const archive = await fetch("lab.zip", { cache: "no-cache" });
  if (!archive.ok) throw new Error("No se pudo descargar lab.zip.");
  pyodide.unpackArchive(await archive.arrayBuffer(), "zip", { extractDir: "/home/pyodide/lab" });
  pyodide.runPython(`
import os, sys
os.environ["MPLBACKEND"] = "Agg"
os.environ["OPENBLAS_NUM_THREADS"] = "1"
sys.path.insert(0, "/home/pyodide/lab")
os.chdir("/home/pyodide/lab")
`);
  const browser = pyodide.pyimport("optica.browser");
  self.postMessage({ type: "ready" });
  return browser;
})();
ready.catch(error => self.postMessage({ type: "failed", message: String(error && error.message || error) }));

self.onmessage = async ({ data }) => {
  const { id, method, path, body } = data;
  let reply;
  try {
    const browser = await ready;
    const result = browser.handle(method, path, body ? new Uint8Array(body) : null);
    const [status, contentType, payload] = result.toJs();
    result.destroy();
    const bytes = payload instanceof Uint8Array ? payload : new Uint8Array(payload);
    const buffer = bytes.buffer.slice(bytes.byteOffset, bytes.byteOffset + bytes.byteLength);
    reply = { id, status, contentType, body: buffer };
    self.postMessage(reply, [buffer]);
    if (browser.pending()) {
      self.postMessage({ type: "busy", busy: true });
      try { browser.run_pending(); } finally { self.postMessage({ type: "busy", busy: false }); }
    }
  } catch (error) {
    const message = JSON.stringify({ message: `Python en el navegador: ${error && error.message || error}` });
    self.postMessage({ id, status: 503, contentType: "application/json", body: new TextEncoder().encode(message).buffer });
  }
};
