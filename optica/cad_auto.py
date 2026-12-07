"""Detecta un laminado axial a partir de etiquetas STEP y geometría de contacto."""

from collections import Counter
from itertools import product
import re

import numpy as np

from .cad import _check_bandwidth, _read, _scene, axis_intersections, contact_surfaces
from .data import Calibration


CONTACT_MM = .005
GRID_POINTS = 7
GLASS = 1.52
INTERLAYER = 1.50


def _material(name):
    words = set(re.findall(r"[^\W_]+", name.casefold()))
    if words & {"pvb", "eva", "sgp", "ionoplast", "sentryglas"}:
        return "interlámina"
    if words & {"glass", "glas", "vidrio", "verre", "aussenscheibe", "außenscheibe", "innenscheibe"}:
        return "vidrio"
    return None


def _candidate(solids, boxes, labels, normal):
    lateral = [coordinate for coordinate in range(3) if coordinate != normal]
    area = np.prod((boxes[:, 1]-boxes[:, 0])[:, lateral], axis=1)
    if labels.count("vidrio") >= 2 and "interlámina" in labels:
        picked = np.array([i for i, label in enumerate(labels) if label], dtype=int)
        declared = True
    else:
        picked = np.flatnonzero(area >= .82 * area.max())
        declared = False
        if len(picked) != 3:
            return None
    region = boxes[picked][:, :, lateral]
    low, high = region[:, 0].max(axis=0), region[:, 1].min(axis=0)
    if np.any(high <= low) or np.prod(high-low) < .5 * area[picked].max():
        return None
    ray = axis_intersections([solids[i] for i in picked], boxes[picked], normal, 1)
    center = (low+high)/2
    offset = (high-low)*.25
    probes = [center, *(center+offset*vector for vector in product((-1, 0, 1), repeat=2) if any(vector))]
    hits = []
    for position in probes:
        intervals = ray(*position)
        if intervals is None:
            continue
        order = tuple(sorted(range(len(intervals)), key=lambda i: intervals[i][0]))
        z = contact_surfaces([intervals[i] for i in order], CONTACT_MM)
        if z is not None:
            hits.append((order, position, np.diff(z)))
    orders = Counter(item[0] for item in hits)
    if len(orders) != 1 or len(hits) < 3:
        return None
    order = hits[0][0]
    thickness = np.median([item[2] for item in hits], axis=0)
    stack = [int(picked[i]) for i in order]
    if declared:
        material = [labels[i] for i in stack]
        if material[0] != "vidrio" or material[-1] != "vidrio":
            return None
    else:
        if thickness[1] >= .78 * min(thickness[0], thickness[2]):
            return None
        material = ["vidrio", "interlámina", "vidrio"]
    return {"normal": normal, "score": float(np.prod(high-low)*len(hits)), "stack": stack, "order": order,
            "region": (low, high), "positions": [item[1] for item in hits], "materials": material,
            "ray": ray, "declared": declared}


def _window(candidate, indices, calibration, spectral):
    low, high = candidate["region"]
    order = candidate["order"]
    ray = candidate["ray"]

    def heights(x, y):
        intervals = ray(x, y)
        return None if intervals is None else contact_surfaces([intervals[i] for i in order], CONTACT_MM)

    def admissible(points):
        rows = [heights(x, y) for x, y in points]
        if any(row is None for row in rows):
            return False
        z = np.asarray(rows)
        # Acota el frente a los 12 mm de camino óptico del prior público espacial.
        if 2*np.ptp(z[:, 0]) >= 12:
            return False
        try:
            _check_bandwidth(z-z[:, :1].min(), indices, calibration, spectral)
        except ValueError:
            return False
        return True

    for fraction in (.94, .48, .24, .12, .06, .03, .015, .0075, .00375):
        for center in candidate["positions"][:3]:
            delta = (high-low)*fraction/2
            start, stop = center-delta, center+delta
            if np.any(start < low) or np.any(stop > high):
                continue
            corners = product((start[0], stop[0]), (start[1], stop[1]))
            if not admissible(corners):
                continue
            axes = [np.linspace(a, b, GRID_POINTS) for a, b in zip(start, stop)]
            if admissible(product(*axes)):
                return start, stop
    raise ValueError("Detecté las capas, pero no encontré una región compatible con la medición axial automática.")


def auto_cad_scene(path, spectral, *, extended=False):
    """Devuelve la escena axial y un informe de lo detectado y de los índices supuestos."""
    solids, boxes, names = _read(path, identify=True)
    labels = [_material(name) for name in names]
    matches = [candidate for normal in range(3)
               if (candidate := _candidate(solids, boxes, labels, normal)) is not None]
    if not matches:
        raise ValueError("No pude identificar un laminado de vidrio inequívoco. El STEP debe contener las hojas y la interlámina como sólidos separados en contacto.")
    if len({frozenset(candidate["stack"]) for candidate in matches}) > 1:
        raise ValueError("Encontré más de un posible laminado. Usa un STEP que contenga un solo laminado identificado.")
    candidate = max(matches, key=lambda item: item["score"])
    layers = [{"solid": i+1, "name": names[i], "material": material,
               "index": GLASS if material == "vidrio" else INTERLAYER}
              for i, material in zip(candidate["stack"], candidate["materials"])]
    calibration = {"reference_mm": 55, "reference_amplitude": .88}
    indices = [1., *(layer["index"] for layer in layers), 1.]
    if extended:
        low, high = candidate["region"]
        margin = .005*(high-low)
        start, stop = low+margin, high-margin
        points = np.clip(np.ceil((stop-start)/44).astype(int)+1, (13, 19), (21, 31)).tolist()
    else:
        start, stop = _window(candidate, indices, Calibration(**calibration), spectral)
        points = (GRID_POINTS, GRID_POINTS)
    domain = {name: {"min_mm": float(a), "max_mm": float(b), "points": count}
              for name, a, b, count in zip(("x", "y"), start, stop, points)}
    axis = "+" + "XYZ"[candidate["normal"]]
    config = {**domain, "axis": axis, "auto_domain": False, "layers": layers,
              "contact_tolerance_mm": CONTACT_MM, "calibration": calibration}
    scene = _scene(solids, boxes, config, None if extended else spectral)
    x, y, surfaces, mask, _, _ = scene
    X, Y = np.meshgrid(x, y)
    valid = mask(X, Y)
    gaps = np.diff(np.array([surface(X[valid], Y[valid]) for surface in surfaces]), axis=0)
    for layer, thickness in zip(layers, gaps):
        layer["median_thickness_mm"] = float(np.median(thickness))
    return scene, {"detected_by": "etiquetas STEP y contacto" if candidate["declared"] else "geometría y contacto",
                   "axis": axis, "region": domain, "layers": layers, "geometric_points": int(valid.sum()),
                   "indices_source": "nominales de simulación"}
