import { SurfaceViewer } from "/viewer.js";
import { QualityView } from "/quality.js";

const $ = id => document.getElementById(id);
const viewer = new SurfaceViewer($("mesh"));
const qualityViewer = new QualityView();
let current;

export function redrawResult() {
  requestAnimationFrame(() => viewer.render());
}

const num = new Intl.NumberFormat("es-MX", { maximumFractionDigits: 6 });
export const format = value => typeof value === "number" ? num.format(value) : "—";
export const range = values => values?.length === 2 ? values.map(format).join(" a ") : "—";

export function formula(field, rounded = false) {
  if (field.expression_mm !== undefined) return field.expression_mm;
  const terms = [];
  field.polynomial_mm.forEach((row, i) => row.forEach((coefficient, j) => {
    if (!coefficient) return;
    const powers = [];
    if (i) powers.push(i === 1 ? "u" : `u**${i}`);
    if (j) powers.push(j === 1 ? "v" : `v**${j}`);
    terms.push([rounded ? Number(coefficient.toPrecision(5)) : coefficient, ...powers].join("*"));
  }));
  for (const harmonic of field.harmonics || []) {
    terms.push(`${harmonic.amplitude_mm}*sin(${harmonic.u_rad}*u + ${harmonic.v_rad}*v + ${harmonic.phase_rad || 0})`);
  }
  return terms.join(" + ").replaceAll("+ -", "- ") || "0";
}

export function addRow(parent, cells, formulaColumn = -1) {
  const row = document.createElement("tr");
  for (const [j, text] of cells.entries()) {
    const cell = document.createElement(j === 0 ? "th" : "td");
    if (j === 0) cell.scope = "row";
    if (j === formulaColumn) cell.className = "function-cell";
    cell.textContent = text;
    row.append(cell);
  }
  parent.append(row);
}

function setView(view) {
  const interactiveQuality = view === "quality" && current.files["calidad.json"];
  const file = { quality: interactiveQuality ? null : "quality.png", spectrum: "spectral_fit.png" }[view];
  const meshVisible = view === "mesh" && current.meshVisible;
  $("mesh-controls").hidden = !meshVisible;
  $("quality-panel").hidden = !interactiveQuality;
  $("viewport").hidden = Boolean(interactiveQuality);
  $("mesh").hidden = !meshVisible;
  $("reset-view").hidden = !meshVisible;
  $("view-hint").hidden = !meshVisible;
  $("plot").hidden = !file;
  $("empty-view").hidden = meshVisible || Boolean(file);
  if (file) {
    $("plot").src = current.files[file];
    $("plot").alt = view === "quality" ? "Estado de los píxeles e incertidumbre de altura" : "Ajuste espectral y residuo";
  }
  for (const button of document.querySelectorAll("[data-view]")) {
    const selected = button.dataset.view === view;
    button.classList.toggle("active", selected);
    button.setAttribute("aria-pressed", selected);
  }
  $("legend").hidden = !meshVisible;
  if (meshVisible) requestAnimationFrame(() => viewer.render());
}

function fillData(summary, model) {
  const domain = summary.measured_domain_mm;
  $("observed-domain").textContent = domain ? `${summary.surface_count} superficies · x de ${range(domain.x_mm)} mm · y de ${range(domain.y_mm)} mm` : "Sin dominio reconstruido.";
  $("function-coordinates").textContent = model ? `Polinomios ajustados en u = (x − ${format(model.center_mm[0])}) / ${format(model.scale_mm[0])} y v = (y − ${format(model.center_mm[1])}) / ${format(model.scale_mm[1])}. El JSON conserva los coeficientes completos.` : "Sin funciones estimadas para estas mediciones.";
  $("surface-results").replaceChildren();
  $("layer-results").replaceChildren();
  for (let j = 0; j < summary.surface_count; j++) {
    const stats = summary.interfaces[j];
    const polynomial = model?.fields[j] ? formula({ polynomial_mm: model.fields[j].coefficients }, true) : null;
    const equation = polynomial === null ? "No determinada" : j === 0 ? `z0 = ${polynomial}` : `z${j} = z${j-1} + exp(${polynomial})`;
    addRow($("surface-results"), [`Superficie ${j}`, equation, format(stats?.mean_mm), range(stats && [stats.min_mm, stats.max_mm])], 1);
  }
  for (let j = 0; j < summary.layer_count; j++) {
    const stats = summary.axial_thickness[j];
    addRow($("layer-results"), [`Capa ${j+1}`, format(stats?.mean_mm), range(stats && [stats.min_mm, stats.max_mm]), format(summary.indices_by_medium[j+1])]);
  }
}

function updateScaleLabel() {
  const scale = viewer.heightScale();
  const label = scale > 1 ? `Altura visual ×${scale.toLocaleString("es-MX", {maximumFractionDigits: 2})}` : "Escala geométrica uniforme";
  $("view-scale").textContent = $("separate-interfaces").checked ? `${label} · Capas separadas en pantalla` : label;
}

export function showResult({combined, mesh, quality, files}) {
  const { parameters: summary, surface_functions: model } = combined;
  current = {files, meshVisible: Boolean(mesh)};
  if (quality) qualityViewer.load(quality, files["mapa_calidad.csv"]);
  $("result-status").textContent = summary.reconstructed_pixels ? `${summary.reconstructed_pixels} de ${summary.observed_pixels} puntos de medición reconstruidos` : "La señal no permitió recuperar alturas. Consulta Calidad para ver los estados.";
  $("legend").replaceChildren();
  if (mesh) {
    const colors = viewer.setMesh(mesh);
    $("view-interface").replaceChildren(new Option("Todas las interfaces", "-1"), ...colors.map((_, j) => new Option(`Interfaz ${j}`, j)));
    $("separate-interfaces").checked = false;
    $("separate-interfaces").disabled = false;
    $("auto-height").checked = true;
    viewer.setAutoHeight(true);
    updateScaleLabel();
    colors.forEach((color, j) => {
      const item = document.createElement("span"), swatch = document.createElement("i");
      swatch.style.setProperty("--swatch", color);
      item.append(swatch, `Interfaz ${j}`);
      $("legend").append(item);
    });
  }
  document.querySelector('[data-view="quality"]').disabled = !files["calidad.json"] && !files["quality.png"];
  document.querySelector('[data-view="spectrum"]').disabled = !files["spectral_fit.png"];
  document.querySelector('[data-view="mesh"]').disabled = !current.meshVisible;
  $("glass-download").href = files["datos_vidrio.json"];
  const portable = $("portable-download");
  if (portable) {
    portable.hidden = !files["resultado.html"];
    if (files["resultado.html"]) portable.href = files["resultado.html"];
  }
  $("result-downloads").replaceChildren();
  for (const [name, label] of [["surface_functions.json", "Funciones JSON"], ["surfaces.obj", "Malla OBJ"],
    ["mapa_calidad.csv", "Calidad CSV"], ["calidad.json", "Calidad JSON"], ["reconstruction.h5", "Reconstrucción HDF5"], ["diagnostics.json", "Diagnóstico"]]) {
    if (!files[name]) continue;
    const link = document.createElement("a");
    link.href = files[name];
    link.download = name;
    link.textContent = label;
    $("result-downloads").append(link);
  }
  fillData(summary, model);
  setView(current.meshVisible || (!files["calidad.json"] && !files["quality.png"]) ? "mesh" : "quality");
}

$("reset-view").addEventListener("click", () => viewer.reset());
$("auto-height").addEventListener("change", () => {
  viewer.setAutoHeight($("auto-height").checked);
  updateScaleLabel();
});
$("view-interface").addEventListener("change", () => {
  const index = Number($("view-interface").value);
  viewer.setLayer(index);
  if (index >= 0) $("separate-interfaces").checked = false;
  $("separate-interfaces").disabled = index >= 0;
  $("separate-interfaces").dispatchEvent(new Event("change"));
  [...$("legend").children].forEach((item, j) => { item.hidden = index >= 0 && index !== j; });
});
$("separate-interfaces").addEventListener("change", () => {
  viewer.separate($("separate-interfaces").checked);
  updateScaleLabel();
});
document.querySelectorAll("[data-view]").forEach(button => button.addEventListener("click", () => setView(button.dataset.view)));
