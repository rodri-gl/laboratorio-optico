# Reconstrucción óptica de laminados transparentes

**Documento maestro del proyecto | Marco teórico y especificación para Codex**  
Versión 1.0 · 3 de diciembre de 2026

## 1. Propósito, alcance y pregunta de investigación

Desarrollar y validar un sistema computacional de ingeniería inversa capaz de reconstruir las propiedades ópticas y la geometría de un laminado transparente a partir de mediciones interferométricas. El parabrisas es un caso de aplicación y validación, no una restricción del algoritmo. Se busca admitir superficies libres, asimétricas, con curvatura y espesor variables, sin imponer una forma parabólica, esférica ni un radio conocido.

La pregunta central es: ¿en qué condiciones un conjunto de mediciones espectrales de reflexión, resueltas espacialmente, contiene información suficiente para recuperar los índices de refracción y las interfaces de un laminado? Se estudiará la identificabilidad, no se presupone que toda geometría sea recuperable con una sola medición.

El caso base es aire | vidrio exterior | PVB | vidrio interior | aire. Hay tres capas materiales, pero cuatro interfaces ópticas S₀, S₁, S₂ y S₃. Inicialmente ambos vidrios comparten índice n_g y el PVB tiene índice n_p. El diseño deberá permitir más capas y distintos materiales sin reescribir el núcleo físico. Los resultados requeridos son índices, mapas de espesores, superficies 3D, funciones matemáticas evaluables y métricas de error e incertidumbre.

**Alcance de “arbitrarias”.** En la primera versión espacial se admiten superficies suaves representables como z_j(x,y) sobre una región común, sin cruces y con espesor positivo. Para superficies con pliegues, voladizos o múltiples intersecciones por rayo se requiere una representación paramétrica por parches o mallas, trazado general y posiblemente múltiples vistas. Ningún algoritmo debe inventar superficies donde no existan datos observables. No se promete reconstrucción universal de geometrías ocultas, discontinuas o con reflexión fuera de la apertura de colección.

El trabajo se divide en dos líneas: ChatGPT desarrolla y documenta los fundamentos, hipótesis, derivaciones y criterios físicos; Codex implementa, prueba y documenta el software. La construcción experimental, el diseño final de instrumentación y la validación sobre mediciones reales constituyen etapas posteriores; las pruebas sintéticas no acreditan por sí mismas exactitud experimental.

## 2. Arquitectura científica: dos problemas complementarios

**Modelo directo:** geometría conocida (funciones, malla o CAD) + propiedades ópticas + configuración de iluminación/detección → simulación de propagación → mediciones sintéticas de intensidad. La geometría de referencia se conserva en un archivo de verdad separado, exclusivamente para validación.

**Modelo inverso:** mediciones y calibración instrumental + información previa independiente y declarada → extracción de retardos y amplitudes → estimación de índices → reconstrucción de interfaces → ajuste de funciones y visualización 3D. La verdad sintética y el CAD nunca son entradas del inverso de validación ciega.

La etapa inicial usa **interferometría espectral de reflexión** para recuperar índices y espesores de un laminado plano desde I(λ). La extensión utiliza **interferometría espectral de reflexión resuelta espacialmente**, I(x,y,λ), y posteriormente sensibilidad a fase. No son dos principios físicos incompatibles: el segundo generaliza el primero incorporando información lateral. Shack–Hartmann queda como alternativa complementaria, no como requisito: por sí solo no discrimina reflejos de varias profundidades.

La pantalla de datos no es una fotografía ordinaria. Es un cubo de intensidades espectrales con coordenadas calibradas. Puede adquirirse conceptualmente mediante cámara y fuente sintonizable, o mediante barrido espacial y espectrómetro. En la versión inicial x,y identifican columnas axiales de la muestra; en el modelo general son coordenadas de detector y deben relacionarse con la muestra mediante la óptica de formación de imagen.

## 3. Fundamentos teóricos: propagación y Fresnel

En medios isotrópicos, homogéneos, no magnéticos, sin absorción y con índice constante, una onda monocromática satisface la ecuación de Helmholtz:

$$\nabla^2 U+n^2 k_0^2U=0,\qquad k_0=2\pi/\lambda_0,\qquad k=nk_0.$$

Se adopta la convención temporal exp(−iωt). El camino óptico de una trayectoria γ es

$$L_\gamma=\int_\gamma n(\mathbf r,\lambda_0)\,ds=\sum_l n_l\ell_l,$$

para segmentos en materiales homogéneos. La fase acumulada es k₀Lγ. En una capa plana de espesor d, a incidencia normal, el camino óptico adicional de ida y vuelta es 2nd. Un índice mayor implica menor velocidad de fase y mayor número de onda a frecuencia fija.

A incidencia normal, para amplitudes de campo eléctrico (medios transparentes):

$$r_{ij}=\frac{n_i-n_j}{n_i+n_j},\quad t_{ij}=\frac{2n_i}{n_i+n_j},\quad R=|r|^2,\quad T=\frac{n_j}{n_i}|t|^2.$$

Se cumple R+T=1 para medios sin pérdidas. Para una reflexión frontal aislada y calibrada, n_j=n_i(1−r_ij)/(1+r_ij). Se necesita el signo o la fase del coeficiente, no únicamente su magnitud. La amplitud efectiva de una reflexión interna incluye todas las transmisiones de ida y regreso: a₁=t₀₁ r₁₂ t₁₀, por ejemplo. En el modelo general también intervienen la apertura, propagación, polarización y respuesta instrumental.

Para n_g=1.50, n_p=1.48, la reflectancia aire–vidrio es 4 %, mientras vidrio–PVB es aproximadamente 0.00450 %. Esta diferencia dificulta detectar las interfaces internas. Si n_g=n_p, esas fronteras no tienen contraste óptico y su posición no puede recuperarse mediante esta modalidad ideal de reflexión.

### Reflexión multicapa exacta en geometría plana

Numerar los medios desde 0 hasta 4 y las interfaces desde 0 hasta 3; d₁,d₂,d₃ son espesores. La reflexión compleja total, con reflexiones múltiples, se obtiene mediante la recurrencia

$$\rho_3=r_{34},\qquad \rho_j=\frac{r_{j,j+1}+\rho_{j+1}\exp(2ik_0 n_{j+1}d_{j+1})}{1+r_{j,j+1}\rho_{j+1}\exp(2ik_0 n_{j+1}d_{j+1})},\quad j=2,1,0.$$

ρ₀ es el campo reflejado normalizado en la interfaz frontal. Esta recurrencia es apropiada para capas planas paralelas a incidencia normal; aplicarla por columna a superficies curvas es una aproximación local axial, no un trazado exacto.

## 4. Interferometría espectral y extracción de información

Con una referencia de amplitud conocida A_ref y camino óptico L_ref, la intensidad del laminado plano es

$$I(k_0)=|A_{ref}e^{ik_0L_{ref}}+\rho_0(k_0)|^2.$$

En la aproximación de reflexiones primarias, el campo de muestra se expresa como suma de a_j exp(ik₀q_j), donde q_j es el camino óptico acumulado hasta la interfaz y de regreso al plano común. La intensidad contiene un fondo, términos muestra–muestra y términos referencia–muestra. Cada término cruzado produce oscilaciones del tipo cos(k₀ΔL+φ).

$$\widetilde I(Q)=\int I(k_0)e^{-ik_0Q}\,dk_0.$$

En la idealización de ancho de banda infinito, una oscilación genera deltas en ±ΔL. Con banda finita aparecen picos de anchura determinada por la ventana. La posición informa sobre el camino óptico; la amplitud compleja contiene información de Fresnel, solo después de aislar y calibrar los términos cruzados. No se debe identificar automáticamente todo máximo con una interfaz: hay reflexiones múltiples y autocorrelación.

Para una rama con L_ref>q_j, el máximo positivo primario se encuentra en Q_j=L_ref−q_j; se recupera q_j=L_ref−Q_j. La componente compleja en Q negativo corresponde al término E_muestra E_ref*, según esta convención. Al aislarla y multiplicar por exp(ik₀L_ref)/A_ref se recupera el campo (con efectos de ventana). Verificar signo y conjugación con una reflexión sintética conocida.

La FFT requiere muestreo uniforme en k₀, no en λ. Con N muestras y paso δk, Q=2π·fftfreq(N,δk), en mm si k₀ está en rad/mm. La escala de resolución en camino óptico es 2π/Δk_banda; el máximo no ambiguo es π/δk. El zero-padding interpola la cuadrícula espectral, no mejora la resolución física.

**Configuración inicial reproducible:** λ=800–900 nm en vacío; N=20 001; L_ref=40 mm; A_ref=1; n_g=1.50, n_p=1.48; d=(2.00, 0.76, 2.00) mm. Para z₀=0, q=(0,6,8.2496,14.2496) mm y Q=(40,34,31.7504,25.7504) mm. Resolución característica ≈7.2 µm de camino óptico y límite de Nyquist ≈72 mm. Las franjas más rápidas tienen periodo cercano a 0.016 nm a 800 nm; la resolución espectral real del instrumento debe ser compatible, no basta con el número de muestras.

Estos parámetros son un caso de prueba, no límites universales. Para una geometría con mayor sag se debe recalcular la banda, el muestreo, la referencia y el rango de caminos ópticos. La separación de las ramas principales no garantiza separación de todas las reflexiones múltiples. Puede estudiarse una referencia anterior a todos los caminos de muestra o detección compleja por desplazamientos de fase, sin asumir que una opción funciona en cualquier montaje.

### Estimación conjunta de índices y espesores

En el plano, las diferencias q_j−q_{j−1}=2n_jd_j fijan productos ópticos, no n y d por separado. Las amplitudes Fresnel calibradas proporcionan información adicional. Usar retardos de Fourier como inicialización, inferir índices con amplitudes y ajustar el espectro mediante mínimos cuadrados. Se recomienda parametrizar inicialmente por p_j=2n_jd_j e índices, para reducir correlaciones y evitar mínimos locales de fase. Después recuperar d_j=p_j/(2n_j). Los límites de búsqueda deben provenir de conocimiento independiente, no de la verdad sintética.

## 5. Extensión espacial y reconstrucción de superficies

El modelo axial inicial utiliza un plano de referencia fijo en aire y una coordenada z creciente hacia la muestra. Para cuatro interfaces z_j(x,y):

$$q_0=2z_0,\qquad q_j=q_{j-1}+2n_j(z_j-z_{j-1}),\quad j=1,2,3.$$

Aquí (n₁,n₂,n₃)=(n_g,n_p,n_g). Cada columna tiene espesores locales d_j(x,y)=z_j−z_{j−1}. El modelo directo evalúa la recurrencia multicapa con estos espesores y agrega la fase de propagación exterior exp(2ik₀z₀). La medición espacial resulta:

$$I(x,y,k_0)=|A_{ref}e^{ik_0L_{ref}}+e^{2ik_0z_0(x,y)}\rho_0(x,y,k_0)|^2.$$

La FFT se aplica solo a lo largo del eje espectral de cada píxel. Una vez identificados los cuatro picos primarios, se invierte la relación:

$$z_0=q_0/2,\qquad z_j=z_{j-1}+\frac{q_j-q_{j-1}}{2n_j}.$$

Es indispensable una referencia absoluta calibrada para recuperar la altura global. Si únicamente se conocen diferencias, queda una traslación indeterminada. Los mapas de diferencia z_j−z_{j−1} representan espesor axial; para espesor normal se debe intersectar la normal de una interfaz con la siguiente y registrar ambigüedades.

### Sensibilidad a fase

La fase de la contribución compleja aislada, evaluada a un k_c común y con corrección de fase instrumental, cumple Δφ=k_cΔq bajo hipótesis no dispersivas. En aire, para una reflexión normal, Δz=λ_cΔφ/(4π). Se debe utilizar una referencia espectral común; la fase de un bin FFT bruto depende del origen de k, del bin y de la ventana, y no equivale automáticamente a k_cq. La fase es periódica: combinar estimación gruesa, seguimiento espacial, ajuste de fase espectral y desenvolvimiento cuando proceda. Si hay dispersión, la posición de los picos mide retardo de grupo (n_grupo=n−λ dn/dλ), mientras la fase usa el índice de fase. No confundir sensibilidad submicrométrica con exactitud real.

El primer algoritmo espacial se limitará a posiciones de picos; incorporar fase únicamente después de validar esta base. El ajuste de funciones podrá usar splines tensoriales, B-splines, polinomios normalizados o parches paramétricos. No se impondrá simetría ni curvatura común. Seleccionar complejidad mediante error en puntos reservados y regularización; evitar extrapolar fuera de la máscara observada.

## 6. Generalización: CAD y trazado óptico

Se requieren dos proveedores de geometría intercambiables: funciones analíticas/paramétricas definidas por el usuario, y geometrías CAD (STEP/STP; mallas trianguladas opcionales). El CAD puede representar superficies B-spline o NURBS:

$$\mathbf S(u,v)=\frac{\sum_{ij}N_{i,p}(u)M_{j,q}(v)w_{ij}\mathbf P_{ij}}{\sum_{ij}N_{i,p}(u)M_{j,q}(v)w_{ij}}.$$

Extraer grados, nudos, pesos, puntos de control, dominios recortados, transformaciones de ensamblaje y orientación. No es obligatorio ajustar una función global antes del trazado. Un kernel como OpenCASCADE/OCP puede resolver intersecciones de rayos con caras recortadas. Los nombres CAD no son una regla universal de identificación de materiales; ofrecer selección explícita de sólidos o manifiesto de materiales.

Un rayo tiene origen r₀ y dirección unitaria u. La intersección se obtiene resolviendo r₀+t u=S(u_s,v_s), con t positivo y dentro del dominio de la cara. Elegir la intersección válida más próxima. La normal se obtiene normalizando S_u×S_v, orientada hacia el medio incidente. Reflexión: u_r=u_i−2(u_i·n̂)n̂. Para refracción, con η=n_i/n_t y c_i=−n̂·u_i:

$$c_t=\sqrt{1-\eta^2(1-c_i^2)},\qquad \hat{\mathbf u}_t=\eta\hat{\mathbf u}_i+(\eta c_i-c_t)\hat{\mathbf n}.$$

Si el radicando es negativo ocurre reflexión interna total. Los coeficientes de Fresnel a incidencia oblicua distinguen polarizaciones s y p; implementar sus convenciones vectoriales, fases y balance energético. Para s, r_s=(n_i cosθ_i−n_t cosθ_t)/(n_i cosθ_i+n_t cosθ_t); para p, con la base convencional p, r_p=(n_t cosθ_i−n_i cosθ_t)/(n_t cosθ_i+n_i cosθ_t). Los signos en incidencia normal dependen de la orientación de la base; transportar polarización consistentemente.

El trazador debe conservar trayectorias, medio actual, longitud óptica, amplitud compleja y polarización. Generar ramas reflejadas y transmitidas; empezar por reflexiones primarias y extender a múltiples con límites de orden/energía y prueba de convergencia. Evitar auto-intersecciones numéricas mediante tolerancias coherentes con las unidades. Las caras coincidentes de dos sólidos adyacentes representan una sola transición física, no dos interfaces con aire ficticio. Verificar continuidad y posibles huecos reales.

La óptica de detección es parte del modelo: apertura, pupila, magnificación, plano de detección, resolución de píxel, campo de referencia y solapamiento espacial/polarización. Solo sumar coherentemente campos que llegan al mismo modo/píxel y son coherentes; integrar intensidad según respuesta del detector. Un rayo geométrico aislado no proporciona irradiancia correcta sin pesos de muestreo, transporte de amplitud y colección. Para geometrías con difracción importante, incorporar propagación ondulatoria (espectro angular u otro modelo) o declarar fuera de alcance.

En el modelo general q_j no es necesariamente el doble de una distancia axial. El trazado debe calcular el camino completo de ida y retorno al detector; no forzar que una reflexión vuelva por el mismo trayecto. La inversión general requiere comparar medición y simulación con geometría parametrizada, posiblemente múltiples vistas o iluminaciones para cubrir zonas no observables. No convertir retardos a alturas con la fórmula axial fuera de su dominio de validez.

## 7. Caso de estudio CAD: parabrisas

Archivo proporcionado: `CADsocio formador optica IFI (1).stp`. La inspección textual realizada para este documento confirma el formato STEP AP214 exportado desde CATIA, 52 368 557 bytes, 13 entidades MANIFOLD_SOLID_BREP y 6 855 apariciones de B_SPLINE_SURFACE_WITH_KNOTS. Se identificaron 68 entidades ADVANCED_FACE con cada uno de los nombres siguientes: `HUD_Aussenscheibe_TL957_Theorie`, `HUD_A-PVB-Folie_TL957_Theorie`, `HUD_Innenscheibe_TL957_Theorie`. Los nombres sugieren vidrio exterior, PVB y vidrio interior, respectivamente.

La inspección textual no sustituye la importación geométrica: aún no se han verificado las unidades efectivas del ensamblaje, transformaciones, conectividad de sólidos, coincidencia de las caras de contacto, normales, espesores ni funciones particulares del parabrisas. Codex deberá cargar el STEP con un kernel, verificar esos aspectos y aislar los cuerpos mediante selección configurable. Generar un inventario de cuerpos y caras, cajas envolventes, áreas, calidad de malla, visualización y una región común válida para la prueba axial. Luego ampliar a trazado oblicuo y múltiples vistas. No usar los coeficientes CAD como priors ocultos del inverso.

## 8. Estado real de los prototipos anteriores

Se revisaron los archivos `modelo_directo_interferometro_40mm.py`, `modelo_inverso_fourier.py`, `directo_3d.py` e `inverso_3d.py` disponibles. El directo plano guarda un CSV con longitud de onda e intensidad, y usa recurrencia multicapa y referencia de 40 mm. El inverso plano combina FFT, filtrado de una banda lateral y ajuste complejo; usa cotas ilustrativas y un valor inicial de PVB. Sus comentarios sobre signos FFT no son completamente consistentes con la convención matemática, por lo que deben auditarse junto con el filtrado y selección de picos.

El CSV de resultados previo contiene n_g=1.49394353608, n_p=1.47447855736, d₁=2.00782499274 mm, d₂=0.763419850569 mm, d₃=2.00754146485 mm y RMSE de intensidad=0.0588850927039. Son resultados archivados, no una nueva ejecución ni prueba de convergencia óptima. La primera etapa todavía requiere validación sistemática de índices, ajuste y unicidad.

El directo 3D simula una malla de 51×51, curvatura parabólica de 1000 mm en ambos ejes y espesores constantes. El inverso 3D tiene índices fijos y ventanas de búsqueda centradas en los retardos nominales; admite un sag frontal específico. No recupera índices simultáneamente ni geometrías arbitrarias, y no exporta aún una función general. Comparando los NPZ archivados de geometría y reconstrucción se obtuvieron RMSE de 0.522, 0.191, 1.284 y 0.441 nm para las cuatro interfaces. Esto acredita concordancia numérica de esos archivos bajo hipótesis ideales y priors estrechos, no precisión experimental ni generalización. No se reejecutaron los programas para este documento.

## 9. Especificación de implementación para Codex

Desarrollar un proyecto Python modular, ejecutable desde VS Code/Windows y mediante línea de comandos. No depender de rutas absolutas ni del nombre de un parabrisas. Usar NumPy, SciPy, Matplotlib, pytest; HDF5/h5py para cubos grandes; incorporar OCP/CadQuery o alternativa verificada como dependencia opcional. Documentar versiones y configuración reproducible; separar entorno CAD si lo exige la compatibilidad de bibliotecas. No instalar dependencias no disponibles sin informar.

Estructura propuesta (adaptable con justificación):

- `geometry/`: contrato de superficies, funciones analíticas, splines, importador STEP, máscaras, intersecciones y normales.
- `optics/`: materiales, Fresnel, Snell, recurrencia multicapa, ray tracing, detección e interferometría.
- `forward/`: generador plano, espacial axial y trazador general; exportación de mediciones.
- `inverse/`: FFT, detección/asociación de picos, estimación de índices, recuperación de superficies, ajuste y diagnóstico de identificabilidad.
- `io/`: esquema de datos, validación, unidades, formatos HDF5/NPZ/CSV; `visualization/`: gráficos y exportación de superficies.
- `tests/`: pruebas unitarias, integración, regresión, casos ciegos; `configs/`: configuraciones declarativas; `README.md`: instrucciones, comandos y limitaciones.

Interfaz común de geometría: evaluar puntos y normales; intersección con rayo; dominio/máscara; medio a cada lado; límites espaciales; exportación de representación matemática. Para superficies gráficas usar z(x,y); para CAD general usar S(u,v) por parches. La topología y las etiquetas de medios deben venir de una configuración, no de supuestos sobre nombres.

Contratos de funciones sugeridos: `simulate(config, geometry, materials) -> Measurement`; `estimate_delays(measurement, priors) -> DelayMaps`; `estimate_indices(measurement, delays, priors) -> MaterialEstimate`; `reconstruct(measurement, calibration, priors) -> Reconstruction`; `fit_surfaces(reconstruction, representation) -> SurfaceModel`; `validate(reconstruction, truth) -> Metrics`. El validador es el único módulo autorizado a leer la verdad sintética. En el modo de índices conocidos, indicarlo explícitamente en las salidas; en modo desconocido, recuperarlos o declarar no identificabilidad.

### Contrato de archivos

| Archivo | Contenido obligatorio |
|---|---|
| `measurement.h5` (o NPZ pequeño) | `I[ny,nx,nk]`, `x_mm[nx]`, `y_mm[ny]`, `k_rad_mm[nk]`, `lambda_nm[nk]`, máscara válida y unidades; metadatos de calibración, referencia, iluminación, detección y ruido conocido. |
| `measurement.csv` (modo plano) | `longitud_onda_nm,intensidad_interferometrica`; calibración en archivo separado. |
| `truth.h5` | Geometría real, índices, espesores y configuración de simulación; solo para validación. |
| `reconstruction.h5` | `q_mm[n_interfaces,ny,nx]`, `Z_mm[...]`, `thickness_axial_mm[...]`, índices estimados, incertidumbre, máscaras, confianza y residuos. |
| `surface_functions.json` | Tipo de representación, dominio, unidades, transformación de coordenadas, coeficientes/nudos/pesos y máscara; evaluador Python reproducible. |
| `metrics.json` | Errores, cobertura, condiciones de prueba, tiempo, memoria, advertencias y versión del modelo. |
| `surfaces.vtp` / `obj` / `stl` | Malla por interfaz; exportar identificadores y unidades; aclarar que una malla abierta no es un sólido CAD. |

La configuración pública debe distinguir calibración de priors y parámetros verdaderos. Usar mm para distancias, rad/mm para número de onda, nm para longitud de onda de entrada, índices adimensionales. Orden espectral creciente en k; comprobar coherencia con λ y reinterpolar si es necesario. Evitar NaN silenciosos, normalización independiente de amplitudes por píxel (destruye información Fresnel) y sobreescritura de resultados. Para grandes datos procesar bloques espaciales, no replicar cubos complejos completos en memoria. Un cubo 51×51×20 001 float32 ocupa 208.09 MB de intensidades sin metadatos; aumentar resolución exige procesamiento por bloques.

### Algoritmo inverso y requisitos de robustez

1. Validar esquema, unidades, calibración y muestreo. Remover fondo, aplicar ventana y FFT; conservar fase compleja y escala de amplitud cuando corresponda.
2. Detectar picos con prominencia/ruido, asignar interfaces por orden, consistencia espacial y priors independientes amplios. Marcar picos ausentes, solapados o ambiguos; no forzar cuatro máximos en todos los píxeles. Usar interpolación sub-bin y reportar su incertidumbre.
3. Estimar índices globales a partir de amplitudes calibradas y ajuste físico, o usar índices independientes con incertidumbre. En geometría general separar efectos de ángulo, colección y reflectancia; no inferir n a partir de una amplitud no calibrada.
4. Convertir retardos en alturas solo en modo axial. Ajustar funciones flexibles a datos válidos y conservar mapas sin suavizar. Imponer espesores positivos; regularizar suavidad sin suprimir características reales. En modo general optimizar parámetros de superficies e índices mediante el modelo directo de trazado.
5. Refinar con mínimos cuadrados ponderados, por ejemplo

$$J(\theta)=\sum_{a,b,k}w_{abk}|I_{obs}-I_{mod}(\theta)|^2+\alpha\mathcal R(\theta).$$

Usar parametrización y escalas adecuadas, múltiples arranques y diagnóstico de convergencia. Para índices/espesores evaluar Jacobiano escalado, valores singulares, correlaciones, perfiles de coste y sensibilidad a priors. Para geometría grande usar bloques, multirresolución y parámetros de baja dimensión al inicio. No reportar una solución única si existen alternativas indistinguibles dentro del ruido.

6. Exportar superficies, funciones, mapas, comparación espectral, residuos y máscaras. Reportar qué variables fueron estimadas, fijadas o no observables. En fases posteriores incorporar fase desenvuelta, dispersión y ruido con semilla reproducible.

## 10. Secuencia de desarrollo y puertas de validación

| Etapa | Implementación y resultado verificable |
|---|---|
| A. Base plana | Reproducir espectro de referencia; validar Fresnel, recurrencia y FFT. Recuperar índices y espesores sin verdad como input. |
| B. Espacial axial | Generalizar a cuatro superficies independientes de forma libre. Recuperar mapas y funciones con índices conocidos; luego estimarlos conjuntamente. |
| C. Geometrías de entrada | Importar STEP y funciones; extraer interfaces y dominio; exportar mallas y funciones aproximadas con error geométrico. |
| D. Trazado general | Validar intersecciones, normales, Snell, Fresnel y colección en planos inclinados y superficies simples; después usar CAD. |
| E. Inversión general | Ajustar funciones paramétricas con trazado; estudiar multivista, identificabilidad, zonas ocultas y sensibilidad. |
| F. Realismo | Agregar ruido, respuesta espectral, dispersión, tolerancias y errores de calibración; estudiar límites experimentales. |

Pruebas mínimas: índice igual (interfaz invisible); una interfaz plana con reflexión analítica; capa plana con múltiples reflexiones; incidencia oblicua con Snell y conservación de energía; reflexión interna total; espesor y altura conocidos; superficies con diferente curvatura, término cruzado xy, asimetría, ondulación suave y espesores variables; máscara irregular; cambio de tamaño y sag que obliga a ajustar la referencia; caso sin pico interno detectable; ruido y calibración perturbada; CAD de geometría simple con verdad analítica antes del parabrisas. Añadir pruebas fuera del dominio axial y verificar rechazo explícito o cambio a trazado general.

Métricas: error absoluto/relativo de índices, RMSE y error máximo de alturas en coordenadas registradas, error de espesor axial y normal, distancia punto-superficie para CAD general, cobertura de píxeles válidos, error de predicción espectral, error de ajuste de funciones en puntos reservados, tiempo y memoria. Propuesta inicial de aceptación para casos sintéticos ideales dentro del alcance axial: error absoluto de índice ≤0.005, RMSE de altura y de espesor ≤0.01 mm en región válida, cobertura ≥99 %, y sin cruces de superficies. Son metas de ingeniería provisionales, no resultados garantizados; reportar incumplimientos y revisar justificadamente. Para el espectro verificar residuos normalizados y consistencia con ruido, sin ocultar picos incorrectos. Para CAD definir tolerancias en función de muestreo, complejidad y apertura; no trasladar automáticamente las metas axiales.

## 11. Entregables para el reporte y para Codex

Codex deberá entregar código fuente reproducible, configuración, documentación, pruebas automatizadas, datos sintéticos de ejemplo, resultados de validación y gráficos generados por Python. La interfaz inicial será CLI; una GUI se puede agregar después de validar el núcleo. Cada etapa debe incluir instrucciones de instalación y ejecución, descripción de entradas/salidas, supuestos, fallos conocidos y resultados realmente ejecutados. No presentar resultados inventados ni sustituir pruebas por capturas.

El reporte académico seguirá esta secuencia: planteamiento y objetivos; revisión teórica (ondas, camino óptico, Fresnel, interferometría, Fourier, coherencia y fase); modelo directo plano; formulación inversa e identificabilidad; extensión espacial; representación matemática de superficies y CAD; trazado de rayos y detección; metodología computacional; validación, resultados, discusión de limitaciones y conclusiones. Separar resultados ya verificados de expectativas y propuestas.

**Instrucción de arranque para Codex:** leer este documento completo y los prototipos existentes; inventariar el repositorio y los archivos CAD sin asumir que todos están presentes; implementar primero etapas A y B con pruebas ciegas y contratos de datos. Conservar la referencia de verdad separada. No saltar directamente al parabrisas ni imponer su forma al inverso. Implementar C y D solo tras verificar las anteriores; E y F son extensiones que deberán reportar límites de observabilidad. Si falta una dependencia CAD o calibración, documentar el bloqueo y entregar la parte ejecutable independiente. Mantener el documento actualizado cuando cambien decisiones físicas o contratos. La prioridad es la corrección física y verificabilidad, no generar una figura visualmente plausible.

## 12. Bibliografía de partida y decisiones abiertas

Referencias teóricas sugeridas para fundamentar el futuro reporte (no constituyen revisión bibliográfica verificada en línea): Hecht, E., *Optics*, 5.ª ed., Pearson, 2017 (Fresnel e interferencia); Born, M. y Wolf, E., *Principles of Optics*, 7.ª ed., Cambridge University Press, 1999 (propagación y óptica electromagnética); Goodman, J. W., *Introduction to Fourier Optics*, 4.ª ed., W. H. Freeman, 2017 (Fourier y formación de imagen); Drexler, W. y Fujimoto, J. G. (eds.), *Optical Coherence Tomography: Technology and Applications*, 2.ª ed., Springer, 2015 (selección por profundidad y fase); Piegl, L. y Tiller, W., *The NURBS Book*, 2.ª ed., Springer, 1997 (representación geométrica). Verificar ediciones, capítulos y fuentes primarias antes de la entrega académica.

Decisiones todavía abiertas: configuración experimental y apertura de colección, calibración absoluta de amplitud/fase, resolución y rango axial para objetos grandes, cantidad de vistas, dispersión, modelo de ruido, representación óptima de superficies generales y alcance cuantitativo final. El documento elige un prototipo axial como primera prueba, no como sustituto de la óptica general. La posibilidad de estimar simultáneamente geometría e índices debe demostrarse con análisis de identificabilidad y validación independiente.

## 13. Implementación computacional de A y B

El paquete `optica` separa simulación directa, inversión y validación. Ambos modelos comparten el núcleo Fresnel y multicapa. La inversión usa el contrato HDF5 de medición, los metadatos de calibración y priors públicos JSON. La verdad HDF5 se utiliza en la validación posterior. La etapa B exporta mapas axiales, funciones polinómicas de frente y log-espesores restringidas a celdas observadas y mallas abiertas OBJ.

El inverso comprueba que las cotas de la rama primaria queden entre la autocorrelación primaria y Nyquist. Estima materiales por ajuste espectral de caminos locales e índices compartidos. Los mapas espaciales se obtienen de las posiciones de pico. La consistencia de casos ruidosos puede verificarse con un ajuste acotado al entorno de incertidumbre de los retardos, con el residuo bruto conservado por separado.

La configuración, las instrucciones y los límites se describen en [README.md](README.md). El inventario y el plan están en [PLAN.md](PLAN.md). Los resultados ejecutados y la identificación textual del STEP están en [RESULTADOS_AB.md](RESULTADOS_AB.md). La importación geométrica y el trazado quedan para las etapas posteriores.

Los programas operativos son `simular.py` y `reconstruir.py`, con una interfaz de escritorio mediante `python -m optica gui`. El simulador acepta una función frontal, espesores axiales e índices por capa en un JSON manual. El formato de intercambio conserva HDF5 como opción de volumen y añade `pantalla.csv` con su `pantalla.json` adjunto. Cada fila del CSV identifica una muestra de intensidad por índices espaciales y espectrales. El JSON adjunto contiene únicamente ejes, máscara y calibración instrumental. La inversión distingue un espectro incompleto de una alerta geométrica local basada en un umbral configurable; una alerta conserva los datos para que se pueda valorar una posible característica real.
