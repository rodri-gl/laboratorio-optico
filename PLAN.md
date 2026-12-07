# Plan de implementación

1. Conservar los prototipos. Separar óptica compartida, generación de mediciones, inversión y validación. Definir un contrato de mediciones con calibración y máscara, priors públicos independientes y verdad separada.
2. Etapa A. Comprobar Fresnel y la recurrencia, recuperar los retardos con FFT en k y los índices con amplitudes referenciadas. Refinar índices y caminos ópticos mediante el espectro completo. Evaluar sensibilidad local y alternativas de ajuste.
3. Etapa B. Muestrear funciones de altura independientes, con espesores variables y dominio irregular. Reconstruir posiciones por columna, primero con índices independientes y después con índices compartidos ajustados en un subconjunto de columnas. Exportar mapas, funciones y mallas abiertas. Evaluar las funciones en puntos reservados.
4. Ejecutar pruebas ciegas, medir errores, cobertura, residuos y recursos. Comprobar interfaces invisibles, solapamientos, límites de muestreo, ruido y perturbaciones de calibración. Cerrar A y B con resultados reproducibles antes de importar o trazar el CAD.

## Inventario y diagnóstico

`directo_3d.py` implementa la recurrencia plana, aplica la fase exterior y separa la verdad en un NPZ. Parametriza una sola parábola con capas de espesor constante, fija referencia, materiales y cuadrícula en código y guarda el cubo completo en memoria.

`inverso_3d.py` ordena k, aplica Hann y FFT y estima la posición sub-bin. Las ventanas dependen del sag y de retardos nominales. Cada ventana fuerza un máximo, aunque el pico sea invisible. Los índices están fijados, se descarta la fase compleja y se reduce el ajuste de superficies a cuadráticas y radios. La comparación con la verdad vive dentro del mismo programa.

El documento maestro registra dos prototipos planos y resultados archivados. Esos programas y resultados no aparecen en la carpeta de trabajo. Los dos STEP de Descargas se inspeccionan a nivel textual. La interpretación de caras, contactos, unidades efectivas y transformaciones de ensamblaje corresponde a la etapa C.
