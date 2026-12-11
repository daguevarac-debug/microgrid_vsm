# Consolidación Científica del Objetivo 2 — Microrred Aislada FV + BESS-SLB con Inversor Grid-Forming

**Rama de trabajo:** `feat/bat26-obj2-scientific-consolidation`  
**Commit base:** `7e6390693ce1a5408c462dfb52b76eb3a8ac9f14` (`feat/bat26-vsg-pcc-final-verification`)  
**Alcance:** Expediente científico consolidado del Objetivo 2 (determinación de la estrategia de control de inercia virtual del inversor *grid-forming* acoplado al almacenamiento de segunda vida), sin diseño de nuevos controladores, sin nuevas campañas de optimización, sin repetición de BLAST-Lite, sin modificación del manuscrito `v15` y sin inicio del Objetivo 3.

---

## 1. Resumen ejecutivo y estado de madurez

Este documento reúne y contrasta la evidencia científica acumulada desde el cierre preliminar del Objetivo 2 (`M = 80`, `D = 1500`) hasta la verificación final de la arquitectura ampliada con regulación causal de tensión en el PCC (`7e63906`). A lo largo de nueve hitos trazables en GitHub y respaldados en Google Drive (campaña operativa de 1000 días), se consolidaron tres resultados centrales:

1. **Envejecimiento operativo acoplado (1000 días, Uribia, BLAST-Lite 1.1.0):** La operación cuasiestática diaria bajo datos meteorológicos estimados de Uribia (`NASA POWER` 2023–2025) mostró que las pérdidas relativas internas calendario dominan sobre las cíclicas en clima cálido (`P2`: $q_{\text{Loss},t}=13{,}653\ \%$ frente a $q_{\text{Loss,EFC}}=8{,}151\ \%$, alcanzando $\text{SoH}_{\text{fin}} = 52{,}250\ \%$ sobre $66\ \text{Ah}$ frente a $54{,}324\ \%$ en el perfil sintético `P0` a $25\ ^\circ\text{C}$), y que un incremento térmico de $+5\ ^\circ\text{C}$ (`P3`) precipita el cruce del umbral $\text{SoH}_{\min} = 50{,}0\ \%$ en el **día 836**. La energía no suministrada (ENS) de `P2` con degradación ($1272{,}83\ \text{kWh}$) es **$3{,}71\times$** la obtenida con capacidad constante ($342{,}95\ \text{kWh}$); inversamente, la hipótesis de capacidad constante subestima la ENS en aproximadamente un **$73{,}06\ \%$** respecto al escenario degradable.
2. **Sintonización paramétrica de inercia y amortiguamiento ($M, D$) y diagnóstico físico de tensión AC:** La búsqueda minimax restringida sobre 4 escenarios de diseño (`S1–S4`) en la **arquitectura original de 15 estados (sin regulación PCC) y con resolución temporal histórica de $0{,}5\ \text{ms}$** seleccionó provisionalmente el par Sobol $(M, D) = (126{,}400642\ \text{W}\cdot\text{s}^2/\text{rad},\; 629{,}032697\ \text{W}\cdot\text{s}/\text{rad})$ con objetivo $J = 0{,}306434$ (frente a $0{,}342870$ en `M80/D1500`), sin demostración de optimalidad global ni superioridad estadística frente a CBO (mejor candidato nuevo $0{,}314784$; incumbente conservado $0{,}308449$) o BOA (mejor candidato nuevo $0{,}308483$; incumbente conservado $0{,}308449$). La verificación independiente (`H1–H5`) con malla densa de $50\ \mu\text{s}$ reveló caídas submilisegundo de tensión AC instantánea por debajo de $104{,}5\ \text{V}$ en todos los casos (`102,547 V` en $+20\ \%$ y `98,485 V` en $+40\ \%$); los incumplimientos del $+20\ \%$ quedaban ocultos con el muestreo histórico de $0{,}5\ \text{ms}$ (`104,575 V`), mientras que los del $+40\ \%$ ya eran detectables con dicha resolución (`102,433 V` en `H4`). El diagnóstico físico demostró analítica y numéricamente la equivalencia agregada entre ramas R-L paralelas con idéntica relación $R/L$ (usando la tensión del condensador archivada como excitación en el prototipo DOP853), atribuyendo la caída a la respuesta conjunta del filtro LCL y la carga R-L ante la ausencia de realimentación de amplitud PCC.
3. **Regulación causal de amplitud PCC y verificación final (`S1–S4`, `H1–H5`, `J1–J4`):** La incorporación de `PCCVoltageGFM` en modo *feedforward* ($k_{\text{ff}} = 0{,}334\ \Omega$) y *PI + feedforward* ($K_p = 0{,}1$, $K_i = 1\ \text{s}^{-1}$, $K_{\text{aw}} = 20\ \text{s}^{-1}$ con anti-windup por **retrocálculo / *back-calculation***) resolvió la caída transitoria en los cuatro escenarios de diseño `S1–S4` (`PASS`, $V_{\text{ac,mín}} = 106{,}091\ \text{V}$ en PI frente a $102{,}547\ \text{V}$ sin regulación). En la campaña final acumulada de **13 escenarios** por modo (`S1–S4`, `H1–H5`, `J1–J4`), ambos modos obtuvieron exactamente **8 PASS, 4 FAIL y 1 REVIEW**, con **únicamente `J1` en estado PASS entre los cuatro escenarios independientes (`J1–J4`)**. Los 4 `FAIL` (`H3`, `H4`, `J2`, `J3`) corresponden a incumplimientos submilisegundo ($0{,}097$–$0{,}273\ \text{ms}$) del límite inferior instantáneo de diseño ($104{,}5\ \text{V}$) ante escalones del $+30\ \%$ y $+40\ \%$, con saturación de modulación ($m_{\max} = 0{,}95$) presente en `H4`, `J2`, `J3` y `J4`. Todas las 36 órbitas previas y posteriores fueron admisibles (residuo periódico $< 1{,}6\times 10^{-12}$) y el análisis de Floquet entregó **28 PASS locales y 8 REVIEW** (órbitas posteriores con modulación limitada).

**Distinción epistemológica obligatoria:** Ninguno de estos resultados constituye validación experimental en laboratorio, demostración de optimalidad global, frontera continua de operación ni garantía universal de estabilidad.

---

## 2. Configuración de referencia verificada en el repositorio

La siguiente tabla separa estrictamente los **valores documentados** (hojas de datos, literatura y archivos de entrada), los **parámetros derivados** (calculados algebraicamente o ajustados en STC) y las **hipótesis de diseño / fixtures provisionales** verificados en [src/config.py](../src/config.py), [src/pv_model.py](../src/pv_model.py), [docs/model_assumptions.md](model_assumptions.md), [docs/bat26-53-leaf-48module-pack.md](bat26-53-leaf-48module-pack.md) y [ADR-001](adr/ADR-001-blast-lite-capacity-aging.md).

| Subsistema | Parámetro | Valor verificado | Clasificación | Fuente / Trazabilidad en repositorio |
|---|---|---|---|---|
| **Arreglo FV** | Módulo de referencia | `LONGi LR7-54HJD-500M` ($500\ \text{Wp}$ STC) | Documentado | `src/config.py` L120–128 |
| **Arreglo FV** | Configuración serie/paralelo | $10$ en serie $\times$ $1$ rama ($5\ \text{kWp}$ STC) | Hipótesis de diseño | `src/config.py` L141–143 (`8` módulos daba $V_{\text{oc}} < 340\ \text{V}$) |
| **Arreglo FV** | STC módulo ($V_{\text{oc}}, I_{\text{sc}}, V_{\text{mp}}, I_{\text{mp}}$) | $41{,}35\ \text{V}$, $15{,}30\ \text{A}$, $34{,}17\ \text{V}$, $14{,}63\ \text{A}$ | Documentado | `src/config.py` L124–127 |
| **Arreglo FV** | Coeficientes térmicos ($\alpha_{I_{\text{sc}}}, \beta_{V_{\text{oc}}}$) | $+0{,}00765\ \text{A}/^\circ\text{C}$ ($+0{,}050\ \%/^\circ\text{C}$), $-0{,}086835\ \text{V}/^\circ\text{C}$ ($-0{,}210\ \%/^\circ\text{C}$) | Derivado de datasheet | `src/config.py` L130–134 |
| **Arreglo FV** | Celdas en serie ($N_s$) y ajuste 1-diodo | Histórico: $N_s = 108$, $n=1{,}000131$, $R_s=0{,}000275\ \Omega$, $R_{\text{sh}}=10000\ \Omega$. Corregido (`datasheet_consistent`): $N_s=54$, $n=1{,}033979$, $R_s=0{,}183529\ \Omega$, $R_{\text{sh}}=9544{,}74\ \Omega$ | Derivado (ajuste STC) | `src/config.py` L128, L138–140; `src/pv_model.py` L214–239 |
| **Enlace DC e inversor** | $V_{\text{dc,nom}}$, $C_{\text{dc}}$, $\eta_{\text{inv}}$, $V_{\text{UVLO}}$ | $340\ \text{V}$, $2\ \text{mF}$, $0{,}97$, $200\ \text{V}$ | Hipótesis de diseño | `src/config.py` L72, L145–146, L197 |
| **Enlace DC e inversor** | $m_{\max}$, $f_{\text{nom}}$, $V_{\text{LN,RMS}}$ | $0{,}95$, $60\ \text{Hz}$ ($\omega_{\text{ref}} = 120\pi\ \text{rad/s}$), $110\ \text{V}_{\text{RMS}}$ | Hipótesis de diseño | `src/config.py` L57–61, L90 |
| **Enlace DC e inversor** | $V_{\text{dc,mín,req}}$ para $110\ \text{V}$ con $m_{\max}=0{,}95$ | $2\sqrt{2}\cdot 110 / 0{,}95 = 327{,}502088\ \text{V}$ | Derivado | `src/config.py` L62–64, L219–257 |
| **Filtro LCL** | $L_1, R_1, C_f, R_d, L_2, R_2$ | $1\ \text{mH}, 0{,}05\ \Omega, 10\ \mu\text{F}, 1\ \text{M}\Omega, 1\ \text{mH}, 0{,}05\ \Omega$ | Hipótesis de diseño | `src/config.py` L78–83 |
| **Filtro LCL** | Frecuencia de resonancia $f_{\text{res}}$ | $\approx 2250{,}8\ \text{Hz}$ | Derivado | `docs/model_assumptions.md` L187–189 |
| **Carga AC** | Carga trifásica R-L balanceada | $P_{\text{nom}} = 3000\ \text{W}$ a $110\ \text{V}$, $\text{FP} = 0{,}95$ inductivo; escalones $+20\ \%$ ($3{,}6\ \text{kW}$), $+30\ \%$ ($3{,}9\ \text{kW}$), $+40\ \%$ ($4{,}2\ \text{kW}$) | Hipótesis de diseño | `src/config.py` L155–158; `outputs/analysis/bat26_vsg_pcc_final/protocol.json` |
| **BESS-SLB** | Topología del banco Nissan Leaf | $48$ módulos $2\text{s}2\text{p}$ en serie ($96\text{s}2\text{p}$, 1 cadena, 192 celdas) | Hipótesis de diseño | `docs/bat26-53-leaf-48module-pack.md` L7 |
| **BESS-SLB** | Capacidad nominal nueva ($Q_{\text{nom,ref}}$) | $66\ \text{Ah}$ (unidad $2\text{p}$ y módulo $2\text{s}2\text{p}$) | Documentado (Braco 2020/2021) | `src/config.py` L189; `ADR-001` L22 |
| **BESS-SLB** | Capacidad efectiva inicial ($Q_{\text{init,case}}$) | $44{,}1\ \text{Ah}$ ($\text{SoH}_{\text{init}} = 44{,}1/66 = 66{,}818\ \%$) | Hipótesis de escenario (no medición Braco $43{,}5\ \text{Ah}$ ni BLAST $46/46{,}2\ \text{Ah}$) | `src/config.py` L190; `ADR-001` L23–26 |
| **BESS-SLB** | Tensión nominal y rango del pack | $V_{\text{nom}} = 48 \times 7{,}5 = 360\ \text{V}$; rango derivado $240\text{–}398{,}4\ \text{V}$ ($5{,}0\text{–}8{,}3\ \text{V}$/módulo, Braco 2021; nota: Braco 2023 reporta $403{,}2\ \text{V}$ máx. pack) | Documentado / Derivado | `docs/bat26-53-leaf-48module-pack.md` L7, L15 |
| **BESS-SLB** | Energía ideal del pack | $15{,}876\ \text{kWh}$ totales; $12{,}7008\ \text{kWh}$ en ventana $\text{SoC}\ 10\text{–}90\ \%$ | Derivado (ideal) | `docs/bat26-53-leaf-48module-pack.md` L9 |
| **BESS-SLB** | Parámetros 1RC y resistencia | $R_{0,\text{nom}} = 0{,}970\ \text{m}\Omega$ (Braco 2023 $R_{\text{DC},50\%}$ a 10 s); $k_R = 1$; OCV/R1/C1 de tabla interna | Documentado parcial / Hipótesis | `src/config.py` L188; `docs/bat26-49-methodology-equations.md` L64–66 |
| **BESS-SLB / DC-DC** | Límites históricos vs. fixtures pack 48s | Histórico `config.py`: $66\ \text{A}$, $22{,}44\ \text{kW}$. Pack `BAT26-53/55`: $\eta_{\text{ch}}=\eta_{\text{dis}}=0{,}95$, $|I_{\text{pack}}|\le 10\ \text{A}$, $|I_{\text{bus}}|\le 20\ \text{A}$, $|P_{\text{bus}}|\le 5\ \text{kW}$, $\text{SoC}\in[0{,}10, 0{,}90]$, $\text{SoH}\ge 0{,}50$ | Hipótesis / Fixtures de prueba | `src/config.py` L179–187; `docs/bat26-53-leaf-48module-pack.md` L31–33 |
| **Envejecimiento** | Motor de degradación lenta | `BLAST-Lite 1.1.0` (`Lmo_Gr_NissanLeaf66Ah_2ndLife_Battery`); transferencia $Q_{\text{eff}}(t)=Q_{\text{case}}\cdot q(t)/q(t_0)$ | Documentado (código externo) / Hipótesis de transferencia | `ADR-001` L28–38; Drive `manifest_stage3_1000d.json` |

---

## 3. Síntesis científica por eje de desarrollo

### 3.1 Modelado eléctrico, corrección térmica FV y acoplamiento pack–bus

- **Corrección térmica fotovoltaica (`9fb087b`, `e5a3b6f`):** La formulación histórica usaba $N_s = 108$ celdas por módulo. El modo `datasheet_consistent` ($N_s = 54$ cadenas eléctricas equivalentes, formulación térmica de Villalva para $I_0(T)$) corrigió la caída severa de potencia a alta temperatura:
  - En la **regresión preliminar no periódica de $0{,}4\ \text{s}$**, a $45\ ^\circ\text{C}$ la potencia FV previa al escalón pasó de $2366{,}2\ \text{W}$ a $4341{,}7\ \text{W}$, y a $65\ ^\circ\text{C}$ el caso histórico presentó $P_{\mathrm{PV}} = 0{,}0\ \text{W}$, saturación DC/DC muestreada del **$48{,}8\ \%$** y condiciones iniciales no periódicas ($\dot{\omega} = 50\ \text{rad/s}^2$), frente a $3478{,}0\ \text{W}$ y $0\ \%$ de saturación en el modo corregido.
  - En la **regresión periódica posterior de $1{,}5\ \text{s}$**, el caso histórico a $65\ ^\circ\text{C}$ convergió a una raíz periódica con $V_{\mathrm{dc}} = 322{,}289\ \text{V} < 327{,}502\ \text{V}$ ($P_{\mathrm{PV}} = 0\ \text{W}$, $P_{\mathrm{bus}} = +2854\ \text{W}$), fallando el criterio de capacidad de tensión nominal y quedando su escalón en estado **BLOCKED**, mientras que el modo corregido logró inicialización periódica admisible (`PASS limitado`).
- **Acoplamiento pack Leaf $48\times(2\text{s}2\text{p})$ al bus DC (`5e36797`, [docs/bat26-55-pack-bus-gfm.md](bat26-55-pack-bus-gfm.md)):** El adaptador algebraico bidireccional conserva la unidad $2\text{p}$ como base del modelo 1RC ($V_{\text{pack}} = 96\,V_{\text{unit}}$, $I_{\text{pack}}$ común en la cadena), aplicando la eficiencia $\eta = 0{,}95$ una sola vez entre puertos pack y bus DC sin añadir estados ODE ni modificar la ecuación protegida del enlace DC.

### 3.2 Envejecimiento operativo a 1000 días (`cfb4b0b`, respaldo Drive `BAT26-56`)

Se ejecutó una campaña cuasiestática continua de 1000 días ($24\,000\ \text{h}$, `2023-01-01` a `2025-09-26`, incluyendo `2024-02-29` bisiesto, 0 valores faltantes) utilizando `NASA POWER` como **fuente de datos meteorológicos estimados** para Uribia, La Guajira ($T_{\text{amb,prom}} = 28{,}45\ ^\circ\text{C}$, no mediciones directas sobre la microrred) y el perfil residencial normalizado `IEEE European LV`. Al verificar la continuidad sobre el prefijo anual 2023 (`P1–P5`, `deg` y `const`), la diferencia máxima registrada en SoH fue $\max|\Delta| = 9{,}503\times 10^{-7}\ \text{pp}$ (asociada a la frontera `2023-12-31 23:00` / `2024-01-01 00:00`), con $0{,}0$ de diferencia en *throughput* y EFC.

| Escenario | Modo | Días | $\text{SoH}_{\text{fin}}$ [%] | $Q_{\text{eff,fin}}$ [Ah] | $R_{0,\text{1RC}}$ [$\text{m}\Omega$] | $q_{\text{Loss},t}$ [%] | $q_{\text{Loss,EFC}}$ [%] | $\text{EFC}_{\text{eff}}$ | $\text{EFC}_{\text{BLAST}}$ | ENS [kWh] | Cob. [%] |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `P0` (sintético $0{,}5\ \text{C}$, $25\ ^\circ\text{C}$) | `deg` | 1000 | 54,324 | 35,854 | — | 9,582 | 9,117 | 800,00 | 711,45 | — | — |
| `P1` (A, $25\ ^\circ\text{C}$, res. 15%) | `deg` | 1000 | 54,866 | 36,212 | 1,408 | 9,481 | 8,406 | 738,71 | 659,94 | 1025,78 | 94,50 |
| `P2` (A, $T_{\text{amb}}$, res. 15%) | `deg` | 1000 | 52,250 | 34,485 | 1,433 | 13,653 | 8,151 | 741,16 | 641,36 | 1272,83 | 93,17 |
| `P2` (A, $T_{\text{amb}}$, res. 15%) | `const` | 1000 | 66,818 | 44,100 | 1,292 | 13,762 | 7,791 | 709,68 | 615,10 | 342,95 | 98,16 |
| `P3` (A, $T_{\text{amb}}+5\ ^\circ\text{C}$, res. 15%) | `deg` | **836*** | **49,990** | **32,993** | **1,455** | 18,682 | 6,504 | 621,03 | 520,42 | 1309,72* | 91,60* |
| `P4` (A, $T_{\text{amb}}$, res. 10%) | `deg` | 1000 | 52,042 | 34,347 | 1,435 | 13,529 | 8,585 | 779,54 | 672,97 | 899,55 | 95,17 |
| `P5` (C, $T_{\text{amb}}$, res. 15%) | `deg` | 1000 | 54,134 | 35,729 | 1,415 | 12,350 | 6,632 | 601,01 | 529,88 | 14749,45 | 60,44 |

*\*`P3` cruzó $\text{SoH}_{\min} = 50{,}0\ \%$ en el día 836 y detuvo su operación conforme a `ADR-001`; sus acumulados corresponden a 836 días.*

**Hallazgos y límites:**
- Debe distinguirse que $q_{\text{Loss},t}$ y $q_{\text{Loss,EFC}}$ son **pérdidas relativas internas** del estado normalizado $q$ de `BLAST-Lite` (que inicia en $1{,}0$ sobre $Q_{\text{init,case}} = 44{,}1\ \text{Ah}$), mientras que las variaciones de $\text{SoH}$ expresadas en **puntos porcentuales (pp)** se refieren a la capacidad nominal nueva $Q_{\text{nom,ref}} = 66\ \text{Ah}$ (por ejemplo, en `P2`, el SoH cae $14{,}568\ \text{pp}$, de $66{,}818\ \%$ a $52{,}250\ \%$).
- En Uribia (`P2`), la pérdida calendario interna ($13{,}653\ \%$) supera a la cíclica ($8{,}151\ \%$) y produce mayor degradación que `P0` pese a menor ciclado.
- La ENS de `P2` con degradación ($1272{,}83\ \text{kWh}$) es **$3{,}71\times$** la obtenida con capacidad constante ($342{,}95\ \text{kWh}$); la hipótesis de capacidad constante subestima la ENS en aproximadamente un **$73{,}06\ \%$** respecto al escenario degradable y el tiempo en reserva mínima en $4{,}29\times$ ($4{,}55\ \%$ frente a $19{,}51\ \%$).
- No existe validación experimental predictiva independiente del modelo de envejecimiento, la historia de primera vida es desconocida (`q_blast` inicia en $1{,}0$ sobre $44{,}1\ \text{Ah}$), y la temperatura de celda se aproxima mediante $T_{\text{amb}}$ o $T_{\text{amb}}+5\ ^\circ\text{C}$ sin modelo térmico acoplado.

### 3.3 Optimización restringida de $M$ y $D$ (`605df3e`, `bbed709`, `dea67db`)

Sobre cuatro escenarios de diseño (`S1–S4`: $25/45\ ^\circ\text{C}$, $800/1000\ \text{W/m}^2$, $\text{SoC}\ 0{,}3/0{,}6$, $\text{SoH}\ 54{,}324/66{,}818\ \%$, escalón $3\to 3{,}6\ \text{kW}$, horizonte $5{,}7\ \text{s}$) se minimizó el peor caso (minimax) de un objetivo adimensional de seis términos con pesos iguales ($1/6$). **Todos los objetivos de optimización de esta etapa corresponden a la arquitectura original de 15 estados (sin regulación PCC) y a la resolución temporal histórica de $0{,}5\ \text{ms}$.**

| Etapa / Método | Par evaluado $(M, D)$ | Objetivo minimax $J$ | Peor RoCoF [Hz/s] | $V_{\text{ac,mín}}$ muestreado [V] | Observación / Límite |
|---|---|---:|---:|---:|---|
| Malla inicial $3\times 3$ (`605df3e`) | $(80,\; 1500)$ | $0{,}342870$ | $0{,}6369$ | $104{,}57498$ | Los 3 pares con $D=0$ fueron `BLOCKED_ROOT` (12/36 raíces) |
| Ampliación local $2\times 2$ (`605df3e`) | $(120,\; 2000)$ | $0{,}308449$ | $0{,}4262$ | $104{,}57502$ | Incumbente histórico en frontera superior ($-10{,}04\ \%$ vs `M80/D1500`) |
| CBO (`qLogEI`, 4 propuestas, `bbed709`) | Mejor nuevo: $(109{,}979,\; 1842{,}744)$ *(incumbente conservado: $120, 2000$)* | $0{,}314784$ *(inc.: $0{,}308449$)* | $0{,}4650$ | $104{,}57501$ | El mejor candidato nuevo no superó al incumbente `(120, 2000)`; alta incertidumbre GP |
| **Sobol (4 propuestas, `bbed709`)** | **$(126{,}400642,\; 629{,}032697)$** | **$0{,}306434$** | **$0{,}4135$** | **$104{,}57477$** | **Candidato provisional**; $-0{,}653\ \%$ vs `(120,2000)` |
| BOA (8 propuestas, `dea67db`) | Mejor nuevo: $(119{,}940368,\; 1999{,}090364)$ *(incumbente conservado: $120, 2000$)* | $0{,}308483$ *(inc.: $0{,}308449$)* | $0{,}4264$ | $104{,}57502$ | El mejor candidato nuevo no reemplazó al padre `(120, 2000)` en selección elitista |

**Carácter provisional:** Una única semilla por método con presupuesto reducido ($4$ u $8$ propuestas) no demuestra superioridad estadística de Sobol ni optimalidad global. En todos los candidatos factibles, el margen muestreado a $0{,}5\ \text{ms}$ respecto a $V_{\text{ac,mín}} = 104{,}5\ \text{V}$ fue de apenas $\approx 0{,}075\ \text{V}$, y la potencia PCC final en `S1` ($\approx 3357\ \text{W}$) quedó por debajo de $3600\ \text{W}$ nominales por caída de tensión y limitación de $P_{\text{ref,eff}}$.

### 3.4 Verificación independiente y diagnóstico físico de tensión AC (`1c0f74b`, `9b3680a`)

- **Resultado negativo clave (`1c0f74b`):** Al evaluar `(80, 1500)`, `(120, 2000)` y `(126.400642, 629.032697)` sobre `S1–S4` y los cinco escenarios independientes `H1–H5` (incluyendo $65\ ^\circ\text{C}$, $\text{SoH}\ 50\ \%$ y escalón $+40\ \%$) con interpolante Radau refinado a $50\ \mu\text{s}$ y contraste DOP853 en `abc`, **las tres estrategias obtuvieron dictamen global `FAIL`**. El mínimo instantáneo real ocurrió a $\approx 0{,}276$–$0{,}277\ \text{ms}$: **$102{,}547\ \text{V}$** en $+20\ \%$ (`H1/H2/H5`, margen $-1{,}953\ \text{V}$) y **$98{,}485\ \text{V}$** en $+40\ \%$ (`H3/H4`, margen $-6{,}015\ \text{V}$). Los incumplimientos del $+20\ \%$ quedaban ocultos con la malla histórica de $0{,}5\ \text{ms}$ (`104,575 V`), mientras que los del $+40\ \%$ ya eran detectables con dicha resolución (`102,433 V` en `H4`). Todas las 54 órbitas previas y posteriores aprobaron estabilidad transversal de Floquet ($\rho \in [0{,}99956311,\; 0{,}99958971]$).
- **Diagnóstico físico (`9b3680a`):** Se demostró algebraicamente que conectar una rama R-L paralela con idéntica relación $R_b/L_b = R_e/L_e$ desde corriente nula produce exactamente la misma tensión PCC y corriente agregada que el escalón agregado, disipando el modo interno de reparto $\delta = i_b - \alpha i$ ($0{,}205833\ \text{J}$ en `S1`, $0{,}352857\ \text{J}$ en `H3/H4`). El prototipo numérico DOP853 —impulsado por la tensión del condensador archivada $v_c$ como excitación— concordó con las trayectorias históricas dentro de $\le 1{,}2\ \mu\text{A}$ y $1{,}1\ \mu\text{V}$. Al no existir realimentación de amplitud PCC en `GFMController`, el puente mantenía $110\ \text{V}_{\text{RMS}}$ y la caída se debía a la respuesta conjunta del filtro LCL y la carga R-L (sin aislar la contribución causal individual de cada parámetro del filtro).

### 3.5 Regulación causal de amplitud PCC y verificación final (`b6cb63c`, `7e63906`)

Se implementó `PCCVoltageGFM` ([src/controllers/pcc_voltage_control.py](../src/controllers/pcc_voltage_control.py)) delegando la potencia y la ecuación de oscilación a `GFMController`, donde la referencia activa efectiva incorpora explícitamente el límite positivo de disponibilidad del BESS y conserva el signo negativo de la potencia de carga:

$$
P_{\mathrm{bess,dc,bal}} = \begin{cases} \min\!\left(P_{\mathrm{bess,dc}},\; P_{\mathrm{bess,dc,max,disp}}\right), & P_{\mathrm{bess,dc}} > 0 \\ P_{\mathrm{bess,dc}}, & P_{\mathrm{bess,dc}} \le 0 \end{cases}, \qquad
P_{\mathrm{ref,eff}} = \min\!\left(P_{\mathrm{ref}},\; \max\!\left[\eta_{\mathrm{inv}}\left(P_{\mathrm{pv,dc}} + P_{\mathrm{bess,dc,bal}}\right),\; 0\right]\right)
$$

La amplitud aplicada en `PCCVoltageGFM` incluye la condición UVLO de $200\ \text{V}$ y anti-windup por **retrocálculo (*back-calculation*)** ($K_{\text{aw}} = 20{,}0\ \text{s}^{-1}$, junto con $k_{\text{ff}} = 0{,}334\ \Omega$, $K_p = 0{,}1$, $K_i = 1{,}0\ \text{s}^{-1}$ y $(M, D) = (126{,}400642,\; 629{,}032697)$ congelados en `b72e108`, no reoptimizados para la arquitectura ampliada):

$$
u_{\mathrm{ap}} = \begin{cases} \mathrm{clip}\!\left(u,\; 0,\; \dfrac{m_{\max}\,V_{\mathrm{dc}}}{2\sqrt{2}}\right), & V_{\mathrm{dc}} \ge V_{\mathrm{UVLO}}\;(200\ \text{V}) \\ 0, & V_{\mathrm{dc}} < V_{\mathrm{UVLO}} \end{cases}
$$

- **Piloto de diseño (`S1–S4`, `b6cb63c`):** Tanto `feedforward` ($V_{\text{ac,mín}} = 105{,}644\ \text{V}$, $P_{\text{PCC,fin}} = 3595\ \text{W}$) como `pi` ($V_{\text{ac,mín}} = 106{,}091\ \text{V}$, $P_{\text{PCC,fin}} = 3599{,}9\ \text{W}$) obtuvieron **4/4 PASS**, frente a 4/4 `FAIL` del controlador histórico ($102{,}547\ \text{V}$, $3357\ \text{W}$). Sin embargo, en `S4` el margen de modulación con PI fue de solo $0{,}208\ \text{V}_{\text{RMS}}$ ($m_{\max} = 0{,}94827$).
- **Verificación final (`H1–H5` regresión, `J1–J4` independientes, `7e63906`):** En los 13 escenarios acumulados (`S1–S4`, `H1–H5`, `J1–J4`), cada modo obtuvo **8 PASS, 4 FAIL y 1 REVIEW**, siendo **`J1` el único PASS entre los cuatro escenarios independientes (`J1–J4`)** del nuevo regulador:

| Caso | Cohorte | Escalón / Fase | Modo | Dictamen | $V_{\text{ac,mín}}$ [V] | Duración $< 104{,}5\ \text{V}$ [ms] | Saturación $m=0{,}95$ [%] | Floquet pre / post |
|---|---|---|---|---|---:|---:|---:|---|
| `H1` | Regresión | $+20\ \% / 0^\circ$ | `pi` / `ff` | **PASS** / **PASS** | 106,091 / 105,644 | 0 / 0 | 0 / 0 | PASS / PASS |
| `H2` | Regresión (diagnóstico $\text{SoH}=50\ \%$) | $+20\ \% / 0^\circ$ | `pi` / `ff` | **PASS** / **PASS** | 106,091 / 105,644 | 0 / 0 | 0 / 0 | PASS / PASS |
| `H3` | Regresión | $+40\ \% / 0^\circ$ | `pi` / `ff` | **FAIL** / **FAIL** | 102,418 / 101,570 | 0,260 / 0,352 | 0 / 0 | PASS / PASS |
| `H4` | Regresión | $+40\ \% / 0^\circ$ | `pi` / `ff` | **FAIL** / **FAIL** | 102,327 / 101,570 | 0,273 / 0,368 | 99,96 / 99,80 | PASS / **REVIEW** |
| `H5` | Regresión (diagnóstico $\text{SoH}=50\ \%$) | $+20\ \% / 0^\circ$ | `pi` / `ff` | **PASS** / **PASS** | 106,091 / 105,644 | 0 / 0 | 0 / 0 | PASS / PASS |
| `J1` | Independiente | $+15\ \% / 30^\circ$ | `pi` / `ff` | **PASS** / **PASS** | 107,045 / 106,706 | 0 / 0 | 0 / 0 | PASS / PASS |
| `J2` | Independiente | $+30\ \% / 75^\circ$ | `pi` / `ff` | **FAIL** / **FAIL** | 104,226 / 103,573 | 0,097 / 0,177 | 98,42 / 98,39 | PASS / **REVIEW** |
| `J3` | Independiente | $+30\ \% / 120^\circ$ | `pi` / `ff` | **FAIL** / **FAIL** | 104,226 / 103,573 | 0,097 / 0,177 | 99,24 / 99,19 | PASS / **REVIEW** |
| `J4` | Independiente | $+15\ \% / 15^\circ$ | `pi` / `ff` | **REVIEW** / **REVIEW** | 107,045 / 106,706 | 0 / 0 | 99,31 / 99,27 | PASS / **REVIEW** |

- **Métrica RMS adicional:** La RMS móvil de un ciclo permanece por encima de $104{,}5\ \text{V}$ en todos los ensayos ($\ge 107{,}416\ \text{V}$ en `H4` y $\ge 108{,}717\ \text{V}$ en `J3`), pero se conserva estrictamente como métrica diagnóstica adicional y no reclasifica los `FAIL` instantáneos.
- **Estabilidad local, sensibilidad y anti-windup:** Las 36 órbitas cerraron con residuo $< 1{,}6\times 10^{-12}$ y tangente de fase identificada $\mathbf{v}_\theta$ verificada con residuo $< 2{,}2\times 10^{-11}$. La proyección de Floquet elimina **únicamente dicha dirección tangente de fase** (sin descartar indiscriminadamente multiplicadores iguales o próximos a $1$, como el modo lento de polarización RC). La derivada direccional del mapa periódico en `H3/H4/J2/J3/J4` coincidió con la monodromía dentro de $< 9\times 10^{-11}$. En `S4`, LSODA (`2e-8/2e-10/0,2 ms`) frente a Radau (`1e-7/1e-9/5 ms`) difirió como máximo en $0{,}000128\ \text{V}$ ($V_{\text{ac}}$), $6{,}8\times 10^{-7}\ \text{V}$ ($V_{\text{dc}}$), $5\times 10^{-10}\ \text{Hz}$ ($f$) y $1{,}1\times 10^{-7}$ ($m$). El ensayo dirigido de anti-windup por retrocálculo demostró descarga del integrador durante saturación ($8\ \text{V} \to -12{,}427\ \text{V} \to -2{,}427\ \text{V}$), frente al bloqueo en $8\ \text{V}$ sin anti-windup.

---

## 4. Puntos operativos aprobados y conservación de resultados negativos

Los puntos que satisfacen todos los criterios dinámicos, físicos y de estabilidad local en la arquitectura ampliada con `PCCVoltageGFM` son **únicamente** los siguientes 8 casos discretos:
- **Diseño (`S1–S4`):** escalón $+20\ \%$ ($3\to 3{,}6\ \text{kW}$, $\theta = 0^\circ$), $G \in \{800, 1000\}\ \text{W/m}^2$, $T_{\text{celda}} \in \{25, 45\}\ ^\circ\text{C}$, $\text{SoC} \in \{0{,}3, 0{,}6\}$, $\text{SoH} \in \{54{,}324\ \%, 66{,}818\ \%\}$.
- **Regresión (`H1, H2, H5`):** escalón $+20\ \%$ ($\theta = 0^\circ$), conservando el carácter estrictamente **diagnóstico de `H2` y `H5` al umbral de retiro operativo ($\text{SoH} = 50{,}0\ \%$)**.
- **Independiente (`J1`):** único escenario independiente `PASS` del nuevo regulador, con escalón $+15\ \%$ ($3\to 3{,}45\ \text{kW}$, $\theta = 30^\circ$), $G = 900\ \text{W/m}^2$, $T_{\text{celda}} = 35\ ^\circ\text{C}$, $\text{SoC} = 0{,}22$, $Q_{\text{eff}} = 40\ \text{Ah}$.

**No constituyen un intervalo continuo de funcionamiento ni una frontera física demostrada:** `J4` (mismo escalón $+15\ \%$ que `J1`, pero con $G = 700\ \text{W/m}^2$, $T_{\text{celda}} = 55\ ^\circ\text{C}$ y $\theta = 15^\circ$) opera saturado al $99{,}31\ \%$ en modulación y queda en `REVIEW` modal; todos los escalones de $+30\ \%$ (`J2, J3`) y $+40\ \%$ (`H3, H4`) resultan en `FAIL` de tensión AC instantánea. Adicionalmente, el caso histórico `N4` conserva `BLOCKED` a $1{,}2\ \text{s}$ (evento diagnóstico a $201\ \text{V}$, previo a UVLO de $200\ \text{V}$).

---

## 5. Auditoría de coherencia documental (`AGENTS.md`, `ADR-001` y arquitecturas recientes)

Sin modificar las convenciones protegidas ni los controladores predeterminados, la auditoría identificó las siguientes divergencias de alcance que deben mantenerse explícitas:

1. **Sobrecarga del índice `x[15]` entre arquitecturas de 16 estados:**
   - En `AGENTS.md` y [src/microgrid_bess_pi.py](../src/microgrid_bess_pi.py), `x[15]` corresponde exclusivamente a `xi_bess_vdc` (integrador del PI externo del bus DC en `MicrogridWithBESSPI`, acoplado a `DCLinkBESSPIController` con anti-windup condicional).
   - En la arquitectura de regulación PCC ([src/validation/bat26_pcc_pilot.py](../src/validation/bat26_pcc_pilot.py), clase `Augmented`, y [src/validation/bat26_pcc_final.py](../src/validation/bat26_pcc_final.py)), `x[15]` aloja el integrador del PI de amplitud AC (`xi_ac` de `PCCVoltageGFM` con anti-windup por retrocálculo). En modo `feedforward`, `x[15]` se conserva como auxiliar constante excluido del análisis modal (15 estados físicos). Ambas extensiones no se mezclan ni se ejecutan juntas.
2. **Parámetros $(M, D)$ protegidos frente a candidato Sobol:** `AGENTS.md` protege $(M, D) = (80,\; 1500)$ como punto seleccionado del baseline integrado de `MicrogridWithBESS` / `MicrogridWithBESSPI`. Las campañas `1c0f74b`–`7e63906` utilizan el candidato provisional Sobol $(126{,}400642,\; 629{,}032697)$ únicamente dentro de los scripts de verificación fuera de línea, sin alterar los valores por defecto del repositorio.
3. **Límites históricos BESS frente a fixtures del pack 48s:** `src/config.py` mantiene `66 A` y `22 440 W` para el acoplamiento preliminar histórico (`MicrogridWithBESS`), mientras que el adaptador de pack `Leaf48ModulePack` (`BAT26-53/55`) emplea los fixtures hipotéticos `10 A` (pack), `20 A` (bus), `5 kW` (bus) y $\eta = 0{,}95$.
4. **Resolución temporal en mínimos AC:** La diferencia de $1\ \text{mV}$ entre [docs/bat26-vsg-independent-verification.md](bat26-vsg-independent-verification.md) ($102{,}547\ \text{V}$ / $98{,}485\ \text{V}$ sobre interpolante Radau $50\ \mu\text{s}$) y [docs/bat26-vsg-ac-voltage-diagnosis.md](bat26-vsg-ac-voltage-diagnosis.md) ($102{,}548\ \text{V}$ / $98{,}487\ \text{V}$ sobre muestras DOP853 $12{,}5\ \mu\text{s}$) está documentada y obedece exclusivamente a la malla de evaluación.
5. **Trazabilidad externa:** Los artefactos de Roma (`BAT26-56`, `BAT26-57`, `BAT26-58`) no fueron accesibles en esta sesión por restricción de autenticación/red; toda la consolidación se apoya en los archivos versionados en GitHub y los resultados descargados de Google Drive (`BAT26-56`).
