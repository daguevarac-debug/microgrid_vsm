# Regulación de tensión PCC: factibilidad preliminar

## Alcance

Esta nota registra la primera etapa de una actividad en curso. Las raíces se calcularon con FV datasheet_consistent, BESS Leaf y VSG M=126,400642 y D=629,032697 para S1–S4 y cargas nominales R-L de 3,0, 3,6 y 4,2 kW. Se solicita un régimen de 110 V equivalentes en el PCC. Se fija SoC y throughput durante la búsqueda periódica y se mantiene la polarización RC. El puente requerido se obtiene como incógnita de la raíz y posteriormente se contrasta con el límite de modulación 0,95. Durante la resolución se permite temporalmente una modulación mayor para calcular el requerimiento sin recortarlo. Es una construcción diagnóstica y no cambia el controlador predeterminado ni representa una órbita admisible cuando el límite físico falla.

## Cálculo fasorial

Para `V_pcc=110∠0°` RMS por fase, `I₂=V_pcc/(R_load+jωL_load)`, `V_c=V_pcc+(R₂+jωL₂)I₂`, `I₁=I₂+V_c/R_d+jωC_f V_c` y `V_bridge=V_c+(R₁+jωL₁)I₁`. La tensión mínima del bus para modulación sinusoidal es `2√2 |V_bridge|/0,95`. A 60 Hz se obtienen 113,1938 V y 337,0109 V para 3 kW, 113,9077 V y 339,1365 V para 3,6 kW, y 114,6356 V y 341,3038 V para 4,2 kW. Coinciden con la auditoría proporcionada.

## Raíces acopladas y margen

Las doce raíces cierran el residuo rotante y se integran durante su propio período. La frecuencia de cada solución se registra y produce leves diferencias frente al cálculo a 60 Hz. La comprobación eléctrica puntual incluye corriente y potencia del BESS, tensión terminal, SoC, SoH, saturación del convertidor, banda DC y modulación. Para la carga de diseño de 3,6 kW, los márgenes `Vdc−Vdc_requerida` son 7,962 V en S1, 2,451 V en S2, 5,038 V en S3 y 0,617 V en S4. El pequeño margen de S4 merece evaluación transitoria explícita.

A 4,2 kW, los márgenes son 2,272, −3,497, −0,293 y −5,019 V en S1–S4, respectivamente. Los tres valores negativos indican que las raíces calculadas para 110 V requieren una modulación mayor que 0,95 bajo los demás supuestos de dichas raíces. No prueban por sí solos que no exista otra órbita admisible ni que sea imposible satisfacer toda la banda AC 104,5–115,5 V. El punto de 4,2 kW se utiliza aquí solo para auditar capacidad eléctrica, no para seleccionar ganancias.

Los resultados por punto están en `outputs/analysis/bat26_vsg_pcc_control/feasibility.csv` y `feasibility.json`. Las pruebas comprueban los fasores a 60 Hz y el margen negativo S4 a 4,2 kW. El archivo JSON incluye residuo, estado, cierre periódico y restricciones puntuales. El controlador opcional, la comparación feedforward/PI, la inicialización de sus estados, las simulaciones de 5,7 s y el análisis de Floquet ampliado todavía están pendientes. Los resultados de esta nota no sustituyen esas verificaciones.

Reproducción desde la raíz del repositorio:

```bash
PYTHONPATH=src OPENBLAS_NUM_THREADS=1 .venv-cbo/bin/python -m validation.bat26_pcc_feasibility
PYTHONPATH=src OPENBLAS_NUM_THREADS=1 .venv-cbo/bin/python -m unittest validation.test_bat26_pcc_feasibility
```

## Regulación opcional y protocolo del piloto

La implementación opcional `PCCVoltageGFM` conserva `GFMController` y delega a él la modulación, potencia y ecuación de oscilación. El evaluador explícito añade el estado `ξ_ac` en la posición 15 solo al modo PI. El modo feedforward no utiliza ese estado para su salida. Los modos históricos y sus valores predeterminados conservan su implementación. La señal de entrada es la tensión PCC calculada por el modelo y que representa una medición local, y la corriente medida en el inductor L2. No se proporcionan al controlador valores futuros de carga ni derivadas.

Con `V=||v_PCC,abc||/√3`, `I=||i₂,abc||/√3` y referencia de 110 V, las ecuaciones son `u_ff=110+k_ff I` y `u_PI=u_ff+Kp(110−V)+ξ_ac`. Las unidades de `u`, V y ξ son V RMS de fase, I se expresa en A RMS equivalente, `k_ff=0,334 Ω`, `Kp=0,1`, `Ki=1 s⁻¹` y `Kaw=20 s⁻¹`. El valor aplicado es `u_ap=clip(u,0,0,95 Vdc/(2√2))` para Vdc sobre UVLO. La dirección del vector trifásico es `[sin θ,sin(θ−2π/3),sin(θ+2π/3)]`, sin un lazo dq adicional. El integrador satisface `dξ/dt=Ki(110−V)+Kaw(u_ap−u)` y sigue la amplitud físicamente sintetizada bajo saturación. Bajo UVLO la amplitud aplicada es cero. Las saturaciones de modulación y DC/DC se registran por separado. Las señales de norma trifásica son invariantes ante rotación y corresponden a amplitudes equivalentes instantáneas.

El coeficiente feedforward se obtuvo a partir de la caída fasorial de aproximadamente 3,194 V a 3 kW y corriente de 9,57 A. El PI utiliza la ganancia estática de amplitud PCC/puente próxima a la unidad y una frecuencia de cruce del orden de 1 rad/s. Los modos rápidos del filtro aparecen alrededor de 10 krad/s en la linealización. Estas ganancias son una elección de diseño inicial, no una optimización. El commit `b72e108` congeló los parámetros y resultados lineales previos al escalón. H1–H5, observados anteriormente, no se usaron para la selección.

Se determinó una raíz de equilibrio rotante independiente para cada modo y escenario. En el PI se incluye ξ_ac y se exige anular su derivada. La integración periódica congela exclusivamente SoC y throughput, integra la polarización RC y emplea el período 2π/ω de cada solución. Todos los puntos previos cerraron con éxito de integración, residuo máximo de raíz inferior a 2×10⁻¹⁵ y cierre escalado inferior a 2×10⁻¹². Se comprobaron las restricciones eléctricas iniciales. El piloto aplica la carga nominal R-L de 3 a 3,6 kW y evoluciona los estados durante 5,7 s. Radau usa rtol 10⁻⁷, atol 10⁻⁹ y paso máximo 5 ms en el marco giratorio. La matriz fija para Newton es una aproximación numérica inicial y el campo usado en cada etapa sigue siendo el no lineal completo. El mínimo de tensión se localiza sobre el interpolante denso, y los estados y señales se archivan cada 25 µs durante los primeros 60 ms y cada 0,5 ms hasta el final.

## Resultados del piloto

| Estrategia | S1 | S2 | S3 | S4 | Mínimo AC (V) | PCC final medio (W) |
|---|---|---|---|---|---:|---:|
| Histórico | FAIL | FAIL | FAIL | FAIL | 102,547 | 3357 |
| Feedforward | PASS | PASS | PASS | PASS | 105,644 | 3595 |
| PI + feedforward | PASS | PASS | PASS | PASS | 106,091 | 3599,9 |

Los cuatro casos del piloto tienen el mismo mínimo de tensión dentro de la resolución mostrada. El mínimo aparece a 0,272 ms con feedforward y 0,260 ms con PI. La duración bajo 104,5 V es cero en las muestras y el mínimo denso es superior al umbral. La recuperación de frecuencia con permanencia de 0,5 s es inmediata bajo la definición histórica, porque la frecuencia ya está dentro de la banda al inicio. Los CSV y JSON contienen los márgenes de tensión DC, excursión del 5 %, frecuencia, corriente y potencia de bus, corriente y tensión de pack, SoC, SoH y modulación. Los tres mínimos RMS de fase durante los primeros 60 ms están por encima de 109,59 V. Se usa una ventana deslizante igual al período previo y prehistoria periódica reconstruida, y la RMS se presenta como métrica adicional. La corriente AC máxima reconstruida en abc es aproximadamente 16,25 A de pico por fase para PI. La potencia PCC y P_ref_eff son medias de los últimos 100 ms, aproximadamente 3599,9 y 3639 W para PI. La frecuencia cercana a 60 Hz debe interpretarse junto con ambas potencias.

No se observó saturación de modulación ni del convertidor DC/DC en las muestras. En S4 con PI, la modulación máxima es 0,94827 y el menor margen entre tensión de puente disponible y solicitada es solo 0,208 V RMS. En feedforward ese margen mínimo es 0,292 V. La banda de criterios y la capacidad de modulación son condiciones diferentes. Las mediciones se limitan a estos escenarios y al modelo promediado. Un cálculo independiente de los primeros 30 ms en S4, con DOP853 a 10⁻⁸/50 µs y 10⁻¹⁰/25 µs, reproduce los mínimos del piloto con diferencias máximas de 5,6×10⁻⁷ V. La sensibilidad del horizonte completo a un segundo integrador no se calculó en esta campaña.

## Estabilidad de las órbitas

En los ocho puntos previos y los ocho posteriores, se construyó el Jacobiano del campo rápido rotante mediante diferencias centrales con pasos escalados 10⁻⁵ y 5×10⁻⁶. La matriz monodrómica es `exp(A T)`. La tangente de fase se construye a partir de los estados eléctricos y θ y se proyecta su única dirección neutra. SoC y throughput quedan congelados, mientras Vrc y ξ_ac permanecen dinámicos. El máximo residuo de la tangente de fase es del orden de 10⁻¹¹. Todos los radios espectrales transversales de los puntos previos y posteriores están entre aproximadamente 0,99957 y 0,99960, dominados por la polarización lenta RC. Las listas de multiplicadores y autovalores del generador se conservan en JSON. La comprobación con perturbaciones a ambos lados de los estados no encontró cambios de rama de modulación, saturación DC/DC ni signo de potencia BESS en los puntos evaluados. Las órbitas están sin saturación. Una trayectoria entre ellas puede cambiar de régimen, por lo que la linealización es local. Los exponentes imaginarios obtenidos del logaritmo de multiplicadores tienen la ambigüedad de múltiplos de 2π/T.

Las cuatro raíces posteriores del modo PI se inicializaron desde el estado final del transitorio, reanclado en fase, con SoC y throughput finales congelados. La búsqueda inicial desde la raíz previa no cerró en S4. El reanclaje proporcionó cierre de raíz e integración periódica, sin modificar parámetros. Los parámetros de los nuevos estados se obtuvieron únicamente de S1–S4. No se ha demostrado estabilidad global ni robustez frente a todas las perturbaciones.

## Dictamen y siguientes escenarios

Dentro del piloto S1–S4, ambas arquitecturas sencillas satisfacen los criterios evaluados, incluido el mínimo instantáneo de tensión. El PI reduce el error de régimen y tiene el menor margen de modulación en S4. El resultado no requiere implementar automáticamente una cascada de corriente y tensión. Las ganancias ya están fijadas en `b72e108`; H1–H5 pueden utilizarse como regresión posterior y no son verificación independiente del regulador.

Para una verificación independiente posterior se proponen combinaciones no utilizadas en diseño ni en H1–H5, por ejemplo temperaturas de celda de 35 y 55 °C, irradiancias de 700 y 900 W/m², SoC de 0,22 y 0,75, capacidades de 36 y 40 Ah, escalones de 15 % y 30 % y fases de conexión distintas de cero. Deben definirse explícitamente sus combinaciones y su admisibilidad antes de ejecutarlos. Las pruebas de tolerancias, el régimen de saturación y el efecto de medición/filtrado permanecen dentro del alcance de esa etapa posterior.

Para reproducir el piloto desde la raíz del repositorio:

```bash
export PYTHONPATH=src OPENBLAS_NUM_THREADS=1
.venv-cbo/bin/python -m validation.bat26_pcc_pilot
.venv-cbo/bin/python -m validation.bat26_pcc_trajectory
.venv-cbo/bin/python -m validation.bat26_pcc_refine
.venv-cbo/bin/python -m validation.summarize_bat26_pcc_pilot
.venv-cbo/bin/python -m unittest validation.test_bat26_pcc_control validation.test_bat26_pcc_feasibility validation.test_bat26_vsg_verification
```

Las doce pruebas finalizaron correctamente. Los resultados están en `outputs/analysis/bat26_vsg_pcc_control/`, incluidos los NPZ de trayectorias, resumen CSV, datos de raíz y de Floquet, criterios y registros.

![Tensión PCC durante el escalón](../outputs/analysis/bat26_vsg_pcc_control/pilot_voltage.png)
