# Revisión para el Director de Tesis — Consolidación del Objetivo 2 y Puerta hacia el Objetivo 3

**Programa:** Maestría en Ingeniería Eléctrica — Universidad Nacional de Colombia  
**Rama de consolidación:** `feat/bat26-obj2-scientific-consolidation` (base `7e63906`)  
**Propósito:** Presentar al director de tesis qué se ha demostrado, qué **no** se ha demostrado, cuáles son las limitaciones estructurales vigentes, qué decisiones requieren su aprobación explícita, una **propuesta acotada de cierre del Objetivo 2** y una **propuesta de trabajo para el Objetivo 3** (sin iniciarlo ni redefinir su formulación oficial).

> [!IMPORTANT]
> Este documento **no declara la aprobación definitiva del Objetivo 2**, no declara validación experimental ni inicia el Objetivo 3. Las decisiones **D1–D5** permanecen pendientes de aprobación del director.

---

## 1. Qué se ha demostrado (con trazabilidad verificable)

1. **Coherencia del modelo eléctrico completo en un único solver global:** Se integró la cadena FV (`datasheet_consistent`, $N_s = 54$) + enlace DC ($340\ \text{V}$) + inversor promediado + filtro LCL + carga R-L ($3\ \text{kW}$, $\text{FP}=0{,}95$) + BESS-SLB Nissan Leaf $96\text{s}2\text{p}$ ($Q_{\text{nom}}=66\ \text{Ah}$, $Q_{\text{init}}=44{,}1\ \text{Ah}$) + controlador GFM clásico (`GFMController` / `PCCVoltageGFM`) con residuos de balance DC $< 10^{-12}\ \text{W}$ y concordancia numérica entre Radau, LSODA y DOP853 ($\le 1{,}28\times 10^{-4}\ \text{V}$ en $V_{\text{ac}}$).
2. **Impacto del envejecimiento operativo bajo datos meteorológicos estimados (`BLAST-Lite 1.1.0`, 1000 días, Uribia):** En simulación cuasiestática diaria con datos estimados de `NASA POWER` (2023–2025, no mediciones locales sobre la microrred), la pérdida relativa interna calendario ($13{,}653\ \%$) domina sobre la cíclica ($8{,}151\ \%$) en `P2`, reduce el SoH final a $52{,}250\ \%$ sobre $66\ \text{Ah}$ (día 836 en `P3` con $+5\ ^\circ\text{C}$ al alcanzar $\text{SoH}_{\min}=50\ \%$), y muestra que la ENS de `P2` con degradación ($1272{,}83\ \text{kWh}$) es **$3{,}71\times$** la de capacidad constante ($342{,}95\ \text{kWh}$), por lo que ignorar el envejecimiento subestima la ENS en aproximadamente un **$73{,}06\ \%$**.
3. **Diagnóstico físico de la caída AC submilisegundo:** Se demostró algebraica y numéricamente (mediante prototipo DOP853 excitado con $v_c$ archivada y relación $R_b/L_b = R_e/L_e$) que el modelo agregado R-L y las ramas paralelas son equivalentes en el PCC, y que sin realimentación de amplitud PCC la respuesta conjunta del filtro LCL y la carga R-L provoca caídas instantáneas $< 104{,}5\ \text{V}$ en $\approx 0{,}276\ \text{ms}$ (`102,547 V` en $+20\ \%$, ocultas con el muestreo de $0{,}5\ \text{ms}$; y `98,485 V` en $+40\ \%$, ya detectables con muestreo de $0{,}5\ \text{ms}$).
4. **Eficacia causal y límites físicos de la regulación PCC (`PCCVoltageGFM`):** Con parámetros congelados ($k_{\text{ff}}=0{,}334\ \Omega$, $K_p=0{,}1$, $K_i=1\ \text{s}^{-1}$, $K_{\text{aw}}=20\ \text{s}^{-1}$ con anti-windup por **retrocálculo / *back-calculation***, y $M=126{,}400642$, $D=629{,}032697$), ambos modos (*feedforward* y *PI + feedforward*) cumplieron todos los criterios en los 4 escenarios de diseño (`S1–S4`, $V_{\text{ac,mín}} = 106{,}091\ \text{V}$ en PI) y obtuvieron **8 PASS, 4 FAIL y 1 REVIEW** entre los 13 casos acumulados por estrategia. Entre los 4 escenarios independientes (`J1–J4`), **únicamente `J1` obtuvo PASS**. Asimismo, se identificaron con precisión los 4 `FAIL` (`H3, H4, J2, J3`) en escalones $+30\ \%/+40\ \%$ y el `REVIEW` de `J4` por saturación de modulación ($m_{\max}=0{,}95$), conservando el carácter diagnóstico de `H2` y `H5` al $50\ \%$ de SoH.
5. **Estabilidad periódica local (Floquet) en los puntos ensayados:** Las 36 órbitas previas y posteriores de la campaña final cerraron periódicamente ($< 1{,}6\times 10^{-12}$), con **28 PASS** transversales ($\rho \approx 0{,}99956\text{–}0{,}99959$, proyectando únicamente la tangente de fase identificada sin descartar modos lentos próximos a 1) y **8 REVIEW** en órbitas saturadas, verificados con derivada direccional ($< 9\times 10^{-11}$).

---

## 2. Qué NO se ha demostrado

1. **No hay validación experimental ni HIL:** No se han realizado mediciones en banco físico, pruebas HPPC propias sobre módulos Nissan Leaf de segunda vida ni validación en tiempo real (*Hardware-in-the-Loop*).
2. **No hay optimalidad global ni superioridad algorítmica:** $(M, D) = (126{,}400642,\; 629{,}032697)$ proviene de una búsqueda finita con Sobol (4 propuestas) bajo los objetivos de optimización de la **arquitectura original (sin regulación PCC) y resolución de $0{,}5\ \text{ms}$**; ni CBO (mejor candidato nuevo $0{,}314784$) ni BOA (mejor candidato nuevo $0{,}308483$) superaron al incumbente histórico `(120, 2000)` ($0{,}308449$), y $(M, D)$ **no** fueron reoptimizados tras añadir `PCCVoltageGFM`.
3. **No existe un intervalo continuo de operación ni garantía universal de estabilidad:** El desempeño `PASS` está acotado estrictamente a los **8 puntos discretos ensayados** (`S1–S4`, `H1`, `H2`, `H5`, `J1`). La estabilidad de Floquet es local (pequeña señal alrededor de órbitas congelando SoC y $z_{\text{deg}}$) y no prueba estabilidad global de gran señal ni ante cruces de saturación.
4. **No se ha implementado FOVIC ni comparación multi-estrategia definitiva:** El controlador implementado es un **VSG clásico** (con extensión opcional de regulación de amplitud PCC). La estrategia fraccionaria **FOVIC** y la comparación frente a *droop* y *V-f* no forman parte del alcance cerrado.
5. **No hay electrónica DC/DC detallada ni BMS industrial:** El convertidor bidireccional del BESS se modela como adaptador algebraico con eficiencia fija ($\eta=0{,}95$) y límites hipotéticos (`10 A` pack, `20 A` bus, `5 kW` bus); no hay modelo térmico de celda acoplado, balanceo entre módulos ni protecciones reales.
6. **No hay co-simulación dinámica con red externa:** El acople con IEEE 33 (y el prototipo de interfaz de Objetivo 3) es posprocesamiento estático secuencial unidireccional (*one-way*).

---

## 3. Limitaciones relevantes para la defensa de tesis

- **Saturación de modulación a $340\ \text{V}$ DC:** Con $m_{\max} = 0{,}95$, la tensión mínima de bus para sintetizar $110\ \text{V}_{\text{RMS}}$ en vacío es $327{,}50\ \text{V}$, pero con caída en el filtro LCL y la carga a $3{,}6\text{–}4{,}2\ \text{kW}$ el margen desaparece en escenarios cálidos o de baja irradiancia (`H4`, `J2`, `J3`, `J4`, saturación $>98\ \%$).
- **Criterio instantáneo vs. RMS móvil de $V_{\text{ac}}$:** En `H3, H4, J2, J3`, la caída por debajo de $104{,}5\ \text{V}$ dura menos de $0{,}28\ \text{ms}$ ($\approx 0{,}017$ ciclos), mientras que la RMS móvil de 1 ciclo permanece $\ge 107{,}4\ \text{V}$. Mantener el criterio instantáneo protege el rigor conservador, pero debe explicarse claramente frente a criterios normativos RMS de red.
- **Mediciones ideales y modelo promediado:** No se modelan retardos de muestreo digital, ruido de sensores, tiempo muerto ni conmutación PWM.
- **Incertidumbre de envejecimiento (`ADR-001`):** `BLAST-Lite` opera con transferencia proporcional $q(t)/q(t_0)$ sobre $44{,}1\ \text{Ah}$ sin historia de primera vida conocida y con $R_0(\text{SoH})$ empírica no calibrada mediante HPPC.

---

## 4. Decisiones que requieren aprobación del director (pendientes)

| Decisión | Opciones / Alcance | Recomendación técnica |
|---|---|---|
| **D1 — Arquitectura de referencia del Objetivo 2** | Mantener únicamente el baseline histórico `M=80, D=1500` sin regulación PCC, **o** aprobar el conjunto ampliado `(M=126,400642, D=629,032697)` + `PCCVoltageGFM` (`PI + feedforward`) como estrategia VSG consolidada para el manuscrito. | Adoptar la **arquitectura ampliada (`PI + feedforward` con `M=126,400642, D=629,032697`)** como resultado principal del Objetivo 2, conservando `M80/D1500` como referencia histórica de comparación y regresión. |
| **D2 — Criterio de tensión AC en transitorios rápidos** | Conservar el umbral instantáneo de $104{,}5\ \text{V}$ como criterio de diseño estricto (manteniendo los 4 `FAIL` en $+30\ \%/+40\ \%$), o complementar con criterio RMS móvil de 1 ciclo para evaluación normativa en Objetivo 3. | **Conservar los 4 `FAIL` instantáneos** en el expediente del Objetivo 2 (sin reclasificación retrospectiva) y reportar la RMS móvil de 1 ciclo como métrica complementaria. |
| **D3 — Alcance de FOVIC y comparadores de control** | Cerrar el Objetivo 2 con el VSG clásico + regulación PCC y dejar FOVIC/droop/V-f explícitamente como trabajo futuro, o exigir implementación adicional antes del cierre. | **Cerrar el Objetivo 2 con VSG clásico + PCC**, documentando la evaluación previa de reutilización de FOVIC (`docs/fovic_reuse_evaluation.md`) como trabajo futuro justificado. |
| **D4 — Cierre acotado del Objetivo 2** | Aprobar el cierre del Objetivo 2 **con alcance delimitado** (validación numérica interna, estabilidad local y envejecimiento de escenario, sin validación experimental). | Aprobar el cierre técnico-científico acotado una vez revisado este expediente. |
| **D5 — Definición del caso de red y acople para el Objetivo 3** | Confirmar la red de estudio (p. ej. una red real o representativa de Colombia como Cundinamarca o San Andrés) y definir si el acople seguirá siendo secuencial *one-way* o requerirá extensión, sin alterar la formulación oficial del Objetivo 3. | Entregar el archivo fuente y los 8 ítems de información listados en [docs/objective_3_preparation.md](objective_3_preparation.md) antes de iniciar la implementación del Objetivo 3. |

---

## 5. Propuesta de cierre del Objetivo 2 (alcance delimitado)

Se propone dar por **técnicamente cumplido el Objetivo 2** bajo la siguiente delimitación explícita de tesis:
1. **Estrategia determinada:** Controlador *grid-forming* basado en máquina síncrona virtual clásica (`GFMController`) con supervisión de disponibilidad DC/BESS y regulación causal de amplitud en el PCC (`PCCVoltageGFM` en modo *PI + feedforward* con anti-windup por **retrocálculo**), integrado en un único sistema ODE de 16 estados (`15` físicos + `xi_ac` en la variante PCC; `16` con `xi_bess_vdc` en la variante histórica de bus DC).
2. **Puntos discretos validados:** Cumplimiento integral de criterios de frecuencia, enlace DC, límites BESS-SLB ($96\text{s}2\text{p}$, $\text{SoH}\ 50\text{–}66{,}8\ \%$), tensión AC instantánea ($\ge 104{,}5\ \text{V}$) y estabilidad transversal de Floquet en los **8 puntos discretos `PASS`** (`S1–S4`, `H1`, `H2`, `H5`, `J1`, con escalones discretos de $+15\ \%$ en `J1` y $+20\ \%$ en `S1–S4, H1, H2, H5`, conservando el carácter diagnóstico de `H2` y `H5` al $50\ \%$ de SoH), sin inferir una frontera continua.
3. **Limitación física documentada:** Saturación de modulación ($m=0{,}95$) y caídas submilisegundo $< 104{,}5\ \text{V}$ documentadas en escalones severos ($+30\ \%$ y $+40\ \%$) y condiciones adversas (`H3, H4, J2, J3, J4`), sin ocultar resultados negativos.
4. **Envejecimiento acoplado:** Caracterización de 1000 días con `BLAST-Lite 1.1.0` bajo datos meteorológicos estimados de Uribia como insumo de sensibilidad operativa de segunda vida.

---

## 6. Propuesta metodológica de trabajo para el Objetivo 3 (sin iniciarlo)

La utilización de una red colombiana específica y el acoplamiento secuencial *one-way* constituyen **propuestas metodológicas sujetas a aprobación del director (D5)** y **no redefinen el Objetivo 3 oficial** de la tesis (*implementar la estrategia*). Una vez aprobadas las decisiones **D1–D5**, la ejecución se estructurará en cuatro fases apoyadas en la interfaz preparada en [docs/objective_3_preparation.md](objective_3_preparation.md) y [src/objective3_main.py](../src/objective3_main.py):

1. **Fase 3.1 — Recepción, inventario y validación topológica de la red:** Auditar el archivo fuente (DIgSILENT PowerFactory / pandapower / OpenDSS), verificar bases, transformadores, cargas, generación existente, PCC y reproducir el flujo base convergido sin alterar el núcleo Obj. 1–2.
2. **Fase 3.2 — Definición de equivalencia eléctrica y escalamiento:** Definir si la microrred opera a escala nominal ($3\text{–}5\ \text{kW}$ en baja tensión) o mediante agregación/escalamiento justificado al punto de interconexión MV/LV, evitando doble conteo de cargas y explicitando la política de potencia reactiva ($Q_{\text{PCC}}$).
3. **Fase 3.3 — Campaña de escenarios y perturbaciones con degradación:** Ejecutar la matriz de escenarios operativos (irradiancia, temperatura, demanda, niveles de SoH de segunda vida provenientes de la trayectoria de 1000 días y contingencias/escalones) contrastando casos con y sin BESS-SLB y con/sin degradación.
4. **Fase 3.4 — Consolidación de indicadores de red y redacción del Capítulo 4:** Evaluar perfiles nodales de tensión, cargabilidad de líneas, pérdidas técnicas, energía no suministrada y métricas dinámicas locales en el PCC, manteniendo explícito el alcance del acople implementado.
