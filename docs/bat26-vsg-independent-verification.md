# Verificación independiente del VSG con almacenamiento Leaf

## Pregunta y protocolo congelado

Se evalúa si los tres pares M–D aceptados satisfacen los criterios de diseño durante el escalón y si cada régimen periódico admisible es transversalmente estable. El protocolo quedó registrado en `eb15761`, hijo de `dea67db`, antes de simular. La referencia histórica usa (80, 1500), la malla restringida (120, 2000) y Sobol (126,400642 y 629,032697). Para Sobol se usaron exactamente los seis decimales aprobados. Los cuatro casos S reproducen condiciones de diseño. Los cinco H dan el dictamen independiente.

| Caso | T celda (°C) | G (W/m²) | SoC inicial | Qeff (Ah) | SoH inicial (%) | Escalón nominal |
|---|---:|---:|---:|---:|---:|---:|
| H1 | 65 | 1000 | 0,60 | 34,485 | 52,250 | +20 % |
| H2 | 45 | 800 | 0,30 | 33,000 | 50,000 | +20 % |
| H3 | 25 | 1000 | 0,60 | 44,100 | 66,818 | +40 % |
| H4 | 65 | 800 | 0,15 | 34,485 | 52,250 | +40 % |
| H5 | 45 | 1000 | 0,85 | 33,000 | 50,000 | +20 % |

H2 y H5 son ensayos diagnósticos en el umbral de retiro operativo. La referencia de capacidad es 66 Ah. La instantánea de capacidad mantiene fijo el SoH de cada caso durante el breve ensayo. La interpretación se limita a estos puntos simulados.

## Trayectorias, admisibilidad y criterios

Se usa el modelo FV `datasheet_consistent`, el VSG clásico con consigna de 4000 W, el adaptador DC/DC y la carga trifásica R-L inicial de 3 kW. El escalón se aplica en fase cero y dura 5,7 s. Se resuelve una raíz por estrategia, escenario y nivel de carga. A fase fija se anulan las derivadas en coordenadas giratorias, incluida la de Vrc. La frecuencia forma parte de la incógnita. Se admite la raíz con residuo escalado ≤10⁻⁷, cierre periódico del validador histórico en `abc`, cierre de Vrc <10⁻⁵ V, balance DC dentro de 10⁻⁵ W y cumplimiento de los límites eléctricos sobre la órbita. Un fallo de convergencia bloquearía la evaluación. Una órbita convergida fuera de límites documentaría una condición de operación inadmisible. La integración posterior permite evolucionar los 15 estados. Para el análisis posperturbación se ajusta la órbita rápida al SoC y al throughput acumulado al final del transitorio y se resuelve nuevamente Vrc en régimen.

Para la integración principal se aplica una rotación ortogonal común a los tres bloques `abc`, que conserva su componente de secuencia cero, y se resta la fase del marco a θ. La velocidad del marco es la frecuencia angular de la órbita inicial. El campo se evalúa con `MicrogridWithBESS.system_dynamics` y se resta ω₀J·u al campo de cada bloque giratorio u. La equivalencia se apoya en la simetría de las tres fases, los productos internos de potencia y los perfiles constantes a cada lado del escalón. Radau usa tolerancias relativa 10⁻⁷ y absoluta 10⁻⁹, paso máximo 5 ms, interpolante denso y estimación fija del Jacobiano para Newton. Las trayectorias guardadas reconstruyen los 15 estados en el marco físico. Los archivos NPZ contienen señales a 25 µs en los primeros 60 ms y 250 µs en el resto.

Para cada transitorio se examina Vac sobre el interpolante a 50 µs en todo el horizonte, se refina el mayor y menor valor dentro de su intervalo vecino y se compara con el resultado a 0,5 ms. Una integración adicional del primer período en `abc` usa DOP853 con dos configuraciones (rtol, atol, paso máximo) de (10⁻⁷, 10⁻⁹, 80 µs) y (10⁻¹⁰, 10⁻¹², 25 µs). Vac representa la norma instantánea de las tres tensiones PCC dividida por √3, equivalente al valor eficaz de fase en régimen trifásico equilibrado. La banda AC se aplica también durante el transitorio según la definición heredada. El cálculo conserva la parte inductiva de la tensión PCC. Para H1 y H4 del candidato Sobol se añade una integración completa en `abc` de 5,7 s con LSODA. El muestreo y la interpolación dan evidencia numérica de los extremos. Las demás señales se verifican a la resolución indicada.

La banda AC es 104,5–115,5 V. En DC se exige 327,502088–357 V y excursión ≤5 % respecto a la media previa. La frecuencia admite una caída máxima de 0,5 Hz y recuperación a 60 ± 0,1 Hz en ≤5 s durante al menos 0,5 s continuos. Se comprueban los límites de pack de 240–398,4 V y 10 A, los límites de bus de 20 A y 5 kW, SoC entre 0,10 y 0,90, SoH ≥0,50, modulación ≤0,95 y ausencia de saturación del convertidor. Se conservan los márgenes positivos hacia el interior admisible. El RoCoF se informa en Hz/s. Las bandas AC y DC son criterios de diseño de la simulación. La UVLO del modelo actúa a 200 V. N4 histórico conserva el dictamen **BLOCKED a 1,2 s** y el cruce de 201 V conserva su función diagnóstica pre-UVLO.

## Estabilidad periódica local

Se recuperan `period_map_jacobian`, `periodic_residual`, las escalas físicas y la conversión de multiplicadores a exponentes de `validate_objective2_small_signal_stability.py`. Durante la construcción del mapa únicamente se fijan SoC y z_deg por su deriva entre ciclos. Se conservan Vdc, nueve estados LCL, ω, θ y Vrc. El período es T = 2π/ω de cada órbita. Al cabo de T la rotación de los bloques eléctricos es la identidad y la traslación de θ tiene derivada unitaria. Por tanto, en fase cero las monodromías en ambos marcos son similares mediante las escalas de estado.

En el marco giratorio el punto periódico es un equilibrio. Su generador A se obtiene por diferencias centrales del campo completo escalado. La monodromía de referencia es exp(TA). Se verifica independientemente la derivada del **mapa no lineal** con perturbaciones simétricas de 2·10⁻⁵ y 10⁻⁵ veces las escalas de estado. Un integrador exponencial de dos etapas aplica exactamente la parte lineal rígida y evalúa el resto con el campo original, primero con 12 y luego con 24 pasos por período. Se comprueba además el cambio de paso del Jacobiano local (10⁻⁵ y 5·10⁻⁶) y se integra la ecuación variacional con DOP853 a dos tolerancias (2·10⁻⁷/2·10⁻⁹ y 2·10⁻¹⁰/2·10⁻¹²). Una comprobación adicional perturba una dirección con componentes en los 13 estados rápidos e integra ambas órbitas directamente en abc con DOP853. Se compara la derivada central resultante con la acción de la matriz sobre esa dirección. Las matrices en NPZ están en coordenadas escaladas. La matriz dimensional se obtiene como diag(s) Φ diag(s)⁻¹. Se registran errores de matriz, distancias espectrales con asignación uno a uno y variación del radio transversal.

La tangente conocida de la fase contiene Ji₁, Jv꜀, Ji₂ y δθ = 1. Se comprueban su residuo Φv−v y su alineación con el autovector. El radio transversal se calcula proyectando sobre el cociente por esa única dirección. El modo de polarización, aun próximo a uno, sigue contando en el margen 1−ρ. Las partes imaginarias de log(μ)/T corresponden a la rama principal y admiten alias a múltiplos de 2π/T. Los estados dominantes se ordenan por magnitud del autovector escalado. La identidad de modos eléctricos casi degenerados puede variar dentro de su subespacio. Se comprueban ambos lados de las perturbaciones frente a cambios de signo de intercambio, protección, saturación y ramas del control. Un cruce de régimen, un modo neutro sin resolver o una distancia al círculo unitario comparable a la dispersión numérica exige REVIEW. Estos resultados caracterizan el sistema rápido alrededor de las órbitas estudiadas. La estabilidad electroquímica global y la evolución durante el envejecimiento quedan fuera de ese alcance.

## Resultados y dictamen

**Dictamen independiente global FAIL.** Las tres estrategias incumplen el mínimo AC de 104,5 V en H1–H5. Las 27 trayectorias de diseño y verificación completaron 5,7 s, y los 54 regímenes periódicos previos y posteriores fueron admisibles. El único margen dinámico negativo en cada ensayo fue el inferior de Vac. El eje temporal más fino resuelve un mínimo que quedaba entre muestras en los casos de +20 %. En S1–S4, la comparación al mismo paso de 0,5 ms reproduce el mínimo histórico de los dos pares enteros con una diferencia máxima de 1,79e-05 V. El objetivo Sobol histórico 0,306434 conserva su significado bajo aquella discretización.

| Caso | Histórica | Malla | Sobol | Vac mín. Sobol (V) | Margen AC (V) | Nadir (Hz) | RoCoF máx. (Hz/s) | PCC final (W) | P_ref_eff final (W) |
|---|---|---|---|---:|---:|---:|---:|---:|---:|
| H1 | FAIL | FAIL | FAIL | 102,547 | -1,953 | 60,00488 | 0,430 | 3357,1 | 3393,6 |
| H2 | FAIL | FAIL | FAIL | 102,547 | -1,953 | 60,00456 | 0,456 | 3357,1 | 3393,6 |
| H3 | FAIL | FAIL | FAIL | 98,485 | -6,015 | 60,00253 | 0,910 | 3867,0 | 3916,0 |
| H4 | FAIL | FAIL | FAIL | 98,485 | -6,015 | 60,00309 | 0,869 | 3867,0 | 3916,0 |
| H5 | FAIL | FAIL | FAIL | 102,547 | -1,953 | 60,00471 | 0,445 | 3357,1 | 3393,6 |

PCC y referencia efectiva son medias de los últimos 100 ms. En los cinco casos Sobol la supervisión limitó la consigna en todas las muestras. La carga R-L de 3,6 o 4,2 kW se parametriza a tensión nominal. La potencia realmente entregada depende de la tensión y de la corriente. Los déficits respecto al parámetro nominal son de unos 243 y 333 W, respectivamente. La referencia efectiva y la potencia entregada también difieren por el término de amortiguamiento y el desequilibrio dinámico del VSG. La frecuencia cumple la permanencia desde el comienzo del tramo posterior en todos los ensayos.

| Estrategia | Peor margen AC independiente (V) | Mayor RoCoF (Hz/s) | Tensión DC observada (V) | Mayor corriente de pack (A) | Dictamen |
|---|---:|---:|---:|---:|---|
| historical | -6,015 | 1,419 | 334,78–351,38 | 5,530 | FAIL |
| grid | -6,014 | 0,948 | 334,78–351,38 | 5,530 | FAIL |
| sobol | -6,015 | 0,910 | 334,78–351,38 | 5,530 | FAIL |

Con Sobol, el mínimo AC cae a 102,547 V a 0,277 ms en H1 y a 98,485 V a 0,276 ms en H4. En H1 la malla de 0,5 ms daba 104,575 V. En H4 esa misma malla ya mostraba incumplimiento (102,433 V). La diferencia de estos mínimos entre estrategias es inferior a 0,001 V para el mismo escalón. La caída durante la respuesta eléctrica de la carga y el filtro está presente con los tres controladores fijados. La evidencia identifica un incumplimiento de desempeño AC de la arquitectura bajo el escalón. Una atribución causal exclusiva a M o D o una declaración de inviabilidad energética requeriría evidencia adicional.

En H1–H5 del candidato, el máximo absoluto de corriente de bus fue 5,690 A y el de potencia de bus 1999,4 W. La tensión terminal quedó entre 298,30 y 360,08 V. La modulación máxima fue 0,9294. Las trayectorias conservaron la banda DC, el margen de excursión, SoC y SoH, y el convertidor permaneció sin saturación en las muestras. En H4 hubo soporte del almacenamiento con SoC inicial 0,15. El error máximo del balance DC para los 27 casos fue 1,71e-13 W. En el CSV se distingue energía absoluta e incremental de pack durante los primeros 1,5 s. Ambas describen intercambio energético.

Para los 27 mínimos globales AC, la diferencia máxima entre el interpolante principal y el cálculo fino independiente de primer ciclo en abc fue 4,70e-07 V. El cambio máximo al refinar DOP853 en abc fue 4,76e-07 V. Las integraciones completas independientes H1/H4 dieron diferencias máximas de 1,29e-05 V en el mínimo AC. Las discrepancias por señal a tiempos comunes se conservan en los dos archivos full_abc_check.json.

### Estabilidad de las órbitas

Los 54 puntos dieron **PASS en estabilidad transversal local**. El período abarcó 0,016663218 a 0,016666100 s. El mayor residuo escalado de raíz fue 1,74e-14 y el mayor error de cierre escalado abc/ω/θ fue 1,20e-13. El mayor residuo de cierre de Vrc fue 0,00e+00 V. La alineación mínima con la tangente de fase fue 1,000000000 y el máximo residuo de esa tangente fue 1,10e-11.

El radio espectral transversal fue de 0,99956311 a 0,99958971 y el margen respecto al círculo unitario de 0,00041029 a 0,00043689. El modo dominante transversal fue la polarización RC, con parte real del exponente de -0,026220 a -0,024626 s⁻¹. Su relajación requiere aproximadamente 38,1–40,6 s. Esto explica por qué es necesario resolver el punto posterior a 5,7 s. El sistema rápido incluye una polarización que aún puede estar en tránsito. La mayor distancia espectral entre variantes numéricas fue 1,57e-06 y el mayor cambio en ρ fue 1,31e-14. La validación direccional independiente del mapa en abc difirió como máximo en 1,78e-08 en coordenadas escaladas. Ningún punto cambió de rama en las perturbaciones examinadas. La trayectoria entre puntos sí puede cambiar de carga a descarga.

**Decisión.** Se mantiene el cierre de la búsqueda. Los resultados independientes impiden aprobar el candidato Sobol para el conjunto de criterios fijados. La estabilidad rápida y la recuperación de frecuencia tienen dictamen favorable dentro del alcance numérico analizado. La tensión transitoria determina el dictamen global. N4 conserva su dictamen histórico BLOCKED y figura por separado de las nuevas verificaciones. No se observó un bloqueo numérico de las nuevas inicializaciones ni evidencia de insuficiencia energética que explique los mínimos AC.

## Evidencia y reproducción

El directorio [de resultados](../outputs/analysis/bat26_vsg_verification/) contiene la matriz completa de 27 ensayos, los márgenes por etapa y restricción, 54 registros de órbita, las tablas modales de los 13 estados rápidos, las sensibilidades y un extracto CSV de las trayectorias. Cada subdirectorio de caso y estrategia contiene la trayectoria completa NPZ, JSON de admisibilidad y dinámica, matrices de monodromía, resultados modales y cotejos en abc. El manifiesto registra las huellas SHA-256 y las versiones de Python, NumPy, SciPy y Matplotlib. El código de la planta y de los controladores queda identificado por el commit de partida. Los dictámenes individuales constan en [classification.csv](../outputs/analysis/bat26_vsg_verification/classification.csv) y el dictamen agregado en [summary.json](../outputs/analysis/bat26_vsg_verification/summary.json).

![Mínimos de tensión AC y potencia entregada por escenario](../outputs/analysis/bat26_vsg_verification/comparison.png)

![Trayectorias de H1 y H4](../outputs/analysis/bat26_vsg_verification/transients.png)

![Multiplicadores de las órbitas y detalle de la unidad](../outputs/analysis/bat26_vsg_verification/floquet.png)

Desde la raíz del repositorio, con el entorno científico registrado en el manifiesto, se reproducen los resultados con estos comandos. Las pruebas incluyen la equivalencia de coordenadas fuera de la órbita, las señales físicas, el criterio de permanencia, un mínimo entre muestras y la conservación de un segundo multiplicador próximo a la unidad.

```bash
export PYTHONPATH=src OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
.venv-cbo/bin/python -m validation.bat26_vsg_verification
.venv-cbo/bin/python -m validation.bat26_vsg_fast_floquet
.venv-cbo/bin/python -m validation.bat26_vsg_abc_check
.venv-cbo/bin/python -m validation.bat26_vsg_map_check
.venv-cbo/bin/python -m validation.bat26_vsg_full_check
.venv-cbo/bin/python -m unittest validation.test_bat26_vsg_verification validation.test_validate_objective2_small_signal_stability validation.test_bat26_vsg_periodic validation.test_bat26_vsg_optimization validation.test_bat26_vsg_cbo validation.test_bat26_vsg_boa
.venv-cbo/bin/python -m validation.summarize_bat26_vsg_verification
```

Las 31 pruebas finalizaron correctamente. La prueba histórica de construcción del sustituto emite advertencias de estandarización de BoTorch. Se conservan en el registro de pruebas. Los resultados son numéricos, con cargas, supervisión y parámetros del modelo promediado de esta rama.
