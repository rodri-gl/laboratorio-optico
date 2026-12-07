# Validación ejecutada de las etapas A y B

Se usaron 20 001 muestras en k uniforme, banda de 800–900 nm y semilla 318. A empleó una referencia de 40 mm. B empleó 55 mm, una cuadrícula de 13 × 11 y una máscara irregular de 127 columnas. La escena curva combina término cruzado xy, asimetría, ondulación y variación independiente de los tres espesores. La inversión se ejecutó por CLI y la comparación se hizo en comandos separados. Las pruebas de integración copian la medición a un directorio ciego y renombran la verdad antes de invertir.

| Caso | Cobertura | Máx. error absoluto de índice | Máx. RMSE de altura (mm) | Máx. RMSE de espesor axial (mm) | Máx. RMSE espectral bruto / de consistencia |
|---|---:|---:|---:|---:|---:|
| [A · Plano, índices estimados](validacion_ab/resultados/A/metrics.json) | 1/1 | 1.58 × 10⁻¹⁰ | 4.02 × 10⁻¹⁰ | 1.60 × 10⁻¹⁰ | 2.75 × 10⁻⁸ / 2.75 × 10⁻⁸ |
| [B · Curvo, índices conocidos](validacion_ab/resultados/B_conocidos/metrics.json) | 127/127 | 0, fijados | 7.64 × 10⁻⁷ | 7.83 × 10⁻⁷ | 0.00348 / 0.00348 |
| [B · Curvo, índices estimados](validacion_ab/resultados/B_conjunto/metrics.json) | 127/127 | 1.37 × 10⁻¹⁰ | 7.64 × 10⁻⁷ | 7.83 × 10⁻⁷ | 0.00348 / 0.00348 |
| [B · Curvo con ruido, índices estimados](validacion_ab/resultados/B_ruido/metrics.json) | 127/127 | 4.64 × 10⁻⁵ | 8.48 × 10⁻⁵ | 4.92 × 10⁻⁵ | 0.00684 / 0.00568 |
| [Control · Interfaces sin contraste](validacion_ab/resultados/sin_contraste/metrics.json) | 0/1 | Indeterminado | Indeterminada | Indeterminado | Indeterminado |

Los cuatro casos observables cumplieron las puertas de aceptación. Hubo cero columnas con cruces. En el plano se recuperaron `n_g = 1.500000000` y `n_p = 1.480000000` a nueve decimales, y los espesores `(2.000000, 0.760000, 2.000000)` mm. En el curvo con ruido se obtuvieron `(1.53595365, 1.50197887, 1.51698488)` para los tres materiales. Las cifras del caso ideal reflejan la concordancia bajo un modelo compartido y la precisión numérica de datos sintéticos.

La mediana del RMSE espectral bruto en B ideal fue 5.35 × 10⁻⁸. Un pequeño número de columnas tuvo residuos mayores debido a la sensibilidad de fase a errores sub-bin, con un máximo de 0.00348. En B con ruido el RMSE bruto máximo fue 0.00684. Cuatro columnas necesitaron una comprobación de consistencia ajustando los retardos dentro de su incertidumbre, con un máximo de 0.00568 frente a un límite de 0.00581. Los mapas conservan los retardos obtenidos por FFT. El control sin contraste dejó los índices y las alturas sin estimar, con estado `indices_unidentified`.

En B de índices estimados, las funciones exportadas se evaluaron en 104 de 114 puntos medios reservados. Diez quedaron fuera de las celdas con cuatro esquinas válidas. El mayor RMSE por interfaz en esos 104 puntos fue **0.00143 mm** y el mayor RMSE por capa fue **0.000988 mm**. El JSON de métricas contiene además los máximos absolutos y el desglose por interfaz y capa. [Funciones](validacion_ab/resultados/B_conjunto/surface_functions.json) · [Malla OBJ](validacion_ab/resultados/B_conjunto/surfaces.obj) · [Figura de superficies](validacion_ab/resultados/B_conjunto/surfaces.png) · [Ajuste espectral plano](validacion_ab/resultados/A/spectral_fit.png)

Una perturbación de +0.06 mm en la calibración de referencia desplazó las alturas en +0.03 mm y conservó el espesor. Es una ambigüedad de traslación que el residuo del espectro por sí solo no detecta. El ensayo con una sola película también comprobó la generalización de la topología y la interpolación desde muestras irregulares en k, con un espectro calculado de forma independiente mediante la expresión de Airy.

La suite automatizada terminó con **12 pruebas aprobadas**. Además de los casos de la tabla comprobó signos Fresnel, balance energético, reflexiones múltiples, muestreo insuficiente, picos solapados, rechazo de geometrías cruzadas y rechazo explícito de calibración fuera del modelo axial.

Los tiempos de inversión incluyendo exportación de figuras fueron 20.9 s en A, 31.6 s para B con índices conocidos, 51.4 s para B con índices estimados y 66.6 s para B con ruido. Los picos de memoria residente correspondientes fueron 143, 152, 276 y 275 MiB. Los procesos compartieron la máquina durante las corridas. Las mediciones son referencias de ejecución en esa máquina, con `OPENBLAS_NUM_THREADS=1` para las inversiones.

## CAD y archivos revisados

Se leyó completo `PROYECTO_RECONSTRUCCION_OPTICA.md` y se revisaron íntegramente `directo_3d.py` e `inverso_3d.py`. Los prototipos planos citados en el documento quedaron fuera del inventario disponible. Los archivos heredados se conservaron.

Se encontraron en Descargas `CADsocio formador optica IFI (1).stp` y `CADsocio formador optica IFI.stp`. Ambos tienen 52 368 557 bytes y SHA-256 `29b873219848b39dbf744269a0db4484edbec5bd32a046865e1ff540695d64f1`. La revisión textual confirmó un STEP AP214 de CATIA, 13 apariciones de `MANIFOLD_SOLID_BREP` y 6 855 de `B_SPLINE_SURFACE_WITH_KNOTS`. Se contaron 68 entidades `ADVANCED_FACE` por cada nombre `HUD_Aussenscheibe_TL957_Theorie`, `HUD_A-PVB-Folie_TL957_Theorie` y `HUD_Innenscheibe_TL957_Theorie`. La asignación física de caras y materiales, las unidades efectivas y los contactos requieren importación geométrica en la etapa C.

Los datos reproducibles se encuentran en `validacion_ab/datos`, con medición y verdad en archivos separados. [Medición plana CSV](validacion_ab/datos/plano/measurement.csv) · [Medición curva HDF5](validacion_ab/datos/curvo/measurement.h5) · [Reconstrucción conjunta HDF5](validacion_ab/resultados/B_conjunto/reconstruction.h5)
