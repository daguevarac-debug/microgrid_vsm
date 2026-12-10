# Optimización restringida de M y D — campaña en ejecución

## Estado

**No se declara óptimo global.** Rama `feat/bat26-vsg-constrained-optimization`, base `9fb087bee433c02f3ae9889494b41fdfe2f679aa`. Las decisiones del protocolo y escenarios están congeladas en `outputs/analysis/bat26_vsg_optimization/design.json`, previo al barrido dinámico. El expediente anterior de regresión se mantiene en `docs/bat26-vsg-dynamic-regression.md`. La campaña utiliza FV `datasheet_consistent`, BESS Leaf 96s2p, snapshot fijo por transitorio y GFM de 15 estados, sin cambiar ecuaciones ni controladores predeterminados. No se ejecuta BLAST ni se implementa Objetivo 3.

## Escenarios y separación de verificación

| Diseño | G W/m² | T celda °C | SoC inicial | Qeff Ah | SoH |
|---|---:|---:|---:|---:|---:|
| S1 | 1000 | 25 | 0,6 | 44,1 | 66,818 % |
| S2 | 800 | 25 | 0,3 | 35,854 | 54,324 % |
| S3 | 1000 | 45 | 0,3 | 35,854 | 54,324 % |
| S4 | 800 | 45 | 0,6 | 44,1 | 66,818 % |

Fracción factorial equilibrada: cada nivel de cada factor aparece dos veces; no estima todas las interacciones. S1 permite comparar con el caso periódico anterior. Todos emplean el escalón configurado de 3000 a 3600 W; la potencia PCC real depende de la tensión y se registra. Los cuatro casos son idénticos para todos los candidatos. Se reservan, sin intervenir en la selección, 65 °C de celda, SoH 52,250 y 50 % y escalón del 40 %. Las temperaturas son supuestos de celda, no meteorología medida.

## Inicialización y supervisión

Para cada par y escenario se resuelve un equilibrio rotante de fase cero y se comprueba el mapa de un período con los criterios usados en la regresión anterior. SoC y throughput se congelan solo en esta búsqueda; Vrc evoluciona. El transitorio posterior integra los 15 estados y conserva el snapshot de capacidad. La búsqueda acota provisionalmente ω a 350–410 rad/s; un residuo no cerrado es `BLOCKED_ROOT`, no prueba de inexistencia de otra órbita. Se verifica tensión DC y AC, modulación, corriente y potencia en ambos puertos, tensión terminal del pack 240–398,4 V, SoC, SoH y saturación. Estos límites del adaptador son escenarios del modelo, no hardware certificado.

`P_ref=4000 W` no es necesariamente la referencia aplicada a la ecuación de oscilación. El controlador usa `P_ref_eff=min(4000, max(η(P_FV+P_BESS,acotada),0))`; carga del BESS reduce la disponibilidad neta y la descarga se acota por disponibilidad. Tanto `P_ref_eff` como `P_PCC` determinan la aceleración junto con M y D. Se guardan pre-evento y extremos de `P_ref_eff` y la fracción de muestras en que está limitado. En S1/M80/D1500, `P_ref_eff` inicial es 2858,68 W y `P_PCC` 2833,06 W; durante el escalón la referencia efectiva queda entre 2858,68 y 3393,75 W y limitada en el 100 % de las muestras. Una frecuencia cercana a 60 Hz debe interpretarse junto con esa supervisión y no como medida aislada de capacidad energética.

## Función objetivo y restricciones

La función minimax es `min_(M,D) max_s (1/6) Σ_j j_(s,j)` sobre los seis componentes definidos en `design.json`: caída de frecuencia /0,5 Hz; RoCoF /1 Hz/s; excursión DC /5 % del promedio previo; desviación AC de 110 V /5,5 V; recuperación /5 s; energía absoluta total de pack de los primeros 1,5 s /(5000×1,5/3600 Wh). Se registra adicionalmente `∫|P_pack(t)−P_pack_pre|dt/3600` en la misma ventana, sin sustituirlo silenciosamente por energía total. Ninguna de las dos magnitudes es pérdida de vida útil. Se explora sensibilidad con pesos iguales, énfasis en frecuencia, tensión y energía; la frontera de Pareto se construye entre puntos factibles evaluados usando máximos por componente entre escenarios.

Se imponen Vdc≥327,502 V, Vdc≤357 V, excursión relativa ≤5 %, Vac 104,5–115,5 V, SoC 0,1–0,9, SoH≥0,5, |I pack|≤10 A, |I bus|≤20 A, |P bus|≤5 kW, modulación ≤0,95, límite de tensión del pack y ausencia de saturación; caída de frecuencia ≤0,5 Hz y entrada en 60±0,1 Hz antes de 5 s con permanencia 0,5 s. Las restricciones de Vdc y Vac son **criterios de diseño**, no normas ni protecciones físicas certificadas. Las capacidades del DC/DC son hipotéticas. Evaluación sobre muestras cada 0,5 ms: los extremos entre muestras permanecen inciertos. Se requiere finalización efectiva de los 5,7 s, no solo `solver.success`; un evento a 201 V es diagnóstico, no UVLO de 200 V. Se registran fallos por criterio y casos bloqueados.

Malla inicial `M=[2,20,80]` W·s²/rad, `D=[0,200,1500]` W·s/rad, deducidas de la ecuación con potencia en W y ω en rad/s. Cualquier refinamiento posterior debe contener a lo sumo 3×3 puntos y conservar esta malla. Una ampliación de dominio ante una solución en la frontera debe documentar límites y motivación antes de ejecutarse. Ninguna condición se relaja para obtener factibilidad. El punto seleccionado será el mejor de las evaluaciones realizadas, no un óptimo global demostrado.

## Costo, precisión y trazabilidad

El ejecutor `src/validation/run_bat26_vsg_optimization.py` guarda resultados por combinación como JSON y series comprimidas NPZ, con identificador de versión del protocolo y hash de código/configuración; vuelve a usar una corrida completa solo si coincide ese hash. LSODA, `rtol=1e-7`, `atol=1e-9`, paso máximo 1e-4 s y 5,7 s; comandos, versión de Python/SciPy/NumPy y tiempos quedan en JSON/logs. El muestreo es 0,5 ms. S1/M80/D1500 completó en 119,30 s con 442110 evaluaciones RHS (costo variable según máquina y carga). Contra el RK45 refinado de la regresión anterior, los primeros 1,5 s tienen diferencias máximas 3,38e-6 V en Vdc, 7,06e-9 Hz de frecuencia, 0,000682 V de Vac y 4,78e-5 Hz/s de RoCoF: contraste de un caso, no certificación de toda la malla.

La exploración de las 36 inicializaciones encontró 24 `INITIAL_PASS` y 12 `BLOCKED_ROOT`, todas con D=0; el solver alcanzó el límite superior de frecuencia sin cumplir la tolerancia. No se infiere que esos puntos sean físicamente imposibles. Las pruebas de contratos, horizonte incompleto, snapshot, FV y mapa periódico dieron 13 PASS (`tests.log`).

El hash de caché cubre el archivo del ejecutor y `design.json`; se conserva además el commit base indicado en el protocolo. Esta caché supone que los módulos importados permanecen iguales a la base: si se modifica la planta, el control, el inicializador o una dependencia, se debe invalidar la caché y repetir las corridas. El muestreo y los límites definidos no establecen la factibilidad entre muestras ni la validez física de los parámetros.

## Resultados de la malla inicial y ampliación en curso

La malla completa contiene seis candidatos factibles en los cuatro escenarios y tres candidatos `BLOCKED_ROOT` con D=0. El objetivo robusto de pesos iguales y su peor caso son:

| M | D | Estado | Objetivo minimax | Peor escenario |
|---:|---:|---|---:|---|
| 2 | 0 | BLOCKED_ROOT | — | — |
| 2 | 200 | FEASIBLE | 3,897023 | S2 |
| 2 | 1500 | FEASIBLE | 2,533387 | S2 |
| 20 | 0 | BLOCKED_ROOT | — | — |
| 20 | 200 | FEASIBLE | 0,662204 | S1 |
| 20 | 1500 | FEASIBLE | 0,613170 | S1 |
| 80 | 0 | BLOCKED_ROOT | — | — |
| 80 | 200 | FEASIBLE | 0,346207 | S1 |
| 80 | 1500 | FEASIBLE | 0,342870 | S1 |

La referencia M80/D1500 ocupa la frontera superior inicial de ambos parámetros y es la mejor entre los seis candidatos factibles. El escenario S1 referencia obtiene 0,584836 Wh de intercambio total y 0,206561 Wh de intercambio incremental de pack en los primeros 1,5 s; la diferencia no es ahorro ni vida útil. El mayor RoCoF para M2/D200 entre los casos es 21,948 Hz/s y se penaliza mediante el objetivo, sin introducir un límite nuevo no predefinido. Los cuatro esquemas de pesos iniciales eligen M80/D1500 dentro de esta malla; esto no garantiza robustez a todos los pesos. La lista de Pareto en JSON usa máximos por componente entre escenarios y puede contener diferencias numéricamente muy pequeñas, que no justifican por sí solas superioridad física.

Se autorizó por protocolo una ampliación local **2×2**: M=[80,120], D=[1500,2000], incluyendo el punto original reutilizado y tres nuevos. +50 % en M y +33,3 % en D son extensiones exploratorias, no nuevas capacidades físicas certificadas. La especificación se registró antes de ejecutarla en `refinement_01.json`; no cambia escenarios, pesos ni restricciones. Es una búsqueda local finita, y un resultado en la frontera ampliada tampoco demostraría óptimo global. Los casos independientes de verificación permanecen reservados.
