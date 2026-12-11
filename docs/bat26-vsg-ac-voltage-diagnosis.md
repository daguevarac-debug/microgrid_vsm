# Diagnóstico de tensión AC y conmutación de carga

## Alcance y resultado

Con M=126,400642 y D=629,032697 se estudian S1 (+600 W), H3 y H4 (+1200 W), sobre la trayectoria previa del modelo de 15 estados y la carga R-L nominal de 3 kW. Las ramas tienen factor de potencia 0,95 y parámetros constantes. La rama existente conserva su corriente y la nueva parte de corriente cero. El modelo agregado y el de ramas predicen la misma corriente total y tensión PCC para estas condiciones. Por tanto, representar la conexión mediante ramas no resuelve la caída AC observada. Para perseguir un seguimiento de amplitud PCC frente a cargas variables se requiere incorporar una función de regulación AC adicional y evaluarla con los límites físicos del modelo. La evidencia actual no demuestra que una arquitectura concreta pueda cumplir el umbral ni que el control evite una caída instantánea al conectar una inductancia ideal.

El controlador actual fija 110 V eficaces equivalentes en el puente cuando hay margen de modulación. La tensión PCC entra en el cálculo de potencia activa, ω y θ. No hay realimentación de amplitud PCC. La tensión del condensador y la tensión PCC difieren de la del puente debido a las impedancias LCL y la carga. La caída transitoria ocurre en las tres estrategias previamente ensayadas con diferencias inferiores a 1 mV en el mismo escalón. Es consistente con la respuesta de la carga y el filtro y con la ausencia de regulación de amplitud. La contribución causal de cada parámetro del filtro no se ha identificado mediante un barrido contrafactual independiente.

## Equivalencia y energía

Con dos ramas en paralelo, KCL da `i=i_b+i_e` y KVL da `v=R_b i_b+L_b di_b/dt=R_e i_e+L_e di_e/dt`. Si `k=R_b/L_b=R_e/L_e`, entonces `di/dt=v(1/L_b+1/L_e)-ki`. El equivalente tiene `L_eq=(1/L_b+1/L_e)^−1` y `R_eq=k L_eq`. Estas igualdades se mantienen durante el transitorio para toda distribución inicial de corriente. El resto del sistema ve la misma tensión y corriente agregadas. La condición de corriente inicial nula en la rama nueva no obliga a que el reparto inicial sea proporcional a las inductancias.

Sea `α=L_e/(L_b+L_e)` y `δ=i_b−αi`. Entonces `dδ/dt=−kδ`, y la energía magnética es

`E_b+E_e = ½ L_eq |i|² + ½ (L_b+L_e) |δ|²`.

El segundo término es energía interna de reparto. Su derivada es `−2k E_interna`, que corresponde a disipación resistiva adicional asociada a esa distribución. En la conexión, la energía real de las ramas sigue siendo la energía de la rama existente. El salto de la energía representada por `L_eq` es compensado por la energía interna omitida por la representación agregada. En el modelo ideal no es pérdida física instantánea. La continuidad de corriente de ambas ramas es explícita y el modo interno decae después de cerrar el interruptor.

El prototipo calcula ambas corrientes con estados separados integrados por DOP853 y tensión común, con KCL acoplada al inductor L2. Usa como excitación la tensión del condensador archivada del modelo completo y compara su corriente agregada y su tensión PCC con la trayectoria histórica. Esta integración es una comprobación impulsada por la trayectoria archivada. La equivalencia del sistema cerrado completo se deriva además de las ecuaciones anteriores, siempre que R/L coincida exactamente y las ramas estén conectadas al mismo PCC. El caso de relaciones R/L distintas requiere un estado interno que influye en la dinámica agregada y queda fuera de este ensayo.

Para S1 el modo interno inicial es 0,205833 J. En H3 y H4 es 0,352857 J. La integral de la disipación interna sobre 60 ms es 0,205890 y 0,352954 J, respectivamente. El error de cuadratura con paso de 25 µs es inferior a 0,000097 J. Se verifican KCL, KVL y balance instantáneo del conjunto L1–Cf–L2 y las dos cargas. Los errores se registran en `parallel_results.json`. Las corrientes agregadas y tensiones PCC del prototipo difieren como máximo de los archivos históricos en aproximadamente 1,2 µA y 1,1 µV, respectivamente. La comparación usa interpolación cúbica de los estados archivados. Refinar las tolerancias del integrador y el paso máximo de las ramas cambia las corrientes menos de 10⁻⁹ A.

## Medidas de tensión

La amplitud equivalente es `||v_abc||/√3`. La RMS deslizante corresponde a la fase a, `sqrt(∫v_a² dt/T)`, con ventana de longitud T igual al período periódico previo. Se reconstruye la prehistoria periódica y se usa el período obtenido, aproximadamente 16,665 ms. Las duraciones son acumuladas dentro de los primeros 60 ms, con interpolación lineal de cruces. Recuperación es el último cruce ascendente de 104,5 V dentro de esa ventana. Una celda RMS sin recuperación significa que la señal no estuvo por debajo del umbral durante la ventana examinada. No se introduce un criterio normativo nuevo y la clasificación FAIL previa se mantiene.

| Caso | Mínimo instantáneo (V) | Instante (ms) | Duración bajo 104,5 V (ms) | Recuperación (ms) | Mínimo RMS fase a (V) |
|---|---:|---:|---:|---:|---:|
| S1 | 102,548 | 0,273 | 0,566 | 0,980 | 106,200 |
| H3 | 98,487 | 0,273 | 2,526 | 10,083 | 105,505 |
| H4 | 98,487 | 0,273 | 2,526 | 10,083 | 105,505 |

Los mínimos de la tabla se obtienen sobre muestras de 12,5 µs y difieren ligeramente de los mínimos densos previos de 102,547 y 98,485 V a unos 0,277 y 0,276 ms. El cambio de paso de 25 a 12,5 µs modifica los mínimos RMS menos de 0,00015 V y la duración instantánea hasta 0,010 ms. La respuesta del puente permanece en 110 V equivalentes durante los 60 ms, con Vdc de 348,47–351,38 V en S1 y 345,52–351,38 V en H3. En H4 Vdc está entre 334,78 y 339,98 V. Estos valores exceden la tensión mínima de 327,50 V calculada para síntesis nominal con modulación máxima 0,95. Los perfiles de puente, condensador y PCC, y la descomposición resistiva e inductiva de fase a, se archivan en CSV. El análisis de disponibilidad corresponde al modelo de inversor promediado y al margen de modulación fijado.

## Propuesta de regulación

Una compensación de caída basada en corriente y modelo de impedancia puede ajustar la referencia del puente con complejidad moderada, pero depende de los parámetros y del desfase de la corriente. Una realimentación exterior de amplitud PCC en coordenadas dq podría corregir el error persistente, con una referencia sincronizada con θ. Una cascada con tensión exterior y corriente interior permitiría definir explícitamente el comportamiento del filtro y los límites de corriente, al precio de más estados, mediciones y bandas de control. La impedancia virtual puede modificar el reparto y amortiguamiento, y también causa caídas de tensión dependientes de corriente. Su efecto debe analizarse junto al lazo de tensión.

Pogaku, Prodanović y Green presentan modelado y análisis de control en una microrred autónoma basada en inversores, incluidos los lazos internos y su estabilidad. Guerrero y colaboradores estudian el diseño de impedancia de salida para inversores en paralelo. Estas contribuciones motivan la arquitectura propuesta y sus compromisos, sin transferir directamente sus ganancias o resultados a esta planta. [Pogaku et al., 2007](https://doi.org/10.1109/TPEL.2006.890003) · [Guerrero et al., 2005](https://ieeexplore.ieee.org/document/1490703/)

Una futura implementación debe usar la tensión PCC completa y el estado angular GFM existente, convertir señales abc a dq con una convención documentada, imponer el límite vectorial de modulación derivado de Vdc y la capacidad de corriente, y aplicar antiwindup coherente con la saturación real. Deben evaluarse márgenes de estabilidad, eventos de saturación y recuperación, transferencia entre regímenes y sensibilidad del modelo. No se han elegido ganancias ni se ha implementado ese controlador. La fase de carga, el interruptor ideal y los estados iniciales importan para la interpretación del mínimo.

## Reproducción y archivos

`outputs/analysis/bat26_vsg_ac_diagnosis/` contiene los CSV de trayectorias, JSON con métricas y residuos, registros de ejecución y pruebas y la figura. Los archivos previos de auditoría y verificación permanecen disponibles.

![Tensiones y energía de las ramas](../outputs/analysis/bat26_vsg_ac_diagnosis/voltage_energy.png)

```bash
export PYTHONPATH=src OPENBLAS_NUM_THREADS=1
.venv-cbo/bin/python -m validation.bat26_ac_parallel_diagnosis
.venv-cbo/bin/python -m validation.plot_bat26_ac_diagnosis
.venv-cbo/bin/python -m unittest validation.test_bat26_ac_parallel_diagnosis validation.test_bat26_vsg_verification
```
