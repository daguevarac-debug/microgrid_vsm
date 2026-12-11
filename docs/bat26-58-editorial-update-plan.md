# Plan Editorial de Actualización — Capítulos 2 y 3 del Manuscrito (Base `v15`)

**Base editorial vigente:** Manuscrito `v15` (sin modificar en esta etapa; no se genera `v16`).  
**Propósito:** Definir la estructura académica de maestría para actualizar los Capítulos 2 y 3 del manuscrito alrededor de las **contribuciones científicas consolidadas** (no como una bitácora o cronología de *commits*), especificando ecuaciones, figuras (distinguiendo las existentes de las que requieren preparación editorial), tablas científicas, referencias bibliográficas verificadas y requisitos de compatibilidad con **Mendeley** y **ecuaciones nativas de Word (OMML)**.

> [!IMPORTANT]
> Se conserva la estructura y numeración del manuscrito `v15` como referencia. Los identificadores `[Ec. Cap2-A]`, `[Tabla Cap2-I]`, `[Fig. Cap2-I]`, etc., son **marcadores editoriales provisionales**; la numeración definitiva solo se fijará tras cotejar el contenido exacto de `v15`.

---

## 1. Principios editoriales y compatibilidad técnica (Word + Mendeley)

1. **No modificar `v15` ni generar `v16`** hasta contar con el visto bueno del director sobre [docs/bat26-obj2-director-review.md](bat26-obj2-director-review.md).
2. **Ecuaciones nativas de Word:** Todas las ecuaciones nuevas deben insertarse mediante el editor de ecuaciones nativo de Word (OMML, `Alt + =`), respetando la numeración secuencial vigente en `v15`, con variables en cursiva matemática, subíndices descriptivos en texto recto (`\mathrm{...}`), unidades SI en texto recto fuera de la expresión algebraica y definición explícita de cada símbolo en el párrafo inmediatamente posterior.
3. **Campos de Mendeley:** Conservar intactos los campos/citas existentes de Mendeley Cite / Mendeley Desktop en `v15`. Toda nueva referencia debe insertarse mediante campo dinámico de Mendeley (estilo IEEE o el vigente en `v15`) usando los metadatos verificados en la Sección 4, sin editar manualmente la bibliografía generada.
4. **Cero datos artificiales:** Todas las figuras y tablas provienen exclusivamente de archivos publicados y auditados en GitHub (`outputs/analysis/`, `outputs/validation/`) o respaldados en Google Drive (`BAT26-56`), con trazabilidad SHA-256.

---

## 2. Propuesta de actualización del Capítulo 2 — Modelado Eléctrico, Almacenamiento de Segunda Vida y Envejecimiento Operativo

### 2.1 Eje de contribución científica
El Capítulo 2 debe presentar la formulación unificada de la microrred aislada PV + BESS-SLB como un sistema ODE continuo acoplado, destacando tres aportes metodológicos:
1. **Modelado fotovoltaico térmicamente consistente** (`datasheet_consistent`, $N_s=54$ cadenas eléctricas equivalentes y dependencia térmica de Villalva) frente a la formulación simplificada histórica ($N_s=108$).
2. **Escalamiento físico del banco Nissan Leaf $48\times(2\text{s}2\text{p})$ ($96\text{s}2\text{p}$) y acoplamiento al enlace DC** mediante separación estricta de puertos (batería vs. bus DC) y modelo Thevenin 1RC por unidad $2\text{p}$.
3. **Cuantificación del impacto del envejecimiento operativo calendario + cíclico (`BLAST-Lite 1.1.0`, 1000 días bajo datos estimados `NASA POWER` de Uribia)** sobre las pérdidas relativas internas, la capacidad efectiva, el SoH (en puntos porcentuales sobre $66\ \text{Ah}$) y la energía no suministrada (ENS), delimitando el dominio de validez sin validación experimental.

### 2.2 Ecuaciones a incorporar en el Capítulo 2 (marcadores provisionales)

| Marcador | Ecuación (formato LaTeX listo para OMML) | Significado y fuente |
|---|---|---|
| **[Ec. Cap2-A]** | $V_{\mathrm{dc,m\acute{i}n,req}} = \frac{2\sqrt{2}\,V_{\mathrm{LN,RMS}}}{m_{\max}}$ | Tensión mínima del enlace DC para modulación sinusoidal sin sobremodulación ([src/config.py](../src/config.py), $327{,}50\ \text{V}$). |
| **[Ec. Cap2-B]** | $\frac{dV_{\mathrm{dc}}}{dt} = \frac{i_{\mathrm{pv}} + i_{\mathrm{bess}} - i_{\mathrm{dc,inv}}}{C_{\mathrm{dc}}}$ | Balance dinámico del enlace DC (`i_bess > 0` descarga, `i_bess < 0` carga). |
| **[Ec. Cap2-C]** | $V_t = \mathrm{OCV}(\mathrm{SoC}) - I_{\mathrm{bat}} R_0(\mathrm{SoH}) - V_{\mathrm{RC}}, \quad \frac{dV_{\mathrm{RC}}}{dt} = -\frac{V_{\mathrm{RC}}}{R_1 C_1} + \frac{I_{\mathrm{bat}}}{C_1}$ | Modelo Thevenin 1RC por unidad $2\text{p}$ (Tran et al., 2021, Ec. 1–2; forma continua). |
| **[Ec. Cap2-D]** | $V_{\mathrm{pack}} = 96\,V_t, \quad P_{\mathrm{bus}} = \begin{cases} \eta_{\mathrm{dis}}\,P_{\mathrm{pack}}, & P_{\mathrm{pack}} \ge 0 \\ P_{\mathrm{pack}}/\eta_{\mathrm{ch}}, & P_{\mathrm{pack}} < 0 \end{cases}, \quad I_{\mathrm{bus}} = \frac{P_{\mathrm{bus}}}{V_{\mathrm{dc}}}$ | Acoplamiento bidireccional de puertos pack–bus (`BAT26-53/55`). |
| **[Ec. Cap2-E]** | $r_j = \frac{q_j^{\mathrm{BLAST}}}{q_0^{\mathrm{BLAST}}}, \quad Q_{\mathrm{eff},j} = Q_{\mathrm{case}}\,r_j, \quad \mathrm{SoH}_j = \frac{Q_{\mathrm{eff},j}}{66\ \mathrm{Ah}}$ | Contrato de transferencia proporcional de retención de `BLAST-Lite` ([ADR-001](adr/ADR-001-blast-lite-capacity-aging.md), [BAT26-49](bat26-49-methodology-equations.md) Ec. 49.2). |
| **[Ec. Cap2-F]** | $\mathrm{SoC}_{k+1} = \mathrm{SoC}_k - \frac{I_{\mathrm{bat},k}\,\Delta t_k}{3600\,Q_{\mathrm{eff},j}}, \quad R_0(\mathrm{SoH}) = R_{0,\mathrm{nom}}\left[1 + k_R(1-\mathrm{SoH})\right]$ | Conteo de Coulomb con capacidad variable y ley empírica de resistencia ([BAT26-49](bat26-49-methodology-equations.md) Ec. 49.3). |
| **[Ec. Cap2-G]** | $\mathbf{i}_{\mathrm{abc}} = \mathbf{i}_b + \mathbf{i}_e, \quad \frac{d\boldsymbol{\delta}}{dt} = -k\boldsymbol{\delta}\;\;(\boldsymbol{\delta} = \mathbf{i}_b - \alpha \mathbf{i}_{\mathrm{abc}}),\quad E_b+E_e = \frac{1}{2}L_{\mathrm{eq}}\|\mathbf{i}_{\mathrm{abc}}\|^2 + \frac{1}{2}(L_b+L_e)\|\boldsymbol{\delta}\|^2$ | Equivalencia agregada de ramas R-L paralelas con $k = R_b/L_b = R_e/L_e$ ([bat26-vsg-ac-voltage-diagnosis.md](bat26-vsg-ac-voltage-diagnosis.md)). |

### 2.3 Tablas y figuras para el Capítulo 2

- **[Tabla Cap2-I] — Parámetros de referencia de la microrred (documentados, derivados e hipótesis):** Extraída de la Sección 2 de [docs/bat26-obj2-scientific-consolidation.md](bat26-obj2-scientific-consolidation.md) (`LONGi LR7-54HJD-500M`, $N_s=54$ vs. $108$, LCL, carga R-L, pack Nissan Leaf $96\text{s}2\text{p}$).
- **[Tabla Cap2-II] — Comparación operativa a 1000 días en Uribia (`P0–P5`, `deg` vs. `const`):** Extraída de `Informe_Consolidado_BAT26-56.md` (Drive) / Sección 3.2 de la consolidación, destacando las pérdidas relativas internas (`qLoss_t`, `qLoss_EFC`), el cruce de $\text{SoH}_{\min}=50\ \%$ en el día 836 (`P3`) y el factor $3{,}71\times$ en ENS (`P2`, subestimación de $\approx 73{,}06\ \%$ en `const`).

| Marcador | Archivo fuente | Estado actual | Trabajo editorial requerido |
|---|---|---|---|
| **[Fig. Cap2-I]** | [docs/figures/objective_2_vsg_bess_block_diagram.svg](figures/objective_2_vsg_bess_block_diagram.svg) | Existente (`.svg`) | Exportar a PNG/EMF de alta resolución para Word y actualizar si se integra el bloque `PCCVoltageGFM`. |
| **[Fig. Cap2-II]** | Drive `fig_1000d_soh_and_losses.png` | Existente (`.png` en Drive) | Descargar y verificar legibilidad tipográfica/idioma al insertar en Word. |
| **[Fig. Cap2-III]** | Drive `fig_1000d_const_vs_deg_energy.png` | Existente (`.png` en Drive) | Descargar y verificar legibilidad tipográfica/idioma al insertar en Word. |
| **[Fig. Cap2-IV]** | [outputs/analysis/bat26_vsg_periodic/periodic_step_comparison.svg](../outputs/analysis/bat26_vsg_periodic/periodic_step_comparison.svg) | Existente (`.svg`) | Exportar a PNG/EMF de alta resolución para Word y verificar rótulos en español. |

---

## 3. Propuesta de actualización del Capítulo 3 — Estrategia de Control Grid-Forming, Regulación PCC y Verificación Dinámica

### 3.1 Eje de contribución científica
El Capítulo 3 debe articular la determinación de la estrategia de control VSG clásico acoplado al BESS-SLB en torno a cuatro contribuciones científicas:
1. **Formulación del controlador VSG clásico con supervisión de disponibilidad DC/BESS:** Dinámica reducida de oscilación, integración unificada en 15/16 estados y limitación de $P_{\mathrm{ref,eff}}$ por potencia positiva disponible del BESS (conservando el signo negativo de carga).
2. **Exploración paramétrica restringida de $(M, D)$ y su alcance:** Formulación minimax multi-escenario (`S1–S4`) sobre la arquitectura original (sin PCC) y resolución de $0{,}5\ \text{ms}$, comparación acotada entre malla, CBO (`qLogEI`), muestreo Sobol y BOA (distinguiendo mejores candidatos nuevos frente al incumbente histórico conservado), y explicación rigurosa de por qué $(126{,}400642,\; 629{,}032697)$ es un candidato provisional y no un óptimo global.
3. **Descubrimiento de la caída AC submilisegundo y diseño de regulación causal de amplitud PCC:** Evidencia de cómo el muestreo denso ($50\ \mu\text{s}$) expuso incumplimientos del $+20\ \%$ ocultos a $0{,}5\ \text{ms}$ (mientras que los del $+40\ \%$ ya eran detectables a $0{,}5\ \text{ms}$), diagnóstico de la respuesta conjunta LCL + carga R-L, e implementación de `PCCVoltageGFM` (*feedforward* y *PI + feedforward* con anti-windup por **retrocálculo** y condición UVLO de $200\ \text{V}$).
4. **Delimitación de los puntos operativos aprobados y estabilidad periódica local (Floquet):** Clasificación acumulada de los 13 escenarios (`S1–S4`, `H1–H5`, `J1–J4`: **8 PASS, 4 FAIL, 1 REVIEW**, con únicamente `J1` en `PASS` entre los independientes), análisis modal de 36 órbitas (28 `PASS`, 8 `REVIEW` por saturación $m=0{,}95$, eliminando únicamente la tangente de fase identificada), sensibilidad entre integradores y acople estático secuencial con IEEE 33.

### 3.2 Ecuaciones a incorporar en el Capítulo 3 (marcadores provisionales)

| Marcador | Ecuación (formato LaTeX listo para OMML) | Significado y fuente |
|---|---|---|
| **[Ec. Cap3-A]** | $\frac{d\omega}{dt} = \frac{P_{\mathrm{ref,eff}} - P_e - D(\omega - \omega_{\mathrm{ref}})}{M}, \quad \frac{d\theta}{dt} = \omega, \quad P_e = \mathbf{v}_{\mathrm{pcc}}^{\top}\mathbf{i}_2$ | Dinámica VSG clásica y realimentación completa de potencia en el PCC ([src/controllers/gfm_controller.py](../src/controllers/gfm_controller.py)). |
| **[Ec. Cap3-B]** | $P_{\mathrm{bess,dc,bal}} = \begin{cases} \min(P_{\mathrm{bess,dc}},\, P_{\mathrm{bess,dc,max,disp}}), & P_{\mathrm{bess,dc}} > 0 \\ P_{\mathrm{bess,dc}}, & P_{\mathrm{bess,dc}} \le 0 \end{cases}, \quad P_{\mathrm{ref,eff}} = \min\!\left(P_{\mathrm{ref}},\; \max\!\left[\eta_{\mathrm{inv}}(P_{\mathrm{pv,dc}} + P_{\mathrm{bess,dc,bal}}),\; 0\right]\right)$ | Supervisión de referencia activa neta limitando descarga positiva por disponibilidad y conservando signo de carga ([src/controllers/gfm_controller.py](../src/controllers/gfm_controller.py) L187–213). |
| **[Ec. Cap3-C]** | $\min_{(M,D)} \max_{s \in \mathcal{S}} J_s(M,D), \quad J_s = \frac{1}{6}\left(\frac{\Delta f_s}{0{,}50} + \frac{\mathrm{RoCoF}_s}{1{,}0} + \frac{\Delta V_{\mathrm{dc},s}}{0{,}05\,V_{\mathrm{dc,pre}}} + \frac{\Delta V_{\mathrm{ac},s}}{5{,}5} + \frac{t_{\mathrm{rec},s}}{5{,}0} + \frac{E_{\mathrm{abs},s}}{E_{\mathrm{ref}}}\right)$ | Función objetivo minimax de sintonización sobre arquitectura original y $0{,}5\ \text{ms}$ ([bat26-vsg-constrained-optimization.md](bat26-vsg-constrained-optimization.md)). |
| **[Ec. Cap3-D]** | $u_{\mathrm{PI}} = V_{\mathrm{nom}} + k_{\mathrm{ff}}\frac{\|\mathbf{i}_2\|}{\sqrt{3}} + K_p\left(V_{\mathrm{nom}} - \frac{\|\mathbf{v}_{\mathrm{pcc}}\|}{\sqrt{3}}\right) + \xi_{\mathrm{ac}}$ | Ley causal de amplitud PCC con *feedforward* y PI ([src/controllers/pcc_voltage_control.py](../src/controllers/pcc_voltage_control.py)). |
| **[Ec. Cap3-E]** | $u_{\mathrm{ap}} = \begin{cases} \mathrm{clip}\!\left(u_{\mathrm{PI}},\; 0,\; \dfrac{m_{\max}\,V_{\mathrm{dc}}}{2\sqrt{2}}\right), & V_{\mathrm{dc}} \ge V_{\mathrm{UVLO}}\;(200\ \text{V}) \\ 0, & V_{\mathrm{dc}} < V_{\mathrm{UVLO}} \end{cases}, \quad \frac{d\xi_{\mathrm{ac}}}{dt} = K_i\left(V_{\mathrm{nom}} - \frac{\|\mathbf{v}_{\mathrm{pcc}}\|}{\sqrt{3}}\right) + K_{\mathrm{aw}}(u_{\mathrm{ap}} - u_{\mathrm{PI}})$ | Saturación física por margen de modulación, condición UVLO de $200\ \text{V}$ y anti-windup por **retrocálculo** ([src/controllers/pcc_voltage_control.py](../src/controllers/pcc_voltage_control.py) L30–33). |
| **[Ec. Cap3-F]** | $\Phi = \exp(T A), \quad \rho_{\mathrm{trans}} = \rho\!\left(\Phi|_{\mathcal{Q}}\right), \quad \mathcal{Q} = \mathbb{R}^{n}/\mathrm{span}(\mathbf{v}_\theta)$ | Monodromía y radio espectral transversal proyectando **únicamente** la tangente de fase $\mathbf{v}_\theta$, sin descartar modos lentos próximos a $1$ ([bat26-vsg-pcc-final-verification.md](bat26-vsg-pcc-final-verification.md)). |

### 3.3 Tablas y figuras para el Capítulo 3

- **[Tabla Cap3-I] — Comparación de estrategias de búsqueda paramétrica de $(M, D)$:** Malla $3\times 3$ (`M80/D1500`, $J=0{,}342870$), ampliación $2\times 2$ (`M120/D2000`, $J=0{,}308449$), CBO (mejor nuevo $0{,}314784$; incumbente $0{,}308449$), Sobol (`M126,400642/D629,032697`, $J=0{,}306434$) y BOA (mejor nuevo $0{,}308483$; incumbente $0{,}308449$).
- **[Tabla Cap3-II] — Verificación final acumulada de `PCCVoltageGFM` (`S1–S4`, `H1–H5`, `J1–J4`):** Resultados de [classification.csv](../outputs/analysis/bat26_vsg_pcc_final/classification.csv) (`V_ac,min`, duración bajo $104{,}5\ \text{V}$, saturación de modulación, dictamen global y Floquet pre/post).

| Marcador | Archivo fuente | Estado actual | Trabajo editorial requerido |
|---|---|---|---|
| **[Fig. Cap3-I]** | [surrogate_surfaces.svg](../outputs/analysis/bat26_vsg_cbo/surrogate_surfaces.svg) y [pareto_projection.svg](../outputs/analysis/bat26_vsg_optimization/pareto_projection.svg) | Existentes (`.svg`) | Exportar a PNG/EMF; **requiere preparación editorial** si se combinan en una figura compuesta. |
| **[Fig. Cap3-II]** | [voltage_energy.png](../outputs/analysis/bat26_vsg_ac_diagnosis/voltage_energy.png) | Existente (`.png`) | Verificar resolución/tipografía para impresión en tesis. |
| **[Fig. Cap3-III]** | [pilot_voltage.png](../outputs/analysis/bat26_vsg_pcc_control/pilot_voltage.png) y [comparison.png](../outputs/analysis/bat26_vsg_pcc_final/comparison.png) | Existentes (`.png`) | Lista para inserción (o unificación editorial opcional sin alterar datos). |
| **[Fig. Cap3-IV]** | [transients.png](../outputs/analysis/bat26_vsg_pcc_final/transients.png) | Existente (`.png`) | Lista para inserción. |
| **[Fig. Cap3-V]** | [floquet.png](../outputs/analysis/bat26_vsg_verification/floquet.png) | Existente (`.png`) | Lista para inserción (aclarar en pie de figura que corresponde al VSG sin PCC). **Requiere preparación editorial** si se desea generar figura equivalente de espectros para `bat26_vsg_pcc_final` desde sus JSON publicados. |
| **[Fig. Cap3-VI]** | [ieee33_microgrid_resultado.png](../outputs/validation/figures_final/ieee33_microgrid_resultado.png) | Existente (`.png`) | Lista para inserción. |

---

## 4. Referencias bibliográficas verificadas para incorporar vía Mendeley

Las referencias siguientes cuentan con localización verificada en las fuentes primarias y documentos del repositorio (algunas se citan mediante DOI y otras mediante publicación de congreso, hoja de datos o repositorio oficial cuando no disponen de DOI asignado en el expediente):

1. **LONGi Solar.** *LR7-54HJD 495~510M Datasheet* (parámetros STC y coeficientes térmicos del módulo `LONGi LR7-54HJD-500M`, referenciado en [src/config.py](../src/config.py) L120–134).
2. **Villalva, M. G., Gazoli, J. R., & Ruppert Filho, E. (2009).** *Comprehensive Approach to Modeling and Simulation of Photovoltaic Arrays*. IEEE Transactions on Power Electronics, 24(5), 1198–1208. DOI: `10.1109/TPEL.2009.2013862`.
3. **Gasper, P., Schiek, A., Smith, K., et al. / National Renewable Energy Laboratory (NREL).** *BLAST-Lite (Battery Lifetime Analysis and Simulation Tool)*, v1.1.0, repositorio GitHub: `https://github.com/NatLabRockies/BLAST-Lite` (commit auditado `b093495b47dc40dd96dba865d91f553619501e94`, clase `Lmo_Gr_NissanLeaf66Ah_2ndLife_Battery`).
4. **Braco, E., San Martín, I., Berrueta, A., Sanchis, P., & Ursúa, A. (2020).** *Experimental assessment of cycling ageing of lithium-ion second-life batteries from electric vehicles*. Journal of Energy Storage, 32, 101695. DOI: `10.1016/j.est.2020.101695`.
5. **Braco, E., San Martín, I., Berrueta, A., Sanchis, P., & Ursúa, A. (2021).** *Experimental Assessment of First- and Second-Life Electric Vehicle Batteries: Performance, Capacity Dispersion, and Aging*. IEEE Transactions on Industry Applications, 57(4), 4107–4117. DOI: `10.1109/TIA.2021.3075180`.
6. **Braco, E., San Martín, I., Sanchis, P., & Ursúa, A. (2022).** *Calendar aging characterization of second-life lithium-ion batteries from electric vehicles*. IEEE International Conference on Environment and Electrical Engineering (EEEIC / I&CPS Europe), pp. 1–6. DOI: `10.1109/EEEIC/ICPSEUROPE54979.2022.9854784`.
7. **Braco, E., San Martín, I., Sanchis, P., & Ursúa, A. (2023).** *Fast capacity and internal resistance estimation method for second-life batteries from electric vehicles*. Applied Energy, 329, 120235. DOI: `10.1016/j.apenergy.2022.120235`.
8. **Tran, M.-K. et al. (2021).** *A comprehensive equivalent circuit model for lithium-ion batteries, incorporating the effects of state of health, state of charge, and temperature on model parameters*. Journal of Energy Storage, 43, 103252. DOI: `10.1016/j.est.2021.103252`.
9. **Gardner, J. R., Kusner, M. J., Xu, Z., Weinberger, K. Q., & Cunningham, J. P. (2014).** *Bayesian Optimization with Inequality Constraints*. Proceedings of Machine Learning Research (ICML), PMLR 32:937–945. URL: `https://proceedings.mlr.press/v32/gardner14.html`.
10. **Arora, S., & Singh, S. (2019).** *Butterfly optimization algorithm: a novel approach for global optimization*. Soft Computing, 23, 715–734. DOI: `10.1007/s00500-018-3102-4`.
11. **Šumiga, M. et al. (2025).** *Controllability-Oriented Method to Improve Small-Signal Response of Virtual Synchronous Generators*. Applied Sciences, 15(15), 8521. DOI: `10.3390/app15158521`.
12. **Pogaku, N., Prodanović, M., & Green, T. C. (2007).** *Modeling, Analysis and Testing of Autonomous Operation of an Inverter-Based Microgrid*. IEEE Transactions on Power Electronics, 22(2), 613–625. DOI: `10.1109/TPEL.2006.890003`.
13. **Guerrero, J. M., García de Vicuña, L., Matas, J., Castilla, M., & Miret, J. (2005).** *Output Impedance Design of Parallel-Connected UPS Inverters With Wireless Load-Sharing Control*. IEEE Transactions on Industrial Electronics, 52(4), 1126–1135. URL: `https://ieeexplore.ieee.org/document/1490703/`.

*(Nota de precaución editorial heredada de [docs/bat26-49-methodology-equations.md](bat26-49-methodology-equations.md): no confundir `Nguyen (2025)` sobre ILC para inercia virtual con `Nguyen et al. (2024)` sobre despacho económico, ni `Wang (2025)` con `Wang et al. (2020)`.)*
