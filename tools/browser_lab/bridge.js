// Sustituye al servidor local: las peticiones /api/... van a un Web Worker que ejecuta Python (Pyodide).
const worker = new Worker("lab-worker.js", { type: "module" });
const waiting = new Map();
const blobUrls = new Map();
let counter = 0;

const banner = document.createElement("div");
banner.className = "lab-banner";
banner.setAttribute("role", "status");
banner.textContent = "Preparando Python en el navegador…";
const style = document.createElement("style");
style.textContent = `.lab-banner{position:fixed;left:50%;bottom:18px;transform:translateX(-50%);z-index:50;max-width:min(92vw,640px);
  padding:10px 16px;border-radius:10px;background:#12263a;border:1px solid #2b4a66;color:#e8f1fa;font:14px/1.4 system-ui,sans-serif;
  box-shadow:0 6px 24px rgba(0,0,0,.35)}.lab-banner.error{background:#3a1717;border-color:#7a2c2c}.lab-banner[hidden]{display:none}`;
document.head.append(style);
document.addEventListener("DOMContentLoaded", () => document.body.append(banner));

function failed(message) {
  banner.hidden = false;
  banner.classList.add("error");
  banner.textContent = `No se pudo iniciar Python en el navegador: ${message}. Usa un navegador de escritorio actualizado (Chrome, Edge, Firefox o Safari).`;
}

worker.addEventListener("error", event => failed(event.message || "el proceso de cálculo no arrancó"));

worker.onmessage = ({ data }) => {
  if (data.type === "progress") { banner.textContent = `${data.message} (solo la primera vez puede tardar ~1 min)`; return; }
  if (data.type === "ready") { banner.hidden = true; return; }
  if (data.type === "failed") { failed(data.message); return; }
  if (data.type === "busy") {
    banner.classList.remove("error");
    banner.hidden = !data.busy;
    if (data.busy) banner.textContent = "Calculando en tu navegador… la página puede tardar unos minutos en responder.";
    return;
  }
  const pending = waiting.get(data.id);
  if (!pending) return;
  waiting.delete(data.id);
  pending(data);
};

function request(method, path, body) {
  const id = ++counter;
  return new Promise(resolve => {
    waiting.set(id, resolve);
    worker.postMessage({ id, method, path, body }, body ? [body] : []);
  });
}

async function blobUrl(path, name) {
  if (!blobUrls.has(path)) {
    const reply = await request("GET", path);
    if (reply.status !== 200) throw new Error(`No se pudo obtener ${name}.`);
    blobUrls.set(path, URL.createObjectURL(new Blob([reply.body], { type: reply.contentType })));
  }
  return blobUrls.get(path);
}

const STEP_MESSAGE = "La versión en el navegador no puede leer archivos STEP. Usa «Ingreso manual» o, para cargar el CAD, " +
  "la versión de Windows (Releases del repositorio) o GitHub Codespaces.";

export async function labFetch(url, options = {}) {
  if (typeof url !== "string" || !url.startsWith("/api/")) return fetch(url, options);
  const path = url;
  const method = (options.method || "GET").toUpperCase();
  if (method === "POST" && path === "/api/upload/step") {
    return new Response(JSON.stringify({ message: STEP_MESSAGE }), { status: 400, headers: { "Content-Type": "application/json" } });
  }
  let body = null;
  if (options.body instanceof Blob) body = await options.body.arrayBuffer();
  else if (typeof options.body === "string") body = new TextEncoder().encode(options.body).buffer;
  const reply = await request(method, path, body);
  const headers = { "Content-Type": reply.contentType };
  if (!reply.contentType.startsWith("application/json") || reply.status !== 200 || !path.startsWith("/api/jobs/")) {
    return new Response(reply.body, { status: reply.status, headers });
  }
  const job = JSON.parse(new TextDecoder().decode(reply.body));
  if (job.state === "done" && job.files) {
    for (const [name, filePath] of Object.entries(job.files)) job.files[name] = await blobUrl(filePath, name);
  }
  return new Response(JSON.stringify(job), { status: 200, headers });
}
