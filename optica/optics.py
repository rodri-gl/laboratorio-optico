"""Núcleo físico compartido. Distancias en mm, k en rad/mm."""

import numpy as np


def fresnel(incident, transmitted):
    """Devuelve (r, t) de campo a incidencia normal."""
    return (incident - transmitted) / (incident + transmitted), 2 * incident / (incident + transmitted)


def primary_amplitudes(indices):
    """Amplitudes de campo con la transmisión de ida y vuelta acumulada."""
    r, _ = fresnel(indices[:-1], indices[1:])
    return r * np.r_[1., np.cumprod(1 - r[:-1] ** 2)]


def reflection(k, optical_gaps, indices):
    """Reflexión compleja exacta del apilamiento plano, en su cara frontal."""
    r, _ = fresnel(indices[:-1], indices[1:])
    rho = np.full(k.shape, r[-1], complex)
    for interface in range(len(optical_gaps) - 1, -1, -1):
        propagated = rho * np.exp(1j * k * optical_gaps[interface])
        rho = (r[interface] + propagated) / (1 + r[interface] * propagated)
    return rho


def intensity(k, optical_paths, indices, reference_mm, reference_amplitude):
    """Interfiere la reflexión exacta con la referencia en el mismo modo."""
    rho = reflection(k, np.diff(optical_paths), indices)
    return np.abs(reference_amplitude + rho * np.exp(1j * k * (optical_paths[0] - reference_mm))) ** 2
