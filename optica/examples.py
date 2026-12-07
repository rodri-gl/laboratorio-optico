"""Casos sintéticos del generador y del validador. El inverso no importa este módulo."""

import numpy as np

from .data import Calibration


def example(name):
    """Define la escena y la adquisición; los priors se declaran por separado."""
    if name in {"plano", "sin_contraste"}:
        surfaces = [lambda x, y, z=z: z for z in [0, 2, 2.76, 4.76]]
        polymer = 1.48 if name == "plano" else 1.50
        return [0.], [0.], surfaces, lambda x, y: True, [1, 1.50, polymer, 1.50, 1], Calibration(40, 1)
    if name not in {"curvo", "curvo_ruido"}:
        raise ValueError(f"Caso sintético desconocido: {name}")

    def front(x, y):
        u, v = x / 42, y / 29
        return 2.1 + .9 * u**2 - .36 * v**2 + .58 * u*v + 1.06*u + .23*np.sin(2.5*v + u)

    def first(x, y):
        u, v = x / 42, y / 29
        return front(x, y) + 1.62 + .20 * u - .16 * u*v + .13 * np.sin(2*u - v)

    def second(x, y):
        u, v = x / 42, y / 29
        return first(x, y) + .91 + .13*v + .1 * np.cos(2*u + v)

    def back(x, y):
        u, v = x / 42, y / 29
        return second(x, y) + 2.19 + .18 * v**2 - .20*u*v + .12 * np.sin(3*v)

    def domain(x, y):
        return (x / 45)**2 + (y / 35)**2 < 1.14 - .17*(y > 6)*(x > 16)

    return (np.linspace(-42, 42, 13), np.linspace(-29, 29, 11), [front, first, second, back],
            domain, [1., 1.536, 1.502, 1.517, 1.], Calibration(55., .88, .003 if name == "curvo_ruido" else 0.))
