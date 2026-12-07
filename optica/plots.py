"""Figuras reproducibles de diagnóstico y superficies."""

import h5py
import matplotlib
import numpy as np

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.colors import BoundaryNorm, ListedColormap


def plot_reconstruction(path, output):
    with h5py.File(path, "r") as file:
        if "diagnostic_I" in file:
            k, signal, model = [file[name][:] for name in ("diagnostic_k_rad_mm", "diagnostic_I", "diagnostic_model_I")]
            wavelength = 2e6*np.pi/k
            view = (wavelength > 848.8) & (wavelength < 850.)
            if view.sum() < 12:
                view = abs(k-k.mean()) < .015*np.ptp(k)
            w = wavelength[view]
            figure, axes = plt.subplots(2, 1, sharex=True, figsize=(9, 5), layout="constrained")
            axes[0].plot(w, signal[view], label="Medición", linewidth=1.3)
            axes[0].plot(w, model[view], "--", label="Modelo", linewidth=1.)
            axes[0].set(ylabel="Intensidad normalizada")
            axes[0].legend()
            axes[1].plot(w, signal[view]-model[view], color="tab:red", linewidth=1.)
            axes[1].set(xlabel="Longitud de onda en vacío (nm)", ylabel="Residuo")
            figure.savefig(output / "spectral_fit.png", dpi=145)
            plt.close(figure)
        x, y, Z, q_error, valid = [file[name][:] for name in ("x_mm", "y_mm", "Z_mm", "spectral_rmse_relative", "valid")]
        if len(x) > 1 and len(y) > 1 and valid.any():
            X, Y = np.meshgrid(x, y)
            figure = plt.figure(figsize=(13, 5), layout="constrained")
            figure.get_layout_engine().set(wspace=.13)
            spatial = figure.add_subplot(121, projection="3d")
            palette = plt.get_cmap("viridis")
            for j, surface in enumerate(Z):
                spatial.plot_surface(X, Y, surface, color=palette(j/max(len(Z)-1, 1)), alpha=.78)
            spatial.set(xlabel="x (mm)", ylabel="y (mm)", zlabel="z (mm)", title="Interfaces axiales")
            spatial.set_box_aspect((np.ptp(x), np.ptp(y), .4*max(np.ptp(x), np.ptp(y))))
            panel = figure.add_subplot(122)
            image = panel.pcolormesh(x, y, np.where(valid, q_error, np.nan), shading="nearest")
            panel.set(xlabel="x (mm)", ylabel="y (mm)", aspect="equal", title="RMSE espectral relativo")
            figure.colorbar(image, ax=panel)
            figure.savefig(output / "surfaces.png", dpi=145)
            plt.close(figure)


def plot_quality(maps, output):
    x, y, observed, valid, suspicious, height_std = maps
    figure, axes = plt.subplots(1, 2, figsize=(10, 4), layout="constrained")
    codes = observed.astype(int) + valid.astype(int) + suspicious.astype(int)
    colors = ListedColormap(["#e0e0e0", "#b0434e", "#338377", "#f1aa46"])
    states = axes[0].pcolormesh(x, y, codes, cmap=colors, norm=BoundaryNorm(np.arange(-.5, 4), 4), shading="nearest")
    legend = figure.colorbar(states, ax=axes[0], ticks=range(4))
    legend.ax.set_yticklabels(["Fuera de máscara", "Sin reconstruir", "Reconstruido", "Alerta geométrica"])
    axes[0].set(title="Estado del píxel")
    if valid.any():
        uncertainty = axes[1].pcolormesh(x, y, height_std, shading="nearest", cmap="magma",
                                         vmin=0, vmax=max(float(np.nanmax(height_std)), 1e-12))
        figure.colorbar(uncertainty, ax=axes[1], label="mm")
    else:
        axes[1].text(.5, .5, "Sin alturas estimadas", ha="center", va="center", transform=axes[1].transAxes)
    axes[1].set(title="Incertidumbre máxima de altura")
    for ax in axes:
        ax.set(xlabel="x (mm)", ylabel="y (mm)")
    figure.savefig(output / "quality.png", dpi=145)
    plt.close(figure)
