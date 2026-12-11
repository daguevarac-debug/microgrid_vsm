# Verificación de la regulación PCC con parámetros congelados

## Dictamen y alcance

El PI con feedforward cumple los criterios dinámicos estudiados en H1, H2, H5 y J1. Incumple el mínimo AC instantáneo en H3, H4, J2 y J3. J4 satisface las bandas dinámicas y queda en REVIEW por la evaluación local del régimen con modulación saturada. El feedforward tiene la misma clasificación en los nueve casos. La envolvente demostrada queda limitada a los puntos PASS ensayados, sus fases, el escalón y el modelo de este estudio. Estos casos no definen una frontera continua de operación.

Se conservaron M=126,400642, D=629,032697, k_ff=0,334 Ω, Kp=0,1, Ki=1 s⁻¹ y Kaw=20 s⁻¹ del piloto. PI con feedforward se seleccionó como principal antes de las simulaciones y feedforward como comparador. Los escenarios independientes y sus fases se registraron en `protocol.json` en el commit `4b4866e`. H1–H5 son regresión porque se conocían antes de esta etapa. J1–J4 son las combinaciones independientes fijadas en ese protocolo. No se usaron para elegir ganancias.

Cada caso conserva carga inicial R-L de 3 kW y el escalón especificado, FV, BESS Leaf, P_ref=4000 W y 5,7 s posteriores. La fase es θ inmediatamente después de la conmutación. Se rota la órbita periódica completa al ángulo indicado, preservando relaciones entre estados trifásicos. La comprobación de extremos usa una malla densa de 50 µs y un refinamiento local sobre el interpolante Radau. Las demás señales se muestrean cada 25 µs durante los primeros 60 ms y cada 0,5 ms en el resto. Los criterios anteriores de tensión AC instantánea, DC, excursión DC, frecuencia, recuperación, corriente y potencia de almacenamiento, tensión terminal, SoC, SoH y saturación DC/DC permanecen vigentes. El límite de 104,5–115,5 V es de diseño. H2 y H5 con SoH=50 % son diagnósticos en el umbral de retiro. N4 histórico conserva BLOCKED a 1,2 s y 201 V como evento diagnóstico previo a UVLO de 200 V.

## Clasificación y potencia

| Caso | Cohorte | Feedforward | PI + feedforward | Vac mínima PI (V) | Duración PI bajo 104,5 V (ms) | PCC final PI (W) |
|---|---|---|---|---:|---:|---:|
| H1 | Regresión | PASS | PASS | 106,091 | 0 | 3599,9 |
| H2 | Regresión | PASS | PASS | 106,091 | 0 | 3599,9 |
| H3 | Regresión | FAIL | FAIL | 102,418 | 0,260 | 4200,6 |
| H4 | Regresión | FAIL | FAIL | 102,327 | 0,273 | 4021,6 |
| H5 | Regresión | PASS | PASS | 106,091 | 0 | 3599,9 |
| J1 | Independiente | PASS | PASS | 107,045 | 0 | 3449,9 |
| J2 | Independiente | FAIL | FAIL | 104,226 | 0,097 | 3867,8 |
| J3 | Independiente | FAIL | FAIL | 104,226 | 0,097 | 3820,7 |
| J4 | Independiente | REVIEW | REVIEW | 107,045 | 0 | 3416,8 |

Las potencias PCC son medias de los últimos 100 ms, frente a cargas parametrizadas a tensión nominal. En H4, J2, J3 y J4 el puente permanece limitado por modulación durante una gran parte del transitorio. En PI la solicitud excedió la capacidad durante 99,96 %, 98,42 %, 99,24 % y 99,31 % de las muestras, respectivamente. En esos casos el índice máximo fue 0,95. `classification.csv` registra por separado la fracción en el límite y la fracción de solicitud superior a la amplitud disponible. Llegar al límite de modulación es una condición distinta de solicitar una amplitud mayor. En H3 la solicitud permaneció dentro de la capacidad y el fallo proviene del mínimo transitorio ante el escalón del 40 %. En H4 coinciden el escalón del 40 % y la limitación de amplitud. En J2 y J3 coinciden el escalón del 30 % y la limitación de amplitud.

La RMS móvil por fase, calculada sobre un período con prehistoria periódica durante los primeros 60 ms, permanece encima de 104,5 V en estos ensayos. Se conserva como métrica adicional. El dictamen FAIL usa el criterio de amplitud instantánea. Las duraciones se calculan mediante interpolación lineal de los cruces en las muestras y el mínimo se refina en el interpolante denso. Las restricciones BESS y DC se verifican en la malla temporal registrada. Ningún ensayo requiere alcanzar exactamente 110 V si la modulación no lo permite.

## Admisibilidad y estabilidad local

Los 18 regímenes previos y 18 posteriores cerraron con éxito de integración y cumplieron las restricciones de admisibilidad evaluadas en órbita. El máximo cierre periódico escalado fue inferior a 1,6×10⁻¹². Las raíces posteriores usan el SoC y throughput finales y mantienen la dinámica de polarización RC. El período utilizado es 2π/ω de cada órbita. El feedforward tiene 15 estados físicos. El evaluador reutilizado transporta una componente auxiliar constante, que se excluye del análisis modal. El PI tiene 16 estados físicos, incluido su integrador.

El análisis de Floquet se basa en el Jacobiano escalado del campo rápido en el marco giratorio y la exponencial de la matriz durante el período. Se congela SoC y throughput y se retienen Vrc y, para PI, el integrador AC. Se comprueba la tangente de fase y se proyecta solo esa dirección. El máximo residuo de la tangente fue 2,2×10⁻¹¹. Se comparan diferencias centrales con perturbaciones de 10⁻⁵ y 5×10⁻⁶ en las escalas de estado y se registran los espectros en cada JSON. Los 18 puntos previos y 10 puntos posteriores no saturados se clasifican PASS local. Los ocho puntos posteriores saturados H4, J2, J3 y J4, dos modos cada uno, se conservan en REVIEW por la aplicabilidad de la linealización con modulación limitada. Sus restricciones de órbita siguen siendo admisibles. En los escenarios con fallo AC, el dictamen global es FAIL.

En H3, H4, J2, J3 y J4 se contrastó además una derivada direccional del mapa periódico no lineal con la acción de la monodromía. Se evaluaron perturbaciones 2×10⁻⁵ y 10⁻⁵ y pasos de integración exponencial de 12, 24 y 48 por período. La diferencia máxima registrada fue inferior a 9×10⁻¹¹ en coordenadas escaladas. Este contraste confirma la derivada explorada dentro de cada rama. No constituye una evaluación completa del cruce del límite de saturación, por lo que los puntos saturados mantienen REVIEW. La estabilidad rápida local no establece estabilidad electroquímica global.

## Sensibilidad y antiwindup

Para S4 se comprobaron por separado las órbitas previas y posteriores de ambos modos y sus límites físicos. Las cuatro son admisibles y tienen Floquet transversal PASS. Se repitieron las trayectorias completas de 5,7 s con LSODA, rtol 2×10⁻⁸, atol 2×10⁻¹⁰ y paso máximo 0,2 ms, frente a Radau del piloto con rtol 10⁻⁷, atol 10⁻⁹ y paso máximo 5 ms. Sobre las muestras comunes la mayor diferencia de Vac fue 0,000128 V, de Vdc 0,00000068 V, de frecuencia 5×10⁻¹⁰ Hz y de corriente de pack 0,00000036 A. La diferencia máxima de índice de modulación fue 1,1×10⁻⁷. Se archivan extremos y diferencias de todas las señales BESS, potencia y saturación. El análisis de extremos entre muestras de los primeros 30 ms se había contrastado además con DOP853 en la etapa piloto.

El ensayo dirigido del antiwindup impone Vdc=300 V durante 0,4 s y después 350 V, con estados AC congelados y un error de recuperación impuesto en la segunda etapa. El integrador comenzó en 8 V, descendió a −12,427 V durante la saturación y volvió a −2,427 V al finalizar la etapa de recuperación. El integrador sin antiwindup permaneció en 8 V durante la primera etapa. La solicitud quedó dentro de la capacidad tras liberar la limitación. Es un banco de señales impuestas para verificar el mecanismo, no una simulación completa de red bajo ese evento.

## Reproducción y límites

Las trayectorias NPZ, matrices comparativas CSV, residuos, señales de controlador, espectros, pruebas, datos de sensibilidad y figuras se encuentran en `outputs/analysis/bat26_vsg_pcc_final/`. Los archivos de análisis conservan PASS, FAIL y REVIEW sin descartar casos. La campaña emplea mediciones ideales y un inversor promediado continuo. Una implementación digital incorporaría muestreo, retardos, ruido, limitaciones de hardware y protecciones, cuyos efectos no se evaluaron aquí. El controlador seleccionado mantiene su carácter provisional.

![Comparación de tensión y margen de puente](../outputs/analysis/bat26_vsg_pcc_final/comparison.png)

![Primeros milisegundos en H3, H4, J2 y J3](../outputs/analysis/bat26_vsg_pcc_final/transients.png)

```bash
export PYTHONPATH=src OPENBLAS_NUM_THREADS=1
.venv-cbo/bin/python -m validation.bat26_pcc_final
.venv-cbo/bin/python -m validation.bat26_pcc_full_sensitivity
.venv-cbo/bin/python -m validation.bat26_pcc_s4_orbits
.venv-cbo/bin/python -m validation.bat26_pcc_antiwindup
.venv-cbo/bin/python -m validation.bat26_pcc_directional
.venv-cbo/bin/python -m validation.summarize_bat26_pcc_final
.venv-cbo/bin/python -m unittest validation.test_bat26_pcc_final validation.test_bat26_pcc_control validation.test_bat26_pcc_feasibility validation.test_bat26_vsg_verification
```

Las 15 pruebas terminaron correctamente. La reproducción debe conservar la versión de las dependencias y archivos referenciados en el manifiesto.
