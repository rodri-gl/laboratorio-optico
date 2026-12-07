# Reconstrucción óptica de laminados transparentes

Las etapas A y B implementan interferometría espectral de reflexión a incidencia normal. A estima índices y espesores en un apilamiento plano. B usa columnas axiales sobre superficies de altura libres, con dominio común y capas ordenadas. Los índices pueden fijarse a valores independientes o estimarse en común a partir de un subconjunto de espectros. El inverso recibe la medición, la calibración y los priors públicos. El comando `validate` accede a la verdad sintética después de la inversión.

## Los dos programas y la interfaz

### Página web local

En Windows, abre esta carpeta en el Explorador y haz doble clic en **`Iniciar pagina.cmd`**. El lanzador elige un puerto local libre y abre la versión actual en tu navegador. Desde una terminal puedes iniciar la misma página con `python -m optica web`, que usa `http://127.0.0.1:8765`. Deja abierta la ventana del servidor mientras trabajas. Para detenerlo presiona `Ctrl+C`.

En **Entrar al laboratorio** se abre el menú con tres procesos.

- **Construcción** ofrece dos entradas. Selecciona un `.stp` o `.step`, ajusta el ruido si quieres y pulsa **Generar pantalla de datos**. La aplicación detecta y ordena las capas, obtiene sus espesores axiales y genera `pantalla.csv`. **Ingreso manual** permite introducir ecuaciones, espesores de comprobación, índices y el dominio de medida. Ambos modos generan el mismo formato de CSV autocontenido.
- **Reconstrucción** solo requiere subir el CSV de Construcción. De ese archivo se leen los ejes, la máscara, el tipo de adquisición, el número de capas y la calibración. El visor y el resumen de espesores se muestran al terminar. Las funciones y los archivos técnicos están disponibles en secciones desplegables.
- **Proceso completo** usa el CSV recién generado y arranca el inverso al continuar. El proceso inverso recibe solo la medición. El STEP y `truth.h5` quedan fuera de su entrada.

La página usa Python en tu equipo y guarda las corridas en `runs/web`. Para importar STEP en otro entorno instala `python -m pip install -r requirements-cad.txt`. La detección verifica el contacto de los sólidos. En archivos sin etiquetas reconoce una pila geométricamente inequívoca de dos hojas y una capa media claramente más delgada. Los índices de simulación CAD son nominales: 1.52 para el vidrio y 1.50 para la interlámina. La construcción configurada por CLI sigue disponible con `simular.py --step ... --cad-config ...`.

La adquisición CAD web adapta la cuadrícula a la extensión de la proyección común de los sólidos. Para el parabrisas pasó de 13 × 19 a 21 × 31. Se simula un barrido previo de localización gruesa, con el brazo de referencia calibrado en pasos de 8 mm de camino óptico. El CSV conserva la posición de referencia por píxel y el espectro. El inverso estima el retardo local a partir de la señal y suma la referencia calibrada para colocar los puntos en el mismo sistema de alturas.

El ingreso manual usa un dominio rectangular inicialmente y permite elegir una elipse. El ajuste de **Ruido de medición** está disponible en la entrada manual y en la carga de STEP. Añade ruido gaussiano independiente, con media cero y desviación estándar σ en unidades de intensidad normalizada, a las muestras espectrales. Con σ = 0 se simula una señal sin ruido aleatorio de intensidad. La semilla repite la realización con los mismos parámetros y el CSV declara σ en la calibración. Para estudiar sensibilidad, mantén fija la geometría y compara la cobertura, el residuo y la incertidumbre de varias corridas. En terminal se puede fijar el mismo ajuste con `simular.py --noise-std 0.003 --seed 17` junto con los argumentos de escena y salida.

Cada interfaz se exporta como un objeto separado en el OBJ. El mallado acepta triángulos de borde apoyados en tres vértices válidos. El visor permite aislar interfaces y separarlas en pantalla. **Altura automática** muestra el relieve con una ampliación vertical de hasta 10×. El indicador muestra el factor aplicado a la selección actual. Al desactivarlo se recupera la escala uniforme. La malla descargada conserva las coordenadas medidas. En **Calidad** se puede inspeccionar el estado de cada punto, el residuo espectral relativo y la incertidumbre axial por interfaz. La incertidumbre depende del modelo de señal y de la calibración y se distingue del error de interpolación entre puntos.

El ensayo sintético sobre el STEP del parabrisas recuperó 509 puntos válidos en las cuatro interfaces. La malla tiene 930 caras por interfaz. Al comparar los mismos 154 puntos intermedios contra el CAD, el mayor RMSE por interfaz de la malla bajó de 0.433 a 0.115 mm. El de las funciones ajustadas pasó de 0.107 a 0.047 mm. [Métricas de la cuadrícula nueva](runs/cad_detalle/reconstruccion/metrics.json) · [Comparación en puntos comunes](runs/cad_detalle/reconstruccion/comparacion.json)

### Compartir un resultado como HTML

Después de reconstruir, el botón **Descargar HTML** guarda un solo archivo con la vista 3D, Calidad, Espectro cuando está disponible y los datos del vidrio. Quien lo reciba puede abrirlo con doble clic, incluso sin conexión. Para generar una copia de una reconstrucción anterior, ejecuta `python -m optica export-html <carpeta_del_resultado> --output resultado.html`. El HTML sirve para explorar el resultado exportado. La construcción y la reconstrucción de otros archivos usan la página local y los programas Python.

### Interfaz de escritorio

```powershell
python -m optica gui
```

La primera pestaña permite editar un laminado de ejemplo o cargar otro JSON, elegir el muestreo, generar la pantalla y pasarla a la segunda pestaña. La segunda también puede abrir directamente una pantalla existente. Permite elegir priors públicos y muestra índices por capa, espesores axiales medianos y figuras de superficies, espectro y calidad. La carpeta de salida se puede abrir desde Windows. Si se deja en blanco, se crea una carpeta nueva bajo `runs`.

Los programas pueden ejecutarse por separado con los mismos parámetros que la interfaz.

```powershell
python simular.py --laminate configs/laminado_manual.json --spectral configs/spectral.json --output runs/manual --seed 318 --csv
python reconstruir.py runs/manual/pantalla.csv --priors configs/spatial_unknown.json --output runs/manual_inverso --plots --max-local-deviation-mm 0.25
```

El JSON manual describe la función del frente y una función de espesor **axial** por capa. Cada capa declara su índice real para la simulación. En cada eje, las coordenadas se normalizan respecto al centro y al semiancho de la cuadrícula. Un coeficiente `polynomial_mm[i][j]` multiplica `u**i * v**j`. Cada armónico suma `amplitude_mm * sin(u_rad*u + v_rad*v + phase_rad)`. Las interfaces se calculan sumando los espesores al frente. El dominio manual admite rectángulo o elipse. Las funciones Python mediante `--provider` permiten describir otras formas y máscaras dentro del modelo axial. Cargar un STEP directamente requiere el importador geométrico de la etapa C y separar las interfaces físicas de los cuerpos y contactos del ensamblaje.

Para escribir la función directamente, use un campo como `"front": {"expression_mm": "2.1 + 0.8*u**2 + 0.2*u*v + 0.1*sin(2*v)"}`. La misma sintaxis funciona dentro de `thickness`. Las expresiones admiten `x,y` en mm, `u,v` normalizados, `pi`, aritmética y `sin`, `cos`, `tan`, `sqrt`, `abs`, `exp`, `log`.

La pantalla representa intensidad espectral reflejada interferida con una referencia, medida por posición y por longitud de onda. En el intercambio CSV, `pantalla.csv` contiene `iy,ix,ik,intensidad_interferometrica` en ese orden, con índices enteros de base cero y filas ordenadas por `(iy,ix,ik)`. `pantalla.json` debe viajar con el mismo nombre base y contiene los ejes calibrados, la máscara y los metadatos instrumentales. Los datos de verdad generados por el simulador quedan en `truth.h5`. Para cubos grandes conviene usar `measurement.h5` como pantalla, ya que Excel tiene un límite de filas. `measurement.csv`, que ya producía el caso plano, sigue siendo una exportación de dos columnas para inspección; para invertir desde CSV se usa el formato `pantalla.csv`.

El inverso entrega `parametros.json` con índices y estadísticos de espesor por capa, `reconstruction.h5` con mapas completos, `surface_functions.json` con las funciones evaluables y `surfaces.obj` con la malla. Las funciones y la malla requieren una cuadrícula con celdas observadas. Una medición puntual permite estimar la columna, pero por sí sola no determina la extensión ni la curvatura lateral. Con `--plots` se guardan `surfaces.png`, `spectral_fit.png` y `quality.png`, según lo observable.

`mapa_calidad.csv` informa el estado, residuo e incertidumbre por píxel. Una muestra ausente o ilegible marca su columna como `invalid_spectrum` y permite seguir con las demás. Los picos ausentes o ambiguos y las incompatibilidades espectrales tienen estados propios. `--max-local-deviation-mm` activa una alerta de forma: compara cada interfaz con la altura interpolada entre vecinos válidos situados a lados opuestos. El umbral se elige según la curvatura y el paso espacial esperados. Una alerta conserva los datos para revisión porque una variación real y un error de medición pueden producir el mismo cambio local. Los sesgos coherentes de calibración, como un desplazamiento global de referencia, pueden pasar la comprobación espectral.

El ejemplo `intercambio_demo` se ejecutó con el laminado manual y recurrió al CSV como única fuente espectral del inverso. Reconstruyó 29 de 29 columnas, con error absoluto máximo de índice de 3.27 × 10⁻⁵ y RMSE máximo de altura de 3.12 × 10⁻⁵ mm. El ajuste matemático alcanzó un RMSE máximo de 7.78 × 10⁻⁵ mm en 16 puntos medios dentro de celdas reconstruidas. [Pantalla](intercambio_demo/medicion/pantalla.csv) · [Calibración](intercambio_demo/medicion/pantalla.json) · [Métricas](intercambio_demo/reconstruccion/metrics.json) · [Superficies](intercambio_demo/reconstruccion/surfaces.png) · [Calidad](intercambio_demo/reconstruccion/quality.png)

## Instalación y ejecución

Entorno verificado en Windows con Python 3.14.2. Las versiones de las dependencias están en `requirements.txt`. Ejecutar desde la carpeta del proyecto. En VS Code se puede seleccionar `.venv\Scripts\python.exe` como intérprete.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m pytest -q tests
```

Los comandos siguientes usan `python` del entorno instalado. Cada ejecución crea un directorio nuevo. Para repetirla, elegir otro nombre de salida. La semilla fija el ruido gaussiano aditivo cuando la calibración declara `noise_std > 0`.

```powershell
python -m optica simulate --case plano --spectral configs/spectral.json --output runs/plano --seed 318
python -m optica invert runs/plano/measurement.h5 --priors configs/planar_unknown.json --output runs/A --plots
python -m optica validate runs/A/reconstruction.h5 --truth runs/plano/truth.h5 --output runs/A/metrics.json

python -m optica simulate --case curvo --spectral configs/spectral.json --output runs/curvo --seed 318
python -m optica invert runs/curvo/measurement.h5 --priors configs/spatial_known.json --output runs/B_conocidos --plots
python -m optica invert runs/curvo/measurement.h5 --priors configs/spatial_unknown.json --output runs/B_conjunto --plots
python -m optica validate runs/B_conocidos/reconstruction.h5 --truth runs/curvo/truth.h5 --functions runs/B_conocidos/surface_functions.json --output runs/B_conocidos/metrics.json
python -m optica validate runs/B_conjunto/reconstruction.h5 --truth runs/curvo/truth.h5 --functions runs/B_conjunto/surface_functions.json --output runs/B_conjunto/metrics.json
```

`curvo_ruido` conserva la escena de `curvo` con ruido de intensidad σ = 0.003. Para repetir el control de invisibilidad, ejecutar `sin_contraste` con el prior de A. El validador devuelve código 1 cuando el caso no alcanza las puertas de aceptación. La salida de inversión conserva el diagnóstico aun si faltan picos o quedan sin identificar los índices. Conviene consultar `diagnostics.json` antes de utilizar un resultado.

## Programas y contratos

| Programa | Entradas y trabajo | Salidas |
|---|---|---|
| `optica.forward` / `simulate` | Caso incorporado o proveedor `--provider modulo:funcion`, JSON de banda (`lambda_min_nm`, `lambda_max_nm`, `samples`), `--seed`, destino. Muestrea interfaces y simula el apilamiento exacto por columna. | `measurement.h5`, `truth.h5`, `generation.json`. En A también `measurement.csv` con `longitud_onda_nm,intensidad_interferometrica` y `calibration.json`. |
| `optica.optics` | `fresnel(n_i,n_t)`, `reflection(k, gaps, indices)`, `intensity(k, q, indices, L_ref, A_ref)`. El vector de índices incluye ambos medios exteriores. `gaps` contiene incrementos de camino óptico de ida y vuelta. | Amplitudes Fresnel, reflexión compleja y espectro real. |
| `optica.data` | Abre medición HDF5 versión 1 en modo lectura y valida unidades, coordenadas, calibración y forma. Lee un espectro por vez. | Ejes, calibración y vista del cubo, con interpolación cúbica al k uniforme para FFT cuando se requiere. |
| `optica.delays` | Recibe calibración, priors y un espectro. Retira el fondo, estima la banda lateral con Hann y FFT, detecta por prominencia y asocia cadenas en orden. | Retardos, amplitudes complejas corregidas por el origen de k, incertidumbre de ruido blanco aproximada y prominencia relativa al umbral. Devuelve un estado cuando no hay asociación defendible. |
| `optica.inverse` / `invert` | HDF5 de medición, JSON de priors, destino y `--calibration-columns` (5 por defecto). Estima o toma índices independientes. Genera mapas con control por residuo espectral. | `reconstruction.h5`, `diagnostics.json`, `inversion.json`, funciones y OBJ cuando hay celdas válidas. Con `--plots` guarda figuras PNG. |
| `optica.surfaces` | Ajusta un polinomio de grado 0–5 para el frente y para el logaritmo de cada espesor axial. Selecciona grado con una partición espacial y reajusta con todos los puntos válidos. | `surface_functions.json` con coeficientes, dominio de celdas, unidades y transformación. `surfaces.obj` contiene interfaces abiertas identificadas, coordenadas en mm y caras solo donde las cuatro esquinas son válidas. `evaluate(model,x,y)` devuelve alturas o NaN fuera del dominio. |
| `optica.validate` / `validate` | HDF5 de reconstrucción, `--truth`, destino JSON y `--functions` opcional. | Métricas de índices, altura, espesor axial, retardos, cobertura, residuos, cruces y ajuste en coordenadas reservadas. Guarda tiempo y pico de memoria residente del proceso si existen los registros CLI. |
| `optica.plots` | HDF5 de reconstrucción. | Espectro y residuo de una columna válida, superficies 3D y mapa de RMSE espectral. |

`--provider` llama a una función local sin argumentos que devuelve `(x_mm, y_mm, surfaces, domain, indices, calibration)`. `surfaces` es una secuencia ordenada de funciones vectorizadas `z_j(x,y)` en mm. `domain(x,y)` devuelve la máscara común. `indices` contiene aire, un índice por capa y aire. `calibration` es una instancia de `optica.data.Calibration`. El mismo contrato admite una o más capas, con la topología especificada en los priors. La etiqueta `axial_normal_lossless_v1` declara la modalidad física. Un conjunto de datos con otra modalidad se rechaza al cargarlo.

### Calibración, priors y archivos

- `measurement.h5` almacena `I[ny,nx,nk]` en `float32`, `x_mm`, `y_mm`, `k_rad_mm`, `lambda_nm` y máscara booleana `valid`. El atributo `calibration` contiene referencia absoluta `reference_mm`, amplitud real positiva `reference_amplitude`, incertidumbre de referencia `reference_std_mm`, desviación de ruido blanco en intensidad `noise_std`, modelo, iluminación y detección. El esquema usa ejes crecientes y k tiene que ser coherente con λ en vacío. La rama admitida es L_ref mayor que los caminos primarios, con su banda por encima de la autocorrelación primaria y por debajo de Nyquist. El mayor paso de k limita el Nyquist si el muestreo original es irregular.
- Los **priors** contienen `layer_groups`, `index_bounds`, `front_path_mm` para q₀, `gap_paths_mm` para cada incremento 2nd, `min_primary_field` en amplitud de campo y `max_relative_spectral_rmse` referido a A_ref². Para modo conocido agregar `known_indices` y `known_index_std`. Agrupar materiales impone igualdad entre capas con la misma etiqueta. Los rangos incluidos son cotas ilustrativas del montaje y de la clase de laminado. `spatial_known.json` representa una calibración material ideal independiente en este control sintético.
- `truth.h5` contiene índices, alturas, retardos, espesores y máscara verdadera, condiciones de simulación y semilla. Para casos espaciales guarda las alturas verdaderas en puntos medios reservados, sin espectros asociados. El generador escribe la verdad. El validador la lee explícitamente.
- `reconstruction.h5` contiene `q_mm`, `Z_mm`, `thickness_axial_mm`, `indices` por medio, `group_indices`, `index_covariance`, `q_std_mm`, `Z_std_mm`, `thickness_std_mm`, máscaras, `confidence`, `status`, RMSE espectral bruto (`spectral_rmse_relative`) y RMSE de consistencia (`spectral_check_rmse_relative`). Conserva espectro, modelo y vector de residuos para una columna diagnóstica. Los mapas geométricos de píxeles rechazados contienen NaN y su motivo se guarda en `status`. El HDF5 se lee y escribe por espectro. Se mantiene en memoria un subconjunto pequeño de espectros durante el ajuste conjunto, más los mapas y el espacio de trabajo FFT.

### Alcance físico y criterios

El núcleo supone materiales homogéneos, isotrópicos, transparentes y no dispersivos, iluminación y colección axial ideal y una referencia calibrada en el mismo modo. Usa campos Fresnel con signo y reflexiones múltiples exactas para la pila plana. En B la misma recurrencia se aplica localmente. La diferencia de alturas es espesor axial. La colección angular, difracción, espesor normal, dispersión, trazado oblicuo y geometrías con múltiples intersecciones quedan fuera de A y B.

En A la amplitud compleja orienta los índices iniciales y dos arranques refinan el espectro completo con la parametrización en caminos ópticos e índices. B ajusta índices compartidos y caminos locales en columnas seleccionadas; las alturas de todas las columnas se calculan con posiciones de picos. La interpolación sub-bin mejora la localización de picos aislados. La resolución física sigue fijada por el ancho de banda. La fase se usa en el ajuste espectral de materiales. La reconstrucción espacial por fase desenvuelta queda para una extensión posterior.

Las cadenas de picos se evalúan con rangos, amplitudes, prominencia y consistencia espectral. Un pico débil, solapado o ambiguo puede perderse. Las reflexiones múltiples pueden invadir una banda primaria, especialmente con otros contrastes o espesores; revisar el diagnóstico y ajustar la adquisición para esos casos. La SVD, las correlaciones y los perfiles de coste de A evalúan identificabilidad local, condicionada a la asociación de picos, a los arranques y a las cotas. La incertidumbre combina aproximaciones de ruido blanco, incertidumbre de índice y error común declarado para la referencia. Los valores ideales pueden dar desviación nula de ruido. La calibración sesgada, el error de modelo y las asociaciones alternativas pueden dominar esa estimación.

La aceptación usa los umbrales del documento maestro para índices, alturas, espesores y cobertura. También requiere cero cruces y un RMSE espectral de consistencia máximo de 0.005 o hasta 1.5 veces el ruido relativo declarado si es mayor. Si el ruido declarado explica un posible exceso del residuo bruto, se comprueba el espectro con un ajuste de retardos acotado por cuatro desviaciones típicas estimadas y por una fracción de la longitud de onda. Las alturas conservan los retardos extraídos por FFT. El error de las funciones en puntos reservados y el RMSE bruto se reportan aparte. [Plan](PLAN.md) · [Resultados ejecutados](RESULTADOS_AB.md)
