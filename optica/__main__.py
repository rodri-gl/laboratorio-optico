"""CLI para generación, inversión y validación en procesos independientes."""

import argparse
from dataclasses import replace
from importlib import import_module
from math import isfinite
from pathlib import Path
from time import perf_counter

from .data import load_json, save_json


def performance(start):
    peak = None
    try:
        import psutil

        peak = getattr(psutil.Process().memory_info(), "peak_wset", None)
    except ImportError:  # p. ej. Python en el navegador (Pyodide)
        pass
    if peak is None:
        try:
            import resource
            import sys

            peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
            if sys.platform != "darwin":
                peak *= 1024
        except (ImportError, AttributeError, OSError):
            peak = None
    return {"seconds": perf_counter()-start, "peak_process_rss_bytes": peak}


def main(argv=None):
    parser = argparse.ArgumentParser(description="Reconstrucción por interferometría espectral axial")
    commands = parser.add_subparsers(dest="command", required=True)
    generate = commands.add_parser("simulate", help="Genera mediciones y verdad por separado")
    scenes = generate.add_mutually_exclusive_group(required=True)
    scenes.add_argument("--case", choices=["plano", "curvo", "curvo_ruido", "sin_contraste"])
    scenes.add_argument("--provider", help="Función Python module:function sin argumentos que devuelve la escena")
    scenes.add_argument("--laminate", type=Path, help="JSON con superficie frontal, espesores e índices")
    scenes.add_argument("--step", type=Path, help="Archivo STEP con un sólido por capa")
    generate.add_argument("--cad-config", type=Path, help="Configuración de sólidos, índices y muestreo STEP")
    generate.add_argument("--spectral", type=Path, required=True)
    generate.add_argument("--output", type=Path, required=True)
    generate.add_argument("--seed", type=int, default=0)
    generate.add_argument("--noise-std", type=float, help="Desviación estándar del ruido en intensidad normalizada")
    generate.add_argument("--scan", choices=["cad", "manual"], help="Adquisición con referencia axial variable")
    exports = generate.add_mutually_exclusive_group()
    exports.add_argument("--csv", action="store_true", help="Exporta pantalla.csv y pantalla.json")
    exports.add_argument("--csv-portable", action="store_true", help="Exporta un CSV con los metadatos incorporados")
    invert = commands.add_parser("invert", help="Reconstruye usando solo medición y priors")
    invert.add_argument("measurement", type=Path)
    invert.add_argument("--priors", type=Path, help="Opcional para CSV con configuración de adquisición incorporada")
    invert.add_argument("--output", required=True, type=Path)
    invert.add_argument("--calibration-columns", type=int, default=5)
    invert.add_argument("--plots", action="store_true")
    invert.add_argument("--max-local-deviation-mm", type=float, help="Activa una alerta geométrica local")
    compare = commands.add_parser("validate", help="Compara con la verdad después de la inversión")
    compare.add_argument("reconstruction", type=Path)
    compare.add_argument("--truth", required=True, type=Path)
    compare.add_argument("--functions", type=Path)
    compare.add_argument("--output", required=True, type=Path)
    commands.add_parser("gui", help="Abre la interfaz local de simulación y reconstrucción")
    web = commands.add_parser("web", help="Abre el laboratorio óptico en el navegador")
    web.add_argument("--port", type=int, default=8765)
    web.add_argument("--no-browser", action="store_true", help="Inicia el servidor sin abrir una ventana")
    web.add_argument("--host", default="127.0.0.1", help="Dirección de escucha; 0.0.0.0 para un servidor en línea")
    web.add_argument("--public", action="store_true",
                     help="Acepta peticiones con otro nombre de host (Hugging Face, Codespaces); borra corridas de más de 6 h")
    portable = commands.add_parser("export-html", help="Exporta una reconstrucción a un HTML autónomo")
    portable.add_argument("results", type=Path, help="Carpeta con el resultado de la reconstrucción")
    portable.add_argument("--output", required=True, type=Path)
    args = parser.parse_args(argv)
    start = perf_counter()
    if args.command == "gui":
        from .gui import launch

        launch()
    if args.command == "web":
        from .web import launch

        launch(args.port, not args.no_browser, args.host, args.public)
    if args.command == "export-html":
        from .portable import export_html

        export_html(args.results, args.output)
    if args.command == "simulate":
        from .forward import simulate

        if args.noise_std is not None and (not isfinite(args.noise_std) or args.noise_std < 0):
            parser.error("--noise-std requiere un número finito no negativo")
        spectral = load_json(args.spectral)
        cad_report = None
        if args.step:
            if args.cad_config is None:
                from .cad_auto import auto_cad_scene

                scene, cad_report = auto_cad_scene(args.step, spectral, extended=args.scan == "cad")
            else:
                from .cad import cad_scene

                scene = cad_scene(args.step, load_json(args.cad_config), spectral)
        elif args.laminate:
            from .manual import manual_scene

            scene = manual_scene(load_json(args.laminate))
        elif args.provider:
            module, separator, function = args.provider.partition(":")
            if not separator:
                parser.error("--provider requiere module:function")
            scene = getattr(import_module(module), function)()
        else:
            from .examples import example

            scene = example(args.case)
        if args.noise_std is not None:
            scene = (*scene[:-1], replace(scene[-1], noise_std=args.noise_std))
        simulate(args.output, *scene, spectral, seed=args.seed, scan_profile=args.scan)
        if args.csv or args.csv_portable:
            from .exchange import export_csv

            export_csv(args.output / "measurement.h5", args.output / "pantalla.csv", portable=args.csv_portable)
        if cad_report is not None:
            save_json(args.output / "deteccion_cad.json", cad_report)
        save_json(args.output / "generation.json", performance(start))
    if args.command == "invert":
        from .inverse import reconstruct
        from .exchange import open_screen
        from .quality import export_quality
        from .surfaces import export_surfaces

        if args.max_local_deviation_mm is not None and not 0 < args.max_local_deviation_mm < float("inf"):
            parser.error("--max-local-deviation-mm requiere un número positivo finito")
        with open_screen(args.measurement) as screen:
            reconstruct(screen, load_json(args.priors) if args.priors else None, args.output, args.calibration_columns)
        path = args.output / "reconstruction.h5"
        export_surfaces(path, args.output)
        maps = export_quality(path, args.output, args.max_local_deviation_mm)
        if args.plots:
            from .plots import plot_quality, plot_reconstruction

            plot_reconstruction(path, args.output)
            plot_quality(maps, args.output)
        save_json(args.output / "inversion.json", performance(start))
    if args.command == "validate":
        from .validate import validate

        report = validate(args.reconstruction, args.truth, args.functions)
        report["resources"] = {"validation": performance(start)}
        for label, path in [("generation", args.truth.with_name("generation.json")),
                            ("inversion", args.reconstruction.with_name("inversion.json"))]:
            if path.is_file():
                report["resources"][label] = load_json(path)
        save_json(args.output, report)
        print(f"Cobertura: {report['coverage']:.1%}; aceptación: {report['accepted']}")
        return 0 if report["accepted"] else 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
