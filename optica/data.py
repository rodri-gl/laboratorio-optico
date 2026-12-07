"""Contrato HDF5 de medición y calibración pública."""

from dataclasses import asdict, dataclass
import json

import h5py
import numpy as np
from scipy.interpolate import CubicSpline


MODEL = "axial_normal_lossless_v1"
MEASUREMENT = "optica.measurement.v1"
RECONSTRUCTION = "optica.reconstruction.v1"


def load_json(path):
    with open(path, encoding="utf-8") as stream:
        return json.load(stream)


def save_json(path, data):
    with open(path, "x", encoding="utf-8") as stream:
        json.dump(data, stream, ensure_ascii=False, indent=2, allow_nan=False)
        stream.write("\n")


def axis(values, name, minimum=1):
    values = np.asarray(values, float)
    if (values.ndim != 1 or values.size < minimum or not np.all(np.isfinite(values))
            or np.any(np.diff(values) <= 0)):
        raise ValueError(f"Eje {name} inválido: debe ser finito y estrictamente creciente")
    return values


@dataclass(frozen=True)
class Calibration:
    reference_mm: float
    reference_amplitude: float
    noise_std: float = 0.
    reference_std_mm: float = 0.
    model: str = MODEL
    illumination: str = "axial_coherent"
    detection: str = "matched_mode_calibrated_intensity"

    def __post_init__(self):
        if (self.model, self.illumination, self.detection) != (
                MODEL, "axial_coherent", "matched_mode_calibrated_intensity"):
            raise ValueError("Calibración fuera del modelo axial normal admitido")
        vals = [self.reference_mm, self.reference_amplitude, self.noise_std, self.reference_std_mm]
        if not np.all(np.isfinite(vals)) or self.reference_amplitude <= 0 or min(vals[2:]) < 0:
            raise ValueError("Calibración de referencia o ruido inválida")


UNITS = {"I": "normalized_intensity", "x_mm": "mm", "y_mm": "mm",
         "k_rad_mm": "rad/mm", "lambda_nm": "nm", "valid": "boolean"}


def initialize_measurement(file, x, y, k, valid, calibration, *, scan_profile=None, layer_count=None, offset_mm=None, geometry_mask=None):
    file.attrs.update(schema=MEASUREMENT, calibration=json.dumps(asdict(calibration), allow_nan=False))
    if scan_profile is not None:
        file.attrs["scan_profile"] = scan_profile
        file.attrs["layer_count"] = layer_count
        file.create_dataset("reference_offset_mm", data=offset_mm).attrs["unit"] = "mm"
    if geometry_mask is not None:
        file.create_dataset("geometry_mask", data=geometry_mask).attrs["unit"] = "boolean"
    for name, values in [("x_mm", x), ("y_mm", y), ("k_rad_mm", k),
                         ("lambda_nm", 2e6*np.pi/k), ("valid", valid)]:
        file.create_dataset(name, data=values).attrs["unit"] = UNITS[name]
    spectra = file.create_dataset("I", shape=(*valid.shape, len(k)), dtype="f4", fillvalue=np.nan,
                                  chunks=(1, 1, len(k)), compression="gzip", shuffle=True)
    spectra.attrs["unit"] = UNITS["I"]
    return spectra


class InvalidSpectrum(ValueError):
    """Datos ausentes o no finitos en una columna dentro de la máscara."""


class Measurement:
    """Vista de solo lectura. Solo mantiene un espectro en memoria por lectura."""

    def __init__(self, file):
        if file.attrs.get("schema") != MEASUREMENT:
            raise ValueError("Se requiere un archivo de medición HDF5 v1")
        self.cal = Calibration(**json.loads(file.attrs["calibration"]))
        for name, unit in UNITS.items():
            if file[name].attrs.get("unit") != unit:
                raise ValueError(f"Unidad inválida para {name}")
        self.x = axis(file["x_mm"][:], "x")
        self.y = axis(file["y_mm"][:], "y")
        self.original_k = axis(file["k_rad_mm"][:], "k", 64)
        wavelength = file["lambda_nm"][:]
        if (self.original_k[0] <= 0 or wavelength.shape != self.original_k.shape
                or not np.allclose(wavelength, 2e6 * np.pi / self.original_k, rtol=1e-9, atol=0)):
            raise ValueError("Inconsistencia entre k y longitud de onda en vacío")
        self.valid = file["valid"][:]
        self.geometry_mask = file["geometry_mask"][:] if "geometry_mask" in file else self.valid
        if (self.geometry_mask.shape != self.valid.shape or self.geometry_mask.dtype.kind != "b"
                or np.any(self.valid & ~self.geometry_mask)):
            raise ValueError("Máscara geométrica incompatible con la adquisición.")
        self.scan_profile = file.attrs.get("scan_profile")
        self.layer_count = file.attrs.get("layer_count")
        self.offset_mm = file["reference_offset_mm"][:] if self.scan_profile is not None else np.zeros(self.valid.shape)
        if self.offset_mm.shape != self.valid.shape or not np.isfinite(self.offset_mm).all():
            raise ValueError("Mapa de referencia axial inválido.")
        if self.layer_count is not None:
            self.layer_count = int(self.layer_count)
        self.I = file["I"]
        if (self.valid.shape != (len(self.y), len(self.x)) or self.valid.dtype.kind != "b"
                or self.I.shape != (*self.valid.shape, len(self.original_k))
                or self.I.dtype.kind != "f"):
            raise ValueError("Dimensiones o tipos de medición inválidos")
        self.k = np.linspace(self.original_k[0], self.original_k[-1], len(self.original_k))
        self.max_step = np.diff(self.original_k).max()
        self.resample = not np.allclose(self.original_k, self.k, rtol=0, atol=1e-8)

    def spectrum(self, iy, ix, uniform=False):
        values = self.I[iy, ix].astype(float)
        if not np.all(np.isfinite(values)):
            raise InvalidSpectrum(f"Intensidad ausente o no finita en píxel válido ({iy}, {ix})")
        if uniform and self.resample:
            return CubicSpline(self.original_k, values)(self.k)
        return values
