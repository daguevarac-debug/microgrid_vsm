# Plan Editorial de Actualización — Capítulos 2 y 3 del Manuscrito (Base `v15`)

**Base editorial vigente:** Manuscrito `v15` (sin modificar en esta etapa; no se genera `v16`).  
**Propósito:** Definir la estructura académica de maestría para actualizar los Capítulos 2 y 3 del manuscrito alrededor de las **contribuciones científicas consolidadas** (no como una bitácora o cronología de *commits*), especificando ecuaciones, figuras definitivas ya publicadas, tablas científicas, referencias bibliográficas y requisitos de compatibilidad con **Mendeley** y **ecuaciones nativas de Word (OMML)**.

---

## 1. Principios editoriales y compatibilidad técnica (Word + Mendeley)

1. **No modificar `v15` ni generar `v16`** hasta contar con el visto bueno del director sobre `docs/bat26-obj2-director-review.md`.
2. **Ecuaciones nativas de Word:** Todas las ecuaciones nuevas deben insertarse mediante el editor de ecuaciones nativo de Word (OMML, `Alt + =`), con numeración secuencial por capítulo `(2.x)` y `(3.x)`, variables en cursiva matemática, subíndices descriptivos en texto recto (`\mathrm{...}`), unidades SI en texto recto fuera de la expresión algebraica y definición explícita de cada símbolo en el párrafo inmediatamente posterior.
3. **Campos de Mendeley:** Conservar intactos los campos/citas existentes de Mendeley Cite / Mendeley Desktop en `v15`. Toda nueva referencia debe insertarse mediante campo dinámico de Mendeley (estilo IEEE o el vigente en `v15`) usando los DOIs verificados en la Sección 4, sin editar manualmente la bibliografía generada.
4. **Cero datos artificiales:** Todas las figuras y tablas provienen exclusivamente de archivos publicados y auditados en GitHub (`outputs/analysis/`, `outputs/validation/`) o respaldados en Google Drive (`BAT26-56`), con trazabilidad SHA-256.

---

## 2. Propuesta de actualización del Capítulo 2 — Modelado Eléctrico, Almacenamiento de Segunda Vida y Envejecimiento Operativo

### 2.1 Eje de contribución científica
El Capítulo 2 debe presentar la formulación unificada de la microrred aislada PV + BESS-SLB como un sistema DAE/ODE continuo acoplado, destacando tres aportes metodológicos:
1. **Modelado fotovoltaico térmicamente consistente** (`datasheet_consistent`, $N_s=54$ cadenas eléctricas equivalentes y dependencia térmica de Villalva) frente a la formulación simplificada histórica ($N_s=108$).
2. **Escalamiento físico del banco Nissan Leaf $48\times(2\text{s}2\text{p})$ ($96\text{s}2\text{p}$) y acoplamiento al enlace DC** mediante separación estricta de puertos (batería vs. bus DC) y modelo Thevenin 1RC por unidad $2\text{p}$.
3. **Cuantificación del impacto del envejecimiento operativo calendario + cíclico (`BLAST-Lite 1.1.0`, 1000 días en Uribia)** sobre la capacidad efectiva, resistencia interna y energía no suministrada (ENS), delimitando el dominio de validez sin validación experimental.

### 2.2 Ecuaciones a incorporar en el Capítulo 2

| Ref. | Ecuación (formato LaTeX listo para OMML) | Significado y fuente |
|---|---|---|
| **(2.1)** | $V_{\mathrm{dc,m\acute{i}n,req}} = \frac{2\sqrt{2}\,V_{\mathrm{LN,RMS}}}{m_{\max}}$ | Tensión mínima del enlace DC para modulación sinusoidal sin sobremodulación (`src/config.py`, $327{,}50\ \text{V}$). |
| **(2.2)** | $\frac{dV_{\mathrm{dc}}}{dt} = \frac{i_{\mathrm{pv}} + i_{\mathrm{bess}} - i_{\mathrm{dc,inv}}}{C_{\mathrm{dc}}}$ | Balance dinámico del enlace DC (`i_bess > 0` descarga, `i_bess < 0` carga). |
| **(2.3)** | $V_t = \mathrm{OCV}(\mathrm{SoC}) - I_{\mathrm{bat}} R_0(\mathrm{SoH}) - V_{\mathrm{RC}}, \quad \frac{dV_{\mathrm{RC}}}{dt} = -\frac{V_{\mathrm{RC}}}{R_1 C_1} + \frac{I_{\mathrm{bat}}}{C_1}$ | Modelo Thevenin 1RC por unidad $2\text{p}$ (Tran et al., 2021, Ec. 1–2; forma continua). |
| **(2.4)** | $V_{\mathrm{pack}} = 96\,V_t, \quad P_{\mathrm{bus}} = \begin{cases} \eta_{\mathrm{dis}}\,P_{\mathrm{pack}}, & P_{\mathrm{pack}} \ge 0 \\ P_{\mathrm{pack}}/\eta_{\mathrm{ch}}, & P_{\mathrm{pack}} < 0 \end{cases}, \quad I_{\mathrm{bus}} = \frac{P_{\mathrm{bus}}}{V_{\mathrm{dc}}}$ | Acoplamiento bidireccional de puertos pack–bus (`BAT26-53/55`). |
| **(2.5)** | $r_j = \frac{q_j^{\mathrm{BLAST}}}{q_0^{\mathrm{BLAST}}}, \quad Q_{\mathrm{eff},j} = Q_{\mathrm{case}}\,r_j, \quad \mathrm{SoH}_j = \frac{Q_{\mathrm{eff},j}}{66\ \mathrm{Ah}}$ | Contrato de transferencia proporcional de retención de `BLAST-Lite` (`ADR-001`, `BAT26-49` Ec. 49.2). |
| **(2.6)** | $\mathrm{SoC}_{k+1} = \mathrm{SoC}_k - \frac{I_{\mathrm{bat},k}\,\Delta t_k}{3600\,Q_{\mathrm{eff},j}}, \quad R_0(\mathrm{SoH}) = R_{0,\mathrm{nom}}\left[1 + k_R(1-\mathrm{SoH})\right]$ | Conteo de Coulomb con capacidad variable y ley empírica de resistencia (`BAT26-49` Ec. 49.3). |
| **(2.7)** | $\mathbf{i}_{\mathrm{abc}} = \mathbf{i}_b + \mathbf{i}_e, \quad \frac{d\boldsymbol{\delta}}{dt} = -k\boldsymbol{\delta}\;\;(\boldsymbol{\delta} = \mathbf{i}_b - \alpha \mathbf{i}_{\mathrm{abc}}),\quad E_b+E_e = \frac{1}{2}L_{\mathrm{eq}}\|\mathbf{i}_{\mathrm{abc}}\|^2 + \frac{1}{2}(L_b+L_e)\|\boldsymbol{\delta}\|^2$ | Equivalencia agregada de ramas R-L paralelas con $k = R_b/L_b = R_e/L_e$ (`bat26-vsg-ac-voltage-diagnosis.md`). |

### 2.3 Tablas y figuras definitivas para el Capítulo 2

- **Tabla 2.1 — Parámetros de referencia de la microrred (documentados, derivados e hipótesis):** Extraída de la Sección 2 de `docs/bat26-obj2-scientific-consolidation.md` (`LONGi LR7-54HJD-500M`, $N_s=54$ vs. $108$, LCL, carga R-L, pack Nissan Leaf $96\text{s}2\text{p}$).
- **Tabla 2.2 — Comparación operativa a 1000 días en Uribia (`P0–P5`, `deg` vs. `const`):** Extraída de `Informe_Consolidado_BAT26-56.md` (Drive) / Sección 3.2 de la consolidación, destacando el cruce de $\text{SoH}_{\min}=50\ \%$ en el día 836 (`P3`) y el factor $3{,}71\times$ en ENS (`P2`).
- **Figura 2.1 — Diagrama de bloques de la arquitectura microrred + BESS-SLB:** `docs/figures/objective_2_vsg_bess_block_diagram.svg` (convertir a PNG/EMF de alta resolución al insertar en Word).
- **Figura 2.2 — Trayectorias de SoH y pérdidas calendario/cíclica en 1000 días:** `fig_1000d_soh_and_losses.png` (respaldo Drive `BAT26-56`).
- **Figura 2.3 — Comparación energética capacidad constante vs. degradable en 1000 días:** `fig_1000d_const_vs_deg_energy.png` (respaldo Drive `BAT26-56`).
- **Figura 2.4 — Contraste dinámico de formulación FV (`historical` vs. `datasheet_consistent`):** `outputs/analysis/bat26_vsg_periodic/periodic_step_comparison.svg` (o `outputs/analysis/bat26_vsg_dynamic_regression/comparison.svg`).

---

## 3. Propuesta de actualización del Capítulo 3 — Estrategia de Control Grid-Forming, Regulación PCC y Verificación Dinámica

### 3.1 Eje de contribución científica
El Capítulo 3 debe articular la determinación de la estrategia de control VSG clásico acoplado al BESS-SLB en torno a cuatro contribuciones científicas:
1. **Formulación del controlador VSG clásico con supervisión de disponibilidad DC/BESS:** Dinámica reducida de oscilación, integración unificada en 15/16 estados y limitación de $P_{\mathrm{ref,eff}}$ por SoC, SoH, corriente y potencia disponibles.
2. **Exploración paramétrica restringida de $(M, D)$ y su alcance:** Formulación minimax multi-escenario (`S1–S4`), comparación acotada entre malla, CBO (`qLogEI`), muestreo Sobol y BOA, y explicación rigurosa de por qué $(126{,}400642,\; 629{,}032697)$ es un candidato provisional y no un óptimo global.
3. **Descubrimiento de la caída AC submilisegundo y diseño de regulación causal de amplitud PCC:** Evidencia de cómo el muestreo denso ($50\ \mu\text{s}$) expuso incumplimientos ocultos a $0{,}5\ \text{ms}$, diagnóstico por impedancia LCL + carga, e implementación de `PCCVoltageGFM` (*feedforward* y *PI + feedforward* con anti-windup condicional).
4. **Delimitación del dominio operativo y estabilidad periódica local (Floquet):** Clasificación acumulada de los 13 escenarios (`S1–S4`, `H1–H5`, `J1–J4`: 8 `PASS`, 4 `FAIL`, 1 `REVIEW`), análisis modal de 36 órbitas (28 `PASS`, 8 `REVIEW` por saturación $m=0{,}95$), sensibilidad entre integradores y acople estático secuencial con IEEE 33.

### 3.2 Ecuaciones a incorporar en el Capítulo 3

| Ref. | Ecuación (formato LaTeX listo para OMML) | Significado y fuente |
|---|---|---|
| **(3.1)** | $\frac{d\omega}{dt} = \frac{P_{\mathrm{ref,eff}} - P_e - D(\omega - \omega_{\mathrm{ref}})}{M}, \quad \frac{d\theta}{dt} = \omega, \quad P_e = \mathbf{v}_{\mathrm{pcc}}^{\top}\mathbf{i}_2$ | Dinámica VSG clásica y realimentación completa de potencia en el PCC (`src/controllers/gfm_controller.py`). |
| **(3.2)** | $P_{\mathrm{ref,eff}} = \min\left(P_{\mathrm{ref}},\; \max\left[\eta_{\mathrm{inv}}\left(P_{\mathrm{pv,dc}} + P_{\mathrm{bess,dc}}\right),\; 0\right]\right)$ | Supervisión de referencia activa neta por disponibilidad FV y BESS (`GFMController`). |
| **(3.3)** | $\min_{(M,D)} \max_{s \in \mathcal{S}} J_s(M,D), \quad J_s = \frac{1}{6}\left(\frac{\Delta f_s}{0{,}50} + \frac{\mathrm{RoCoF}_s}{1{,}0} + \frac{\Delta V_{\mathrm{dc},s}}{0{,}05\,V_{\mathrm{dc,pre}}} + \frac{\Delta V_{\mathrm{ac},s}}{5{,}5} + \frac{t_{\mathrm{rec},s}}{5{,}0} + \frac{E_{\mathrm{abs},s}}{E_{\mathrm{ref}}}\right)$ | Función objetivo minimax adimensional de sintonización (`bat26-vsg-constrained-optimization.md`). |
| **(3.4)** | $u_{\mathrm{PI}} = V_{\mathrm{nom}} + k_{\mathrm{ff}}\frac{\|\mathbf{i}_2\|}{\sqrt{3}} + K_p\left(V_{\mathrm{nom}} - \frac{\|\mathbf{v}_{\mathrm{pcc}}\|}{\sqrt{3}}\right) + \xi_{\mathrm{ac}}$ | Ley causal de amplitud PCC con *feedforward* y PI (`src/controllers/pcc_voltage_control.py`). |
| **(3.5)** | $u_{\mathrm{ap}} = \mathrm{clip}\left(u_{\mathrm{PI}},\; 0,\; \frac{m_{\max}\,V_{\mathrm{dc}}}{2\sqrt{2}}\right), \quad \frac{d\xi_{\mathrm{ac}}}{dt} = K_i\left(V_{\mathrm{nom}} - \frac{\|\mathbf{v}_{\mathrm{pcc}}\|}{\sqrt{3}}\right) + K_{\mathrm{aw}}(u_{\mathrm{ap}} - u_{\mathrm{PI}})$ | Saturación física por margen de modulación y anti-windup condicional (`PCCVoltageGFM`). |
| **(3.6)** | $\Phi = \exp(T A), \quad \rho_{\mathrm{trans}} = \max_{\mu_i \neq 1} |\mu_i|$ | Matriz monodrómica en marco giratorio y radio espectral transversal de Floquet (`bat26-vsg-pcc-final-verification.md`). |

### 3.3 Tablas y figuras definitivas para el Capítulo 3

- **Tabla 3.1 — Comparación de estrategias de búsqueda paramétrica de $(M, D)$:** Malla $3\times 3$ (`M80/D1500`, $J=0{,}342870$), ampliación $2\times 2$ (`M120/D2000`, $J=0{,}308449$), CBO (`0,314784`), Sobol (`M126,400642/D629,032697`, $J=0{,}306434$) y BOA (`0,308483`).
- **Tabla 3.2 — Verificación final acumulada de `PCCVoltageGFM` (`S1–S4`, `H1–H5`, `J1–J4`):** Resultados de `classification.csv` (`V_ac,min`, duración bajo $104{,}5\ \text{V}$, saturación de modulación, dictamen global y Floquet pre/post).
- **Figura 3.1 — Superficie sustituta y evolución de búsqueda $(M, D)$:** `outputs/analysis/bat26_vsg_cbo/surrogate_surfaces.svg` y `outputs/analysis/bat26_vsg_optimization/pareto_projection.svg`.
- **Figura 3.2 — Diagnóstico de caída AC submilisegundo y equivalencia de ramas paralelas:** `outputs/analysis/bat26_vsg_ac_diagnosis/voltage_energy.png`.
- **Figura 3.3 — Comparación de tensión PCC y margen de modulación (piloto y campaña final):** `outputs/analysis/bat26_vsg_pcc_control/pilot_voltage.png` y `outputs/analysis/bat26_vsg_pcc_final/comparison.png`.
- **Figura 3.4 — Transitorios iniciales en escenarios con incumplimiento (`H3, H4, J2, J3`):** `outputs/analysis/bat26_vsg_pcc_final/transients.png`.
- **Figura 3.5 — Espectro de multiplicadores de Floquet del VSG sin regulación PCC:** `outputs/analysis/bat26_vsg_verification/floquet.png`.
- **Figura 3.6 — Perfil de tensión en IEEE 33 bajo acople secuencial *one-way*:** `outputs/validation/figures_final/ieee33_microgrid_resultado.png`.

---

## 4. Referencias bibliográficas verificadas para incorporar vía Mendeley

Todas las referencias siguientes tienen DOI y localización verificada en los documentos del repositorio (`docs/bat26-49-methodology-equations.md`, `docs/bat26-53-leaf-48module-pack.md`, `docs/bat26-vsg-bayesian-optimization.md`, `docs/bat26-vsg-butterfly-optimization.md`, `docs/bat26-vsg-ac-voltage-diagnosis.md`):

1. **Braco, E., San Martín, I., Berrueta, A., Sanchis, P., & Ursúa, A. (2020).** *Experimental assessment of cycling ageing of lithium-ion second-life batteries from electric vehicles*. Journal of Energy Storage, 32, 101695. DOI: `10.1016/j.est.2020.101695`.
2. **Braco, E., San Martín, I., Berrueta, A., Sanchis, P., & Ursúa, A. (2021).** *Experimental Assessment of First- and Second-Life Electric Vehicle Batteries: Performance, Capacity Dispersion, and Aging*. IEEE Transactions on Industry Applications, 57(4), 4107–4117. DOI: `10.1109/TIA.2021.3075180`.
3. **Braco, E., San Martín, I., Sanchis, P., & Ursúa, A. (2023).** *Fast capacity and internal resistance estimation method for second-life batteries from electric vehicles*. Applied Energy, 329, 120235. DOI: `10.1016/j.apenergy.2022.120235`.
4. **Tran, M.-K. et al. (2021).** *A comprehensive equivalent circuit model for lithium-ion batteries, incorporating the effects of state of health, state of charge, and temperature on model parameters*. Journal of Energy Storage, 43, 103252. DOI: `10.1016/j.est.2021.103252`.
5. **Gardner, J. R., Kusner, M. J., Xu, Z., Weinberger, K. Q., & Cunningham, J. P. (2014).** *Bayesian Optimization with Inequality Constraints*. ICML, PMLR 32:937–945.
6. **Arora, S., & Singh, S. (2019).** *Butterfly optimization algorithm: a novel approach for global optimization*. Soft Computing, 23, 715–734. DOI: `10.1007/s00500-018-3102-4`.
7. **Šumiga, M. et al. (2025).** *Controllability-Oriented Method to Improve Small-Signal Response of Virtual Synchronous Generators*. Applied Sciences, 15(15), 8521. DOI: `10.3390/app15158521`.
8. **Pogaku, N., Prodanović, M., & Green, T. C. (2007).** *Modeling, Analysis and Testing of Autonomous Operation of an Inverter-Based Microgrid*. IEEE Transactions on Power Electronics, 22(2), 613–625. DOI: `10.1109/TPEL.2006.890003`.
9. **Guerrero, J. M., García de Vicuña, L., Matas, J., Castilla, M., & Miret, J. (2005).** *Output Impedance Design of Parallel-Connected UPS Inverters With Wireless Load-Sharing Control*. IEEE Transactions on Industrial Electronics, 52(4), 1126–1135.

*(Nota de precaución editorial heredada de `BAT26-49`: no confundir `Nguyen (2025)` sobre ILC para inercia virtual con `Nguyen et al. (2024)` sobre despacho económico, ni `Wang (2025)` con `Wang et al. (2020)`.)*
