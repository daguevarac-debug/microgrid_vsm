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
