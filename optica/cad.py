"""Importación STEP para muestrear laminados como pilas axiales contiguas."""

from functools import lru_cache
from pathlib import Path
import sys

import numpy as np

from .data import Calibration
from .manual import _grid


def _ensure_kernel():
    local = Path(__file__).resolve().parents[1] / ".cad-deps"
    if local.is_dir() and str(local) not in sys.path:
        sys.path.insert(0, str(local))
    try:
        import OCP.STEPControl
    except ImportError as error:
        raise ValueError("Para abrir STEP instala el lector CAD con python -m pip install -r requirements-cad.txt") from error


def _read(path, identify=False):
    _ensure_kernel()
    from OCP.Bnd import Bnd_Box
    from OCP.BRepBndLib import BRepBndLib
    from OCP.IFSelect import IFSelect_RetDone
    from OCP.STEPControl import STEPControl_Reader
    from OCP.TopAbs import TopAbs_SOLID
    from OCP.TopExp import TopExp
    from OCP.TopTools import TopTools_IndexedMapOfShape

    if identify:
        from OCP.STEPCAFControl import STEPCAFControl_Reader
        from OCP.TCollection import TCollection_ExtendedString
        from OCP.TDocStd import TDocStd_Document

        importer = STEPCAFControl_Reader()
        importer.SetColorMode(False)
        importer.SetLayerMode(False)
        importer.SetPropsMode(False)
        importer.SetNameMode(True)
        document = TDocStd_Document(TCollection_ExtendedString("MDTV-XCAF"))
        reader = importer.ChangeReader()
    else:
        reader = importer = STEPControl_Reader()
    if importer.ReadFile(str(path)) != IFSelect_RetDone:
        raise ValueError("El archivo no es un STEP que Open CASCADE pueda leer.")
    reader.SetSystemLengthUnit(1.)
    if not (importer.Transfer(document) if identify else reader.TransferRoots()):
        raise ValueError("El STEP no contiene geometría transferible.")
    indexed = TopTools_IndexedMapOfShape()
    TopExp.MapShapes_s(reader.OneShape(), TopAbs_SOLID, indexed)
    solids, envelopes = [], []
    for index in range(1, indexed.Extent()+1):
        solid = indexed.FindKey(index)
        box = Bnd_Box()
        BRepBndLib.AddOptimal_s(solid, box, False, False)
        if box.IsVoid() or box.IsOpen():
            raise ValueError(f"El sólido {index} tiene un dominio CAD abierto o vacío.")
        solids.append(solid)
        envelopes.append(np.asarray(box.Get()).reshape(2, 3))
    if not solids:
        raise ValueError("El STEP debe contener sólidos cerrados. Usa un sólido por cada capa del laminado.")
    names = _solid_names(document, solids) if identify else [""] * len(solids)
    return solids, np.asarray(envelopes), names


def _solid_names(document, solids):
    from OCP.TDataStd import TDataStd_Name
    from OCP.TDF import TDF_ChildIterator
    from OCP.TopAbs import TopAbs_SOLID
    from OCP.TopExp import TopExp
    from OCP.TopTools import TopTools_IndexedMapOfShape
    from OCP.XCAFDoc import XCAFDoc_ShapeTool

    names = [[] for _ in solids]
    labels = TDF_ChildIterator(document.Main(), True)
    while labels.More():
        label, name = labels.Value(), TDataStd_Name()
        labels.Next()
        if not label.FindAttribute(TDataStd_Name.GetID_s(), name):
            continue
        shape = XCAFDoc_ShapeTool.GetShape_s(label)
        if shape.IsNull():
            continue
        parts = TopTools_IndexedMapOfShape()
        TopExp.MapShapes_s(shape, TopAbs_SOLID, parts)
        if parts.Extent() != 1:
            continue
        text = name.Get().ToExtString().strip()
        for index, solid in enumerate(solids):
            if text and text not in names[index] and parts.FindKey(1).IsPartner(solid):
                names[index].append(text)
    return [" | ".join(values) for values in names]


def inspect_step(path):
    """Enumera las cajas envolventes de los sólidos en coordenadas STEP (mm)."""
    _, envelopes, _ = _read(path)
    return [{"id": i, "min_mm": envelope[0].tolist(), "max_mm": envelope[1].tolist()}
            for i, envelope in enumerate(envelopes, start=1)]


def cad_scene(path, config, spectral=None):
    solids, envelopes, _ = _read(path)
    return _scene(solids, envelopes, config, spectral)


def axis_intersections(solids, boxes, normal, sign):
    """Return the ordered ray intervals, one per solid on a coordinate axis."""
    from OCP.IntCurvesFace import IntCurvesFace_ShapeIntersector
    from OCP.gp import gp_Dir, gp_Lin, gp_Pnt

    lateral = [i for i in range(3) if i != normal]
    origin = boxes[:, 0, normal].min() if sign == 1 else boxes[:, 1, normal].max()
    extent = np.ptp(boxes[:, :, normal])
    direction = np.zeros(3)
    direction[normal] = sign
    ray_dir = gp_Dir(*map(float, direction))
    intersectors = []
    for solid in solids:
        intersector = IntCurvesFace_ShapeIntersector()
        intersector.Load(solid, 1e-7)
        intersectors.append(intersector)

    @lru_cache(maxsize=262_144)
    def intersections(u, v):
        p = [0., 0., 0.]
        p[normal] = float(origin)
        p[lateral[0]], p[lateral[1]] = float(u), float(v)
        line = gp_Lin(gp_Pnt(*p), ray_dir)
        intervals = []
        for intersector in intersectors:
            intersector.Perform(line, -.01, float(extent+.01))
            if not intersector.IsDone():
                return None
            knots = sorted(intersector.WParameter(i) for i in range(1, intersector.NbPnt()+1))
            unique = [item for i, item in enumerate(knots) if i == 0 or item-knots[i-1] > 1e-6]
            if len(unique) != 2:
                return None
            intervals.append(unique)
        return intervals

    return intersections


def contact_surfaces(intervals, tolerance):
    if intervals is None or any(abs(a[1]-b[0]) > tolerance for a, b in zip(intervals, intervals[1:])):
        return None
    z = [intervals[0][0], *((a[1]+b[0])/2 for a, b in zip(intervals, intervals[1:])), intervals[-1][1]]
    if np.any(np.diff(z) <= 1e-6):
        return None
    return tuple(z)


def _scene(solids, envelopes, config, spectral):
    layers = config["layers"]
    ids = [layer["solid"] for layer in layers]
    if not ids or len(set(ids)) != len(ids) or any(type(i) is not int or not 1 <= i <= len(solids) for i in ids):
        raise ValueError("Selecciona números de sólido distintos del STEP, uno por cada capa, en orden de incidencia.")
    axis_name = config.get("axis", "+Z")
    if axis_name not in {"+X", "-X", "+Y", "-Y", "+Z", "-Z"}:
        raise ValueError("Selecciona el eje de incidencia del STEP.")
    normal = "XYZ".index(axis_name[1])
    sign = 1 if axis_name[0] == "+" else -1
    lateral = [i for i in range(3) if i != normal]
    boxes = envelopes[np.asarray(ids)-1]
    spans = np.stack((boxes[:, 0].max(axis=0), boxes[:, 1].min(axis=0)))[:, lateral]
    if np.any(spans[1] <= spans[0]):
        raise ValueError("Los sólidos seleccionados no comparten un dominio proyectado en ese eje.")
    axes = []
    for name, (lower, upper) in zip(("x", "y"), spans.T):
        spec = config[name]
        if config.get("auto_domain", True):
            spec = {**spec, "min_mm": float(lower), "max_mm": float(upper)}
            if spec["points"] == 1:
                spec["min_mm"] = spec["max_mm"] = float((lower+upper)/2)
        axes.append(_grid(spec, name))
    contact_tol = float(config.get("contact_tolerance_mm", .005))
    offset = float(config.get("z_offset_mm", 0.))
    if not 0 < contact_tol <= .05 or not np.isfinite(offset):
        raise ValueError("Usa una tolerancia de contacto de 0 a 0.05 mm y un origen axial finito.")
    intersections = axis_intersections([solids[i-1] for i in ids], boxes, normal, sign)

    def ray(u, v):
        return contact_surfaces(intersections(u, v), contact_tol)

    def domain(u, v):
        paired = zip(u.flat, v.flat)
        return np.fromiter((ray(a, b) is not None for a, b in paired), bool, count=u.size).reshape(u.shape)

    def height(j):
        return lambda u, v: np.fromiter((ray(a, b)[j]-datum+offset for a, b in zip(u.flat, v.flat)), float, count=u.size).reshape(u.shape)

    U, V = np.meshgrid(*axes)
    valid = domain(U, V)
    if not valid.any():
        raise ValueError("Ninguna columna atraviesa los sólidos como una pila contigua. Revisa eje, orden y dominio.")
    sampled = np.asarray([ray(a, b) for a, b in zip(U[valid], V[valid])])
    datum = sampled[:, 0].min()
    indices = [1., *(float(layer["index"]) for layer in layers), 1.]
    calibration = Calibration(**config["calibration"])
    if spectral is not None:
        _check_bandwidth(sampled - datum + offset, indices, calibration, spectral)
    return *axes, [height(j) for j in range(len(layers)+1)], domain, indices, calibration


def _check_bandwidth(heights, indices, calibration, spectral):
    short, long, samples = (spectral[key] for key in ("lambda_min_nm", "lambda_max_nm", "samples"))
    if not 0 < short < long < np.inf or samples < 64:
        raise ValueError("Revisa el rango de longitudes de onda y el número de muestras.")
    bandwidth = 2e6*np.pi*(1/short-1/long)
    resolution = 2*np.pi/bandwidth
    nyquist = np.pi*(samples-1)/bandwidth
    front = 2*heights[:, 0]
    gap = (2*np.diff(heights, axis=1)) @ np.asarray(indices[1:-1])
    minimum_ref = float(np.max(front+gap) + np.max(gap) + 2*resolution)
    maximum_ref = float(nyquist + front.min() - 2*resolution)
    if not minimum_ref < calibration.reference_mm < maximum_ref:
        if minimum_ref >= maximum_ref:
            raise ValueError("La región CAD requiere más muestras espectrales o un dominio menor para separar la señal.")
        raise ValueError(f"Para esa región CAD usa una referencia entre {minimum_ref:.2f} y {maximum_ref:.2f} mm, o reduce el dominio.")
