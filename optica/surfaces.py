"""Representación evaluable de alturas y espesores axiales positivos."""

import h5py
import numpy as np
from numpy.polynomial.polynomial import polyval2d, polyvander2d

from .data import RECONSTRUCTION, save_json


CORNERS = ((0, 0), (0, 1), (1, 1), (1, 0))


def _cell_triangles(valid, row, col):
    points = [(row+dy, col+dx) for dy, dx in CORNERS if valid[row+dy, col+dx]]
    if len(points) == 4:
        a, b, c, d = points
        return [(a, b, c), (a, c, d)]
    if len(points) == 3:
        return [tuple(points)]
    return []


def mesh_faces(valid):
    return [face for row, col in np.ndindex(valid.shape[0]-1, valid.shape[1]-1)
            for face in _cell_triangles(valid, row, col)]


def _fit(values, u, v, held_out):
    errors = []
    models = []
    for degree in range(6):
        powers = [(i, j) for i in range(degree+1) for j in range(degree+1-i)]
        cols = [i*(degree+1)+j for i, j in powers]
        design = polyvander2d(u, v, [degree, degree])[:, cols]
        train = ~held_out
        coefficients, _, rank, _ = np.linalg.lstsq(design[train], values[train], rcond=None)
        if rank < len(cols):
            break
        errors.append(float(np.sqrt(np.mean((design[held_out] @ coefficients - values[held_out])**2))))
        models.append((degree, cols, design))
    best = int(np.argmin(errors))
    degree, cols, design = models[best]
    dense = np.zeros((degree+1, degree+1))
    dense.ravel()[cols] = np.linalg.lstsq(design, values, rcond=None)[0]
    return {"degree": degree, "coefficients": dense.tolist(), "validation_rmse_model_space": errors[best]}


def export_surfaces(reconstruction, output):
    """Exporta un polinomio por frente/log-espesor y OBJ de la cuadrícula observada."""
    with h5py.File(reconstruction, "r") as file:
        if file.attrs.get("schema") != RECONSTRUCTION:
            raise ValueError("Se requiere una reconstrucción óptica v1")
        x, y, Z, valid = [file[name][:] for name in ("x_mm", "y_mm", "Z_mm", "valid")]
    faces = mesh_faces(valid)
    if not faces:
        return False
    _write_mesh(output / "surfaces.obj", x, y, Z, faces)
    cells = valid[:-1, :-1] & valid[:-1, 1:] & valid[1:, :-1] & valid[1:, 1:]
    if not cells.any():
        return True
    midpoint = np.array([x[0]+x[-1], y[0]+y[-1]]) / 2
    scale = np.array([x[-1]-x[0], y[-1]-y[0]]) / 2
    iy, ix = np.where(valid)
    reserved = (ix+2*iy) % 5 == 0
    if not reserved.any() or reserved.all():
        reserved = np.arange(len(iy)) % 5 == 0
    u, v = (x[ix]-midpoint[0])/scale[0], (y[iy]-midpoint[1])/scale[1]
    values = np.vstack((Z[0, iy, ix], np.log(np.diff(Z[:, iy, ix], axis=0))))
    fields = [_fit(field, u, v, reserved) for field in values]
    save_json(output / "surface_functions.json", {"type": "front_and_log_gap_polynomial_v1", "distance_unit": "mm",
                                                  "center_mm": midpoint.tolist(), "scale_mm": scale.tolist(),
                                                  "x_mm": x.tolist(), "y_mm": y.tolist(), "cell_mask": cells.tolist(),
                                                  "fields": fields})
    return True


def evaluate(model, x, y):
    """Evalúa z_j sobre celdas observadas; devuelve NaN fuera del dominio exportado."""
    if model["type"] != "front_and_log_gap_polynomial_v1" or model["distance_unit"] != "mm":
        raise ValueError("Representación o unidades desconocidas")
    x, y = np.broadcast_arrays(np.asarray(x, float), np.asarray(y, float))
    grid_x, grid_y = np.asarray(model["x_mm"]), np.asarray(model["y_mm"])
    ix = np.clip(np.searchsorted(grid_x, x, side="right")-1, 0, len(grid_x)-2)
    iy = np.clip(np.searchsorted(grid_y, y, side="right")-1, 0, len(grid_y)-2)
    cells = np.asarray(model["cell_mask"], bool)
    # En un borde compartido basta una de las celdas incidentes válidas.
    left = ix - ((ix > 0) & (x == grid_x[ix]))
    below = iy - ((iy > 0) & (y == grid_y[iy]))
    supported = cells[iy, ix] | cells[below, ix] | cells[iy, left] | cells[below, left]
    inside = supported & (x >= grid_x[0]) & (x <= grid_x[-1]) & (y >= grid_y[0]) & (y <= grid_y[-1])
    cx, cy = model["center_mm"]
    sx, sy = model["scale_mm"]
    u, v = (x[inside]-cx)/sx, (y[inside]-cy)/sy
    fields = np.array([polyval2d(u, v, f["coefficients"]) for f in model["fields"]])
    heights = np.full((len(fields), *x.shape), np.nan)
    heights[:, inside] = np.cumsum(np.vstack((fields[0], np.exp(fields[1:]))), axis=0)
    return heights


def evaluate_mesh(x, y, heights, valid, sample_x, sample_y):
    """Evalúa las mismas caras lineales del OBJ en puntos de validación independientes."""
    sx, sy = np.broadcast_arrays(np.asarray(sample_x, float), np.asarray(sample_y, float))
    result = np.full((len(heights), sx.size), np.nan)
    if len(x) < 2 or len(y) < 2:
        return result.reshape((len(heights), *sx.shape))
    for i, (u, v) in enumerate(zip(sx.flat, sy.flat)):
        if not (x[0] <= u <= x[-1] and y[0] <= v <= y[-1]):
            continue
        col = int(np.clip(np.searchsorted(x, u, side="right")-1, 0, len(x)-2))
        row = int(np.clip(np.searchsorted(y, v, side="right")-1, 0, len(y)-2))
        cols = (col-1, col) if col > 0 and x[col] == u else (col,)
        rows = (row-1, row) if row > 0 and y[row] == v else (row,)
        for face in [face for r in rows for c in cols for face in _cell_triangles(valid, r, c)]:
            rr, cc = np.asarray(face).T
            a, b, c = np.column_stack((x[cc], y[rr]))
            w1, w2 = np.linalg.solve(np.column_stack((b-a, c-a)), [u-a[0], v-a[1]])
            weights = np.array([1-w1-w2, w1, w2])
            if np.min(weights) >= -1e-12:
                result[:, i] = heights[:, rr, cc] @ weights
                break
    return result.reshape((len(heights), *sx.shape))


def _write_mesh(path, x, y, heights, faces):
    points = sorted({point for face in faces for point in face})
    indices = {point: j+1 for j, point in enumerate(points)}
    with path.open("x", encoding="ascii") as stream:
        stream.write("# mm; interfaces abiertas, no son solidos CAD\n")
        for surface, z in enumerate(heights):
            stream.write(f"o interfaz_{surface}\n")
            for row, col in points:
                stream.write(f"v {x[col]:.12g} {y[row]:.12g} {z[row, col]:.12g}\n")
            offset = surface * len(points)
            for face in faces:
                a, b, c = (indices[point]+offset for point in face)
                stream.write(f"f {a} {b} {c}\n")
