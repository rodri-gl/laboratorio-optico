"""Extracción de retardos y amplitudes con la rama positiva L_ref - q."""

from dataclasses import dataclass

import numpy as np
from scipy.fft import next_fast_len, rfft, rfftfreq
from scipy.signal import find_peaks

from .optics import primary_amplitudes


@dataclass
class Peaks:
    q: np.ndarray
    amplitude: np.ndarray
    std: np.ndarray
    confidence: float


def bounds(values, length, name):
    values = np.asarray(values, float)
    if values.shape != (length, 2) or not np.isfinite(values).all() or np.any(values[:, 0] >= values[:, 1]):
        raise ValueError(f"Intervalos inválidos para {name}")
    return values


class Priors:
    """Topología, cotas independientes, y umbrales explícitos de observabilidad."""

    def __init__(self, config):
        groups = config["layer_groups"]
        if not groups or any(not isinstance(g, str) or not g for g in groups):
            raise ValueError("Se requiere el grupo material de cada capa")
        self.names = list(dict.fromkeys(groups))
        self.layer_group = np.array([self.names.index(g) for g in groups])
        self.q0 = bounds([config["front_path_mm"]], 1, "frente")[0]
        self.gaps = bounds(config["gap_paths_mm"], len(groups), "capas")
        self.index_bounds = bounds([config["index_bounds"][g] for g in self.names], len(self.names), "índices")
        self.floor = float(config["min_primary_field"])
        self.rmse_limit = float(config["max_relative_spectral_rmse"])
        self.known = self.known_std = None
        if "known_indices" in config:
            self.known = np.array([config["known_indices"][g] for g in self.names], float)
            self.known_std = np.array([config["known_index_std"][g] for g in self.names], float)
            if (not np.isfinite(self.known).all() or not np.isfinite(self.known_std).all()
                    or np.any(self.known_std < 0) or np.any(self.known < self.index_bounds[:, 0])
                    or np.any(self.known > self.index_bounds[:, 1])):
                raise ValueError("Índices independientes o incertidumbres inválidos")
        if (np.min(self.gaps) <= 0 or np.min(self.index_bounds) <= 0
                or not 0 < self.floor < 1 or not 0 < self.rmse_limit < 1):
            raise ValueError("Los límites de caminos, índices y umbrales deben ser positivos y finitos")
        starts = np.vstack([self.q0, self.gaps])
        self.q_bounds = np.cumsum(starts, axis=0)

    def media(self, group_indices):
        return np.r_[1., group_indices[self.layer_group], 1.]


class DelayEstimator:
    """Asocia cadenas ordenadas dentro de intervalos y compara sus amplitudes."""

    def __init__(self, measurement, priors):
        self.priors = priors
        self.cal = measurement.cal
        self.k = measurement.k
        self.centered = self.k - self.k.mean()
        self.window = np.hanning(len(self.k))
        dk = self.k[1] - self.k[0]
        self.resolution = 2 * np.pi / (self.k[-1] - self.k[0])
        self.nfft = next_fast_len(8 * len(self.k), real=True)
        self.grid = 2 * np.pi * rfftfreq(self.nfft, dk)
        self.step = self.grid[1]
        self.nyquist = np.pi / measurement.max_step
        self.beat = self.cal.reference_mm - priors.q_bounds[:, ::-1]
        max_autocorrelation = priors.gaps[:, 1].sum()
        if self.beat.min() <= max_autocorrelation + 2*self.resolution or self.beat.max() >= self.nyquist - 2*self.resolution:
            raise ValueError("Banda primaria invade autocorrelación o Nyquist: ajustar referencia, priors o muestreo")
        if priors.known is not None:
            self.set_indices(priors.known)
        else:
            lower = priors.media(priors.index_bounds[:, 0])
            upper = priors.media(priors.index_bounds[:, 1])
            r1 = abs(lower[:-1] - upper[1:]) / (lower[:-1] + upper[1:])
            r2 = abs(upper[:-1] - lower[1:]) / (upper[:-1] + lower[1:])
            self.expected = None
            self.maximum = np.maximum(r1, r2)

    def set_indices(self, indices):
        self.expected = abs(primary_amplitudes(self.priors.media(indices)))
        self.maximum = self.expected

    def _polish(self, weighted, frequency):
        """Maximiza |DTFT| localmente y corrige la fase por el origen espectral."""
        centered = self.centered
        for _ in range(2):
            vector = weighted * np.exp(-1j * centered * frequency)
            value = vector.sum()
            slope = (-1j * centered * vector).sum()
            curvature = (-centered**2 * vector).sum()
            second = (abs(slope)**2 + (value.conjugate() * curvature).real)
            if second < 0:
                frequency -= np.clip((value.conjugate() * slope).real / second, -self.step, self.step)
        coefficient = np.sum(weighted * np.exp(-1j * self.k * frequency))
        # La rama positiva es E_ref E_muestra*; conjugamos para recuperar el campo.
        return frequency, coefficient.conjugate() / (self.window.sum() * self.cal.reference_amplitude)

    def extract(self, spectrum):
        """Retorna (Peaks, estado); un pico ausente o ambiguo invalida la columna."""
        if np.any(self.maximum < self.priors.floor):
            return None, "insufficient_peaks"
        weighted = (spectrum - np.average(spectrum, weights=self.window)) * self.window
        fourier = abs(rfft(weighted, n=self.nfft)) / (self.window.sum() * self.cal.reference_amplitude)
        noise = self.cal.noise_std * np.linalg.norm(self.window) / (self.window.sum() * self.cal.reference_amplitude)
        threshold = max(self.priors.floor, 6 * noise)
        ids, properties = find_peaks(fourier, height=threshold, prominence=threshold * .65,
                                     distance=int(2*self.resolution / self.step))
        freq = self.grid[ids]
        amp = fourier[ids]
        by_interface = []
        for j, (low, high) in enumerate(self.beat):
            allowed = (freq >= low - self.step) & (freq <= high + self.step)
            allowed &= amp <= 1.15 * self.maximum[j] + 6*noise
            if self.expected is not None:
                allowed &= amp >= .60 * self.expected[j] - 6*noise
            by_interface.append(np.flatnonzero(allowed))
        if any(len(options) == 0 for options in by_interface):
            return None, "insufficient_peaks"

        chains = [(i,) for i in by_interface[0]]
        for j, options in enumerate(by_interface[1:], 1):
            low, high = self.priors.gaps[j-1]
            low = max(low - 2*self.step, 2*self.resolution)
            extended = []
            for chain in chains:
                spacing = freq[chain[-1]] - freq[options]
                for i in options[(spacing >= low) & (spacing <= high + 2*self.step)]:
                    extended.append((*chain, i))
                    if len(extended) > 512:
                        return None, "ambiguous_peaks"
            chains = extended
        if not chains:
            return None, "insufficient_peaks"

        def rank(chain):
            observed = amp[list(chain)]
            if self.expected is not None:
                return np.mean(np.square(np.log(observed / self.expected)))
            return -np.mean(np.log(observed / self.maximum))

        chains.sort(key=rank)
        if len(chains) > 1 and rank(chains[1]) - rank(chains[0]) < .04:
            return None, "ambiguous_peaks"
        picked = list(chains[0])
        polished = [self._polish(weighted, f) for f in freq[picked]]
        delay = self.cal.reference_mm - np.array([entry[0] for entry in polished])
        amplitude = np.array([entry[1] for entry in polished])
        spatial_gaps = np.r_[delay[0], np.diff(delay)]
        ranges = np.vstack((self.priors.q0, self.priors.gaps))
        if np.any(spatial_gaps < ranges[:, 0] - self.step) or np.any(spatial_gaps > ranges[:, 1] + self.step):
            return None, "outside_priors"
        # Incertidumbre condicional aproximada por ruido blanco, ponderada por Hann.
        std = (self.cal.noise_std * np.linalg.norm(self.window * self.centered)
               / (np.sqrt(2) * self.cal.reference_amplitude * abs(amplitude)
                  * np.sum(self.window * self.centered**2)))
        confidence = float(properties["prominences"][picked].min() / threshold)
        return Peaks(delay, amplitude, std, confidence), "ok"
