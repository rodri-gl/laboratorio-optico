"""Pantalla de intercambio CSV larga con metadatos públicos en JSON adjunto."""

from contextlib import contextmanager
from dataclasses import asdict
import csv
from itertools import chain, groupby
import json
from math import isfinite
from pathlib import Path
from tempfile import TemporaryDirectory

import h5py
import numpy as np

from .data import Calibration, Measurement, axis, initialize_measurement, load_json, save_json


FORMAT = "optica.screen.csv.v1"
HEADER = ["iy", "ix", "ik", "intensidad_interferometrica"]
PORTABLE = ["registro", *HEADER]


def export_csv(measurement, path, portable=False):
    """Escribe una fila por muestra observable. Las muestras inválidas quedan vacías."""
    metadata_path = path.with_suffix(".json")
    if path.exists() or metadata_path.exists():
        raise FileExistsError(f"La pantalla ya existe en {path.parent}")
    with h5py.File(measurement, "r") as file:
        source = Measurement(file)
        metadata = {"schema": FORMAT, "calibration": asdict(source.cal), "x_mm": source.x.tolist(),
                    "y_mm": source.y.tolist(), "k_rad_mm": source.original_k.tolist(), "valid": source.valid.tolist()}
        if source.scan_profile is not None:
            metadata.update(scan_profile=source.scan_profile, layer_count=source.layer_count,
                            reference_offset_mm=source.offset_mm.tolist(), geometry_mask=source.geometry_mask.tolist())
        with path.open("x", encoding="utf-8", newline="") as stream:
            writer = csv.writer(stream)
            writer.writerow(PORTABLE if portable else HEADER)
            if portable:
                packed = json.dumps(metadata, separators=(",", ":"), allow_nan=False)
                for start in range(0, len(packed), 16000):
                    writer.writerow(("metadatos", "", "", start//16000, packed[start:start+16000]))
            prefix = ("I",) if portable else ()
            for iy, ix in np.argwhere(source.valid):
                values = source.I[iy, ix]
                writer.writerows((*prefix, iy, ix, ik, format(float(value), ".9g") if np.isfinite(value) else "")
                                 for ik, value in enumerate(values))
        if not portable:
            save_json(metadata_path, metadata)


def _rows(reader):
    previous = (-1, -1, -1)
    for number, row in enumerate(reader, 2):
        try:
            if len(row) != len(HEADER):
                raise ValueError("cantidad de columnas incorrecta")
            position = tuple(map(int, row[:3]))
            if min(position) < 0 or position <= previous:
                raise ValueError("índices negativos, duplicados o fuera de orden")
            previous = position
        except ValueError as error:
            raise ValueError(f"CSV, línea {number}: {error}") from error
        try:
            value = float(row[3])
        except ValueError:
            value = np.nan
        yield position[:2], position[2], value


def _metadata(reader, path):
    header = next(reader, None)
    if header == PORTABLE:
        fragments = []
        for row in reader:
            if len(row) != len(PORTABLE):
                raise ValueError("Columna ausente en el CSV autocontenido.")
            if row[0] != "metadatos":
                break
            if row[3] != str(len(fragments)):
                raise ValueError("Metadatos CSV fuera de orden.")
            fragments.append(row[4])
        else:
            row = None
        samples = chain([row] if row else (), reader)

        def intensity_rows():
            for sample in samples:
                if not sample or sample[0] != "I":
                    raise ValueError("Registro inesperado en el CSV autocontenido.")
                yield sample[1:]

        return json.loads("".join(fragments)), intensity_rows()
    if header != HEADER:
        raise ValueError("Se requiere un CSV del instrumento con ejes y calibración pública.")
    sidecar = path.with_suffix(".json")
    if not sidecar.is_file():
        raise ValueError(f"Falta el JSON de calibración y ejes: {sidecar.name}")
    return load_json(sidecar), reader


def import_csv(path, target):
    """Traduce la pantalla a HDF5 conservando valores ausentes como NaN locales."""
    with path.open(encoding="utf-8-sig", newline="") as stream:
        metadata, rows = _metadata(csv.reader(stream), path)
        _write_import(target, metadata, rows)


def _write_import(target, metadata, rows):
    if metadata.get("schema") != FORMAT:
        raise ValueError("Se requiere la pantalla espacial CSV v1 con su JSON adjunto")
    x, y, k = [axis(metadata[key], key, count) for key, count in [("x_mm", 1), ("y_mm", 1), ("k_rad_mm", 64)]]
    valid = np.asarray(metadata["valid"])
    if valid.shape != (len(y), len(x)) or valid.dtype.kind != "b" or k[0] <= 0:
        raise ValueError("Máscara o eje espectral inválido en el JSON")
    cal = Calibration(**metadata["calibration"])
    float32_max = np.finfo(np.float32).max
    with h5py.File(target, "x") as file:
        spectra = initialize_measurement(file, x, y, k, valid, cal, scan_profile=metadata.get("scan_profile"),
                                         layer_count=metadata.get("layer_count"), offset_mm=metadata.get("reference_offset_mm"),
                                         geometry_mask=metadata.get("geometry_mask"))
        for (iy, ix), samples in groupby(_rows(rows), key=lambda row: row[0]):
            if iy >= len(y) or ix >= len(x) or not valid[iy, ix]:
                raise ValueError(f"Píxel CSV fuera de la máscara: ({iy}, {ix})")
            spectrum = np.full(len(k), np.nan, dtype=np.float32)
            for _, ik, value in samples:
                if ik >= len(k):
                    raise ValueError(f"Muestra espectral fuera del eje: {ik}")
                if isfinite(value) and abs(value) <= float32_max:
                    spectrum[ik] = value
            spectra[iy, ix] = spectrum


@contextmanager
def open_screen(path):
    """Proporciona una ruta HDF5 de entrada; la conversión CSV es temporal."""
    if path.suffix.lower() == ".csv":
        with TemporaryDirectory(prefix="optica_pantalla_") as directory:
            target = Path(directory) / "measurement.h5"
            import_csv(path, target)
            yield target
    else:
        yield path
