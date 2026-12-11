"""Plot archived switching and energy diagnostics."""
from pathlib import Path
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from validation.bat26_ac_parallel_diagnosis import DEST

fig,axes=plt.subplots(3,2,figsize=(11,9),layout='constrained')
for row,case in enumerate(('S1','H3','H4')):
    d=np.genfromtxt(DEST/f'{case}_trajectory.csv',names=True,delimiter=',')
    t=d['time_s']*1000
    mask=t<=15
    for field,label in [('pcc_amplitude_V','PCC instantánea'),('phase_a_rms_cycle_V','PCC RMS fase a'),('bridge_amplitude_V','Puente'),('capacitor_amplitude_V','Condensador')]:
        axes[row,0].plot(t[mask],d[field][mask],label=label)
    axes[row,0].axhline(104.5,color='k',ls=':',lw=.8)
    axes[row,0].set(title=case,ylabel='Tensión (V)')
    for field,label in [('branch_energy_J','Ramas'),('equivalent_energy_J','Equivalente'),('internal_energy_J','Modo interno')]:
        axes[row,1].plot(t[mask],d[field][mask],label=label)
    axes[row,1].set(ylabel='Energía magnética (J)')
    for ax in axes[row]:ax.grid(alpha=.25)
axes[0,0].legend(fontsize=7);axes[0,1].legend(fontsize=8)
for ax in axes[-1]:ax.set_xlabel('Tiempo desde la conexión (ms)')
fig.savefig(DEST/'voltage_energy.png',dpi=170)
