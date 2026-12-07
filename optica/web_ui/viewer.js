const palette = ["#8ab5bd", "#7e9eac", "#9ca7b5", "#a9b9c5", "#9fa9a1", "#b3a7a5"];

function parseOBJ(source) {
  const vertices = [];
  const layers = [];
  let layer;
  for (const line of source.split("\n")) {
    const tokens = line.trim().split(/\s+/);
    if (tokens[0] === "o") {
      layer = { faces: [], color: palette[layers.length % palette.length], minZ: Infinity, maxZ: -Infinity };
      layers.push(layer);
    }
    if (tokens[0] === "v") {
      const point = tokens.slice(1, 4).map(Number);
      vertices.push(point);
      if (layer) {
        layer.minZ = Math.min(layer.minZ, point[2]);
        layer.maxZ = Math.max(layer.maxZ, point[2]);
      }
    }
    if (tokens[0] === "f" && layer) {
      const face = tokens.slice(1).map(Number).map(index => index - 1);
      const prior = layer.faces.at(-1);
      if (prior?.length === 3 && face.length === 3 && prior[0] === face[0] && prior[2] === face[1]) {
        prior.push(face[2]);
      } else layer.faces.push(face);
    }
  }
  if (!vertices.length || !layers.some(layer => layer.faces.length)) throw new Error("La malla no contiene caras observadas.");
  const min = [Infinity, Infinity, Infinity], max = [-Infinity, -Infinity, -Infinity];
  for (const point of vertices) point.forEach((value, axis) => {
    min[axis] = Math.min(min[axis], value);
    max[axis] = Math.max(max[axis], value);
  });
  const centerZ = (min[2] + max[2]) / 2;
  const lateralSpan = Math.max(max[0]-min[0], max[1]-min[1]);
  const depth = max[2]-min[2];
  const scale = 2.5 / Math.max(lateralSpan, depth);
  const normalized = vertices.map(point => point.map((value, axis) => (value - (min[axis] + max[axis]) / 2) * scale));
  return { normalized, layers, lateralSpan, minZ: min[2], maxZ: max[2], centerZ, scale };
}

export class SurfaceViewer {
  constructor(canvas) {
    this.canvas = canvas;
    this.ctx = canvas.getContext("2d");
    this.reset();
    new ResizeObserver(() => this.render()).observe(canvas);
    canvas.addEventListener("pointerdown", event => {
      this.pointer = [event.clientX, event.clientY];
      canvas.setPointerCapture(event.pointerId);
    });
    canvas.addEventListener("pointermove", event => {
      if (!this.pointer) return;
      this.yaw += (event.clientX - this.pointer[0]) * .012;
      this.tilt = Math.max(.18, Math.min(1.38, this.tilt + (event.clientY - this.pointer[1]) * .009));
      this.pointer = [event.clientX, event.clientY];
      this.render();
    });
    for (const name of ["pointerup", "pointercancel", "lostpointercapture"]) {
      canvas.addEventListener(name, () => { this.pointer = null; });
    }
    canvas.addEventListener("wheel", event => {
      if (!this.model) return;
      event.preventDefault();
      this.scale(event.deltaY < 0 ? 1.10 : 1 / 1.10);
    }, { passive: false });
    canvas.addEventListener("keydown", event => {
      const keys = { ArrowLeft: [-.13, 0], ArrowRight: [.13, 0], ArrowUp: [0, -.09], ArrowDown: [0, .09] };
      if (event.key in keys) {
        this.yaw += keys[event.key][0];
        this.tilt = Math.max(.18, Math.min(1.38, this.tilt + keys[event.key][1]));
      } else if (event.key === "+" || event.key === "=") this.scale(1.1);
      else if (event.key === "-") this.scale(1 / 1.1);
      else return;
      event.preventDefault();
      this.render();
    });
  }

  reset() {
    this.yaw = -.49;
    this.tilt = .78;
    this.zoom = 1;
    this.render();
  }

  scale(factor) {
    this.zoom = Math.max(.65, Math.min(2.3, this.zoom * factor));
    this.render();
  }

  setMesh(text) {
    this.model = parseOBJ(text);
    this.layer = -1;
    this.autoHeight = false;
    this.separated = false;
    this.reset();
    return this.model.layers.map(layer => layer.color);
  }

  setLayer(index) {
    this.layer = index;
    this.render();
  }

  separate(enabled) {
    this.separated = enabled;
    this.render();
  }

  setAutoHeight(enabled) {
    this.autoHeight = enabled;
    this.render();
  }

  heightScale() {
    const { model } = this;
    if (!model || !this.autoHeight) return 1;
    const { minZ, maxZ } = model.layers[this.layer] ?? model;
    const depth = maxZ - minZ;
    return depth > 0 ? Math.max(1, Math.min(10, .28 * model.lateralSpan / depth)) : 1;
  }

  render() {
    const { canvas, ctx, model } = this;
    const width = canvas.clientWidth, height = canvas.clientHeight;
    if (!width || !height) return;
    const dpr = Math.min(2, window.devicePixelRatio || 1);
    if (canvas.width !== Math.round(width*dpr)) canvas.width = Math.round(width*dpr);
    if (canvas.height !== Math.round(height*dpr)) canvas.height = Math.round(height*dpr);
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    ctx.clearRect(0, 0, width, height);
    if (!model) return;
    const heightScale = this.heightScale();
    const selected = model.layers[this.layer];
    const zOffset = selected && heightScale > 1 ? ((selected.minZ + selected.maxZ) / 2 - model.centerZ) * model.scale : 0;
    const gap = .22 * Math.min(1, 3 / Math.max(1, model.layers.length-1));
    const unit = Math.min(width*.253, height*.33) * this.zoom;
    const c = Math.cos(this.yaw), s = Math.sin(this.yaw), ct = Math.cos(this.tilt), st = Math.sin(this.tilt);
    const project = ([x, y, z]) => {
      const rx = c*x - s*y, ry = s*x + c*y;
      const depth = ry*ct + z*st;
      const perspective = 1 / (1 + depth * .09);
      return [width*.5 + unit*rx*perspective, height*.5 - unit*(ry*st - z*ct)*perspective, depth];
    };
    const path = points => {
      ctx.beginPath();
      points.forEach(([x,y], i) => i ? ctx.lineTo(x,y) : ctx.moveTo(x,y));
    };
    ctx.lineWidth = 1;
    ctx.strokeStyle = "#31586f7a";
    for (let i = -6; i <= 6; i++) {
      const coordinate = i / 4;
      path([project([-1.5, coordinate, .72]), project([1.5, coordinate, .72])]); ctx.stroke();
      path([project([coordinate, -1.5, .72]), project([coordinate, 1.5, .72])]); ctx.stroke();
    }
    const faces = model.layers.flatMap((layer, i) => this.layer >= 0 && i !== this.layer ? [] : layer.faces.map(face => {
      const shift = this.separated ? gap*(i-(model.layers.length-1)/2) : 0;
      const polygon = face.map(index => {
        const [x, y, z] = model.normalized[index];
        return project([x, y, (z - zOffset) * heightScale + shift]);
      });
      return { polygon, color: layer.color, depth: polygon.reduce((sum, point) => sum + point[2], 0) / polygon.length };
    }));
    faces.sort((a, b) => b.depth - a.depth);
    ctx.lineJoin = "round";
    for (const face of faces) {
      path(face.polygon);
      ctx.closePath();
      ctx.fillStyle = `${face.color}${this.layer >= 0 || this.separated ? "8e" : "41"}`;
      ctx.strokeStyle = `${face.color}78`;
      ctx.lineWidth = .7;
      ctx.fill();
      ctx.stroke();
    }
    const origin = project([-1.55, -1.55, .72]);
    const axes = [[[-.98, -1.55, .72], "x", "#80d7fc"], [[-1.55, -.98, .72], "y", "#7de1b4"], [[-1.55, -1.55, .14], "z", "#d9a8ff"]];
    ctx.font = "600 13px 'Segoe UI', sans-serif";
    for (const [tip, label, color] of axes) {
      const point = project(tip);
      path([origin, point]); ctx.strokeStyle = color; ctx.lineWidth = 1.5; ctx.stroke();
      ctx.fillStyle = color; ctx.fillText(label, point[0] + 5, point[1] + 3);
    }
  }
}
