const $ = id => document.getElementById(id);
const colors = {ok: "#397a70", outside_mask: "#233343", out_of_scan_range: "#8b694b",
  insufficient_peaks: "#7e546a", ambiguous_peaks: "#766392", outside_priors: "#536c99",
  spectral_mismatch: "#a35859", invalid_spectrum: "#9b5838", indices_unidentified: "#746171"};
const decimal = new Intl.NumberFormat("es-MX", {maximumFractionDigits: 3});
const format = value => typeof value !== "number" ? "—" : value && Math.abs(value) < .001 ? value.toExponential(2) : decimal.format(value);
const metricText = {
  status: "El estado indica si se recuperó la columna y, si falta, en qué paso se descartó.",
  residual: "RMSE entre la señal medida y la predicción en las alturas de salida, relativo a la intensidad de referencia. Un residuo bajo indica concordancia espectral, aunque puede haber error geométrico.",
  uncertainty: "Desviación estándar de altura estimada por el modelo y la calibración declarada. Con ruido simulado nulo puede ser muy pequeña. La incertidumbre no incluye el error de interpolación entre muestras.",
};

export class QualityView {
  constructor() {
    $("quality-metric").addEventListener("change", () => this.renderColors());
    $("quality-interface").addEventListener("change", () => this.renderColors());
  }

  load(data, csv) {
    this.data = data;
    const map = $("quality-map");
    map.replaceChildren();
    this.cells = Array.from(data.y_mm, () => []);
    map.style.setProperty("--columns", data.x_mm.length);
    const xSpan = data.x_mm.at(-1)-data.x_mm[0];
    const ySpan = data.y_mm.at(-1)-data.y_mm[0];
    map.style.setProperty("--ratio", Math.max(.45, Math.min(2.8, xSpan && ySpan ? xSpan/ySpan : data.x_mm.length/data.y_mm.length)));
    $("quality-x-min").textContent = format(data.x_mm[0]);
    $("quality-x-max").textContent = format(data.x_mm.at(-1));
    $("quality-interface").replaceChildren(...data.height_std_mm.map((_, j) => new Option(`Interfaz ${j}`, j)));
    $("quality-csv").hidden = !csv;
    if (csv) $("quality-csv").href = csv;
    $("quality-metric").value = "status";
    const fragment = document.createDocumentFragment();
    for (let row = data.y_mm.length-1; row >= 0; row--) {
      for (let col = 0; col < data.x_mm.length; col++) {
        const cell = document.createElement("button");
        cell.type = "button";
        cell.tabIndex = -1;
        cell.title = `x ${format(data.x_mm[col])}, y ${format(data.y_mm[row])} mm · ${data.states[data.status[row][col]] || data.status[row][col]}`;
        cell.setAttribute("aria-label", cell.title);
        cell.addEventListener("click", () => this.select(row, col));
        cell.addEventListener("keydown", event => {
          const step = {ArrowUp: [1,0], ArrowDown: [-1,0], ArrowLeft: [0,-1], ArrowRight: [0,1]}[event.key];
          if (!step) return;
          event.preventDefault();
          const r = Math.max(0, Math.min(data.y_mm.length-1, row+step[0]));
          const c = Math.max(0, Math.min(data.x_mm.length-1, col+step[1]));
          this.select(r, c);
          this.cells[r][c].focus({preventScroll: true});
        });
        this.cells[row][col] = cell;
        fragment.append(cell);
      }
    }
    map.append(fragment);
    const midRow = Math.floor(data.y_mm.length/2), midCol = Math.floor(data.x_mm.length/2);
    const initialRow = data.status[midRow][midCol] === "ok" ? midRow : data.status.findIndex(row => row.includes("ok"));
    const row = initialRow < 0 ? midRow : initialRow;
    const col = initialRow === midRow && data.status[midRow][midCol] === "ok" ? midCol : Math.max(0, data.status[row].indexOf("ok"));
    this.selected = null;
    this.select(row, col);
    this.renderColors();
  }

  select(row, col) {
    if (this.selected) {
      const old = this.cells[this.selected[0]][this.selected[1]];
      old.removeAttribute("aria-current");
      old.tabIndex = -1;
    }
    this.selected = [row, col];
    const cell = this.cells[row][col];
    cell.tabIndex = 0;
    cell.setAttribute("aria-current", "true");
    this.details();
  }

  details() {
    if (!this.selected) return;
    const [row, col] = this.selected;
    const data = this.data, j = Number($("quality-interface").value);
    const code = data.status[row][col];
    const raw = data.spectral_rmse_relative[row][col], adjusted = data.spectral_check_rmse_relative[row][col];
    $("quality-coordinate").textContent = `x ${format(data.x_mm[col])} mm · y ${format(data.y_mm[row])} mm`;
    const entries = [["Estado", data.states[code] || code], ["Residuo espectral bruto", raw === null ? "—" : `${format(raw*100)} %`],
      [`Incertidumbre axial · interfaz ${j}`, data.height_std_mm[j][row][col] === null ? "—" : `${format(data.height_std_mm[j][row][col])} mm`]];
    if (adjusted !== null && raw !== null && adjusted < raw) entries.splice(2, 0, ["Residuo tras comprobar consistencia", `${format(adjusted*100)} %`]);
    if (data.geometric_alert[row][col]) entries.push(["Alerta", "Desviación local por encima del umbral configurado"]);
    $("quality-point").replaceChildren(...entries.flatMap(([label, value]) => {
      const term = document.createElement("dt"), definition = document.createElement("dd");
      term.textContent = label;
      definition.textContent = value;
      return [term, definition];
    }));
  }

  renderColors() {
    const data = this.data;
    if (!data) return;
    const metric = $("quality-metric").value, layer = Number($("quality-interface").value);
    $("quality-interface-label").hidden = metric !== "uncertainty";
    $("quality-note").textContent = metricText[metric];
    const grid = metric === "uncertainty" ? data.height_std_mm[layer] : data.spectral_rmse_relative;
    const finite = grid.flat().filter(value => value !== null);
    const maximum = finite.length ? Math.max(...finite) : null;
    const legend = $("quality-legend");
    legend.replaceChildren();
    if (metric === "status") {
      for (const [code, count] of Object.entries(data.counts)) {
        const item = document.createElement("span"), dot = document.createElement("i");
        dot.style.backgroundColor = colors[code] || "#566473";
        item.append(dot, `${data.states[code] || code} · ${count}`);
        legend.append(item);
      }
    } else if (maximum === null) legend.textContent = "Sin valores disponibles para este indicador.";
    else {
      const bar = document.createElement("i"), factor = metric === "residual" ? 100 : 1;
      const unit = metric === "residual" ? "%" : "mm";
      bar.className = "quality-gradient";
      legend.append("0", bar, `${format(maximum*factor)} ${unit}`);
      const stats = metric === "residual" ? data.statistics.spectral_rmse_relative : data.statistics.height_std_mm[layer];
      if (stats) {
        const reference = document.createElement("span");
        reference.textContent = `Percentil 95 en puntos reconstruidos · ${format(stats.p95*factor)} ${unit}`;
        legend.append(reference);
      }
    }
    for (const [row, cells] of this.cells.entries()) {
      for (const [col, cell] of cells.entries()) {
        const code = data.status[row][col];
        const value = grid[row][col];
        const fraction = maximum > 0 && value !== null ? 100*value/maximum : 0;
        const background = metric === "status" ? colors[code] || "#566473" :
          value === null ? colors.outside_mask : `color-mix(in srgb, #e6a25e ${fraction}%, #27596b)`;
        cell.style.backgroundColor = background;
      }
    }
    $("quality-summary").textContent = `${data.reconstructed_pixels} de ${data.observed_pixels} mediciones reconstruidas · ${data.triangles_per_interface} caras por interfaz`;
    this.details();
  }
}
