import { SurfaceViewer } from "/viewer.js";
import { addRow, format, formula, range, redrawResult, showResult } from "/result.js";

const $ = id => document.getElementById(id);
const hero = new SurfaceViewer($("home-mesh"));
const state = { config: null, simulation: null, result: null, busy: false };
const routes = { inicio: "home", opciones: "options", construccion: "construction", pantalla: "measurement",
  reconstruccion: "inversion", resultado: "result" };
const value = id => $(id).valueAsNumber;
const measurePrefix = () => location.hash.startsWith("#/completo/") ? "#/completo/" : "#/";

async function api(url, options) {
  const response = await fetch(url, options);
  const result = await response.json();
  if (!response.ok) throw new Error(result.message || "La solicitud no pudo completarse.");
  return result;
}

function post(url, content, json = true) {
  return api(url, { method: "POST", headers: { "X-Optica": "local", "Content-Type": json ? "application/json" : "application/octet-stream" },
    body: json ? JSON.stringify(content) : content });
}

async function loadMesh(url) {
  const response = await fetch(url);
  if (!response.ok) throw new Error("No se pudo abrir la malla de superficies.");
  return response.text();
}

function navigate() {
  const path = (location.hash || "#/inicio").slice(2).split("/");
  const complete = path[0] === "completo";
  const page = routes[path.at(-1)] || "home";
  if ((page === "measurement" && !state.simulation) || (page === "result" && !state.result)
      || (page === "inversion" && complete && !state.simulation)) {
    location.replace(complete ? "#/completo/construccion" : "#/opciones");
    return;
  }
  for (const screen of document.querySelectorAll(".screen")) screen.hidden = screen.id !== page;
  for (const badge of document.querySelectorAll("[data-workflow]")) {
    badge.textContent = complete ? `Proceso completo · ${["construction", "measurement"].includes(page) ? "Construcción" : "Reconstrucción"}` : "";
    badge.hidden = !complete;
  }
  $("continue-full").hidden = !complete;
  $("generated-source").hidden = !complete;
  $("upload-fields").hidden = complete;
  if (page === "measurement") showMeasurement(state.simulation);
  if (page === "inversion" && complete) reconstructGenerated();
  if (page === "home") requestAnimationFrame(() => hero.render());
  if (page === "result") redrawResult();
  window.scrollTo(0, 0);
  const heading = $(page).querySelector("h1");
  heading.tabIndex = -1;
  heading.focus({ preventScroll: true });
}

function status(id, message, { busy = false, error = false } = {}) {
  const line = $(id);
  line.textContent = message;
  line.hidden = !message;
  line.classList.toggle("error", error);
  line.classList.toggle("processing", busy);
}

function showMeasurement(simulation) {
  const cad = simulation.cad;
  $("csv-download").href = simulation.files["pantalla.csv"];
  $("cad-report").hidden = !cad;
  if (!cad) return;
  const interval = item => range([item.min_mm, item.max_mm]);
  $("cad-region").textContent = `${cad.layers.length} capas · eje ${cad.axis} · cuadrícula x de ${interval(cad.region.x)} mm e y de ${interval(cad.region.y)} mm`;
  $("cad-report-download").href = simulation.files["deteccion_cad.json"];
  $("cad-report-layers").replaceChildren();
  for (const layer of cad.layers) addRow($("cad-report-layers"), [layer.name || `Sólido ${layer.solid}`,
    layer.material, format(layer.median_thickness_mm), format(layer.index)]);
}

async function runJob(kind, data) {
  let job = await post(`/api/jobs/${kind}`, data);
  while (job.state === "running") {
    await new Promise(resolve => setTimeout(resolve, 650));
    job = await api(`/api/jobs/${job.id}`);
  }
  if (job.state === "error") throw new Error(job.message);
  return job;
}

function actionEnabled() {
  $("cad-file").disabled = state.busy || !state.config;
  $("generate-cad").disabled = state.busy || !state.config;
  $("generate-manual").disabled = state.busy || !state.config;
  $("measurement-file").disabled = state.busy || !state.config;
}

async function withJob(id, message, callback) {
  if (state.busy) return;
  state.busy = true;
  actionEnabled();
  status(id, message, { busy: true });
  try { await callback(); status(id, ""); }
  catch (error) { status(id, error.message, { error: true }); }
  finally { state.busy = false; actionEnabled(); }
}

function showManual(count, surfaces = [], layers = []) {
  $("manual-surfaces").replaceChildren();
  $("manual-layers").replaceChildren();
  for (let j = 0; j < count; j++) {
    const label = document.createElement("label"), input = document.createElement("textarea");
    label.className = "field";
    label.textContent = `Superficie ${j} (mm)`;
    input.className = "formula";
    input.rows = 2;
    input.required = true;
    input.spellcheck = false;
    input.value = surfaces[j] ?? (j === 0 ? "0" : `(${ $("manual-surfaces").lastElementChild.querySelector("textarea").value }) + 1.5`);
    label.append(input);
    $("manual-surfaces").append(label);
    if (j === 0) continue;
    const layer = document.createElement("div");
    layer.className = "layer-row edit-layer";
    layer.innerHTML = `<span class="layer-number">Capa ${j}</span><label>Espesor axial (mm)<input data-thickness class="formula" placeholder="Derivado de las superficies"></label><label>Índice n<input data-index type="number" min="1.150001" max="1.949999" step="any" required aria-label="Índice de la capa ${j}"></label>`;
    layer.querySelector("[data-thickness]").value = layers[j-1]?.thickness ?? "";
    layer.querySelector("[data-index]").value = layers[j-1]?.index ?? 1.52;
    $("manual-layers").append(layer);
  }
}

function layerValues() {
  return [...$("manual-layers").children].map(row => ({ index: row.querySelector("[data-index]").valueAsNumber,
    thickness: row.querySelector("[data-thickness]").value.trim() }));
}

function restoreManual() {
  const example = state.config.manual;
  const layers = example.layers.map(layer => ({ index: layer.index, thickness: formula(layer.thickness) }));
  const surfaces = [formula(example.front)];
  for (const layer of layers) surfaces.push(`(${surfaces.at(-1)}) + (${layer.thickness})`);
  $("surface-count").value = surfaces.length;
  $("manual-shape").value = "rectangle";
  $("manual-noise").value = example.calibration.noise_std;
  $("manual-seed").value = 0;
  for (const axis of ["x", "y"]) {
    $(`${axis}min`).value = example[axis].min_mm;
    $(`${axis}max`).value = example[axis].max_mm;
    $(`n${axis}`).value = example[axis].points;
  }
  showManual(surfaces.length, surfaces, layers);
}

function manualValues() {
  const axis = name => ({ min_mm: value(`${name}min`), max_mm: value(`${name}max`), points: value(`n${name}`) });
  return {x: axis("x"), y: axis("y"), domain: $("manual-shape").value,
    calibration: {...state.config.manual.calibration, noise_std: value("manual-noise")},
    surfaces: [...$("manual-surfaces").querySelectorAll("textarea")].map(input => ({expression_mm: input.value.trim()})),
    layers: layerValues().map(layer => layer.thickness ? {index: layer.index, thickness: {expression_mm: layer.thickness}} : {index: layer.index})};
}

async function simulateScreen(request, prefix) {
  const simulation = await runJob("simulate", request);
  if (!simulation.files["pantalla.csv"]) throw new Error("La construcción no devolvió el CSV.");
  state.simulation = simulation;
  location.hash = `${prefix}pantalla`;
}

$("cad-input").addEventListener("submit", event => {
  event.preventDefault();
  const file = $("cad-file").files[0];
  if (!file) return;
  const prefix = measurePrefix();
  const noise = {noise_std: value("cad-noise"), seed: value("cad-seed")};
  if (!/\.st(e)?p$/i.test(file.name)) {
    status("simulate-status", "Selecciona un archivo .stp o .step.", {error: true});
    return;
  }
  withJob("simulate-status", `Cargando ${file.name}…`, async () => {
    const uploaded = await post("/api/upload/step", file, false);
    status("simulate-status", "Identificando las capas y generando la pantalla de datos…", {busy: true});
    await simulateScreen({step: uploaded.id, ...noise}, prefix);
  });
});

$("manual-input").addEventListener("submit", event => {
  event.preventDefault();
  const prefix = measurePrefix();
  withJob("simulate-status", "Generando la pantalla de datos…",
    () => simulateScreen({manual: manualValues(), seed: value("manual-seed")}, prefix));
});

async function reconstructScreen(source, sourceType, prefix) {
  status("invert-status", "Reconstruyendo las superficies…", {busy: true});
  const result = await runJob("invert", {source, sourceType});
  const files = result.files;
  const [combined, mesh, quality] = await Promise.all([
    api(files["datos_vidrio.json"]),
    files["surfaces.obj"] ? loadMesh(files["surfaces.obj"]) : null,
    files["calidad.json"] ? api(files["calidad.json"]) : null,
  ]);
  showResult({combined, mesh, quality, files});
  state.result = result;
  location.hash = `${prefix}resultado`;
}

function reconstructGenerated() {
  withJob("invert-status", "Preparando la medición…", () => reconstructScreen(state.simulation.id, "generated", "#/completo/"));
}

$("measurement-file").addEventListener("change", event => {
  const file = event.target.files[0];
  if (!file) return;
  withJob("invert-status", "Cargando la medición…", async () => {
    try {
      if (!/\.csv$/i.test(file.name)) throw new Error("Selecciona el CSV generado en Construcción.");
      const upload = await post("/api/upload/csv", file, false);
      await reconstructScreen(upload.id, "uploaded", "#/");
    } finally { event.target.value = ""; }
  });
});

document.querySelectorAll("[data-method]").forEach(button => button.addEventListener("click", () => {
  const manual = button.dataset.method === "manual";
  $("manual-input").hidden = !manual;
  $("cad-input").hidden = manual;
  for (const choice of document.querySelectorAll("[data-method]")) {
    choice.classList.toggle("active", choice === button);
    choice.setAttribute("aria-pressed", choice === button);
  }
}));
$("manual-example").addEventListener("click", restoreManual);
$("surface-count").addEventListener("change", () => {
  const count = value("surface-count");
  if (Number.isInteger(count) && count >= 2 && count <= 12) showManual(count, [...$("manual-surfaces").querySelectorAll("textarea")].map(input => input.value), layerValues());
});
window.addEventListener("hashchange", navigate);

async function init() {
  navigate();
  try {
    state.config = await api("/api/config");
    restoreManual();
    actionEnabled();
    const sample = state.config.demo.invert.files["surfaces.obj"];
    if (sample) hero.setMesh(await loadMesh(sample));
  } catch (error) {
    status("simulate-status", error.message, { error: true });
    status("invert-status", error.message, { error: true });
  }
}

init();
