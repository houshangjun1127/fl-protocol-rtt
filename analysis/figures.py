import csv
import json
from pathlib import Path
from itertools import product
from statistics import mean
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.patches import FancyBboxPatch
from revise_analysis import archives, series, hit, winners, summary, METHODS, CELLS, DATASETS, INF

import argparse
p=argparse.ArgumentParser()
p.add_argument('--release',type=Path,required=True)
p.add_argument('--output',type=Path,default=Path('.'))
args=p.parse_args()
ROOT=args.release
HERE=args.output
HERE.mkdir(exist_ok=True,parents=True)
data=json.loads((Path(__file__).with_name('revision_numbers.json')).read_text(encoding='utf8'))
run=archives(ROOT/'results/rank_inv')
colors=['#1b6e9b','#bb7210','#157c65','#77579c']
plt.rcParams.update({'font.family':'DejaVu Sans','font.size':9,'axes.spines.top':False,'axes.spines.right':False,'savefig.dpi':300})

def save(fig,name):
    fig.savefig(HERE/name,facecolor='white',bbox_inches='tight',pad_inches=.15)
    plt.close(fig)

keys=['fedavg','feddyn','scaffold']
labels=['FedAvg','FedDyn variant','SCAFFOLD variant']
fig, axes=plt.subplots(2,2,figsize=(8.6,6.6),layout='constrained',gridspec_kw={'height_ratios':[1.25,1]})
ax,b,c,n=axes.flatten()
ts=[i/200 for i in range(110,185)]
for m,label,col in zip(keys,labels,colors):
    curves=[[hit(series(run['mnist','0.1',m,s][1],'first'),t) for t in ts] for s in range(6)]
    for v in curves:
        ax.step(ts,[z if z<INF else np.nan for z in v],where='post',lw=.7,alpha=.22,color=col)
    vals=[summary(v) for v in zip(*curves)]
    ax.step(ts,[v['mean'] if v['n']>=2 else np.nan for v in vals],where='post',lw=2,label=label,color=col)
ax.axvspan(.615,.665,color='#e8e8e8',zorder=0)
ax.axvline(.80,color='.35',ls='--',lw=.9)
ax.set(title='(a) First passage on MNIST, α = 0.1',xlabel='Target accuracy',ylabel='Rounds to target')
ax.legend(fontsize=8,loc='upper left',frameon=False)
codes={'fedavg':'FA','feddyn':'FD','scaffold':'SC'}
for row,t in enumerate((.60,.70,.75,.80,.85,.90)):
    for s in range(6):
        w=winners({m:hit(series(run['mnist','0.1',m,s][1],'first'),t) for m in keys})
        fc=colors[keys.index(next(iter(w)))] if len(w)==1 else '#e9edf0'
        b.add_patch(plt.Rectangle((s-.45,row-.41),.9,.82,color=fc,lw=0))
        b.text(s,row,'/'.join(codes[m] for m in keys if m in w),ha='center',va='center',fontsize=7.4,color='white' if len(w)==1 else '#141e2b')
b.set(xlim=(-.5,5.5),ylim=(-.5,5.5),xticks=range(6),xticklabels=[f's{i}' for i in range(6)],yticks=range(6),yticklabels=['.60','.70','.75','.80','.85','.90'],title='(b) Fastest among the three methods shown',xlabel='Seed',ylabel='Target accuracy')
b.tick_params(length=0)
observed=[100*max(max(run[d,'0.1',m,s][1]) for m,s in product(METHODS,range(6))) for d in DATASETS]
c.bar(['MNIST','Fashion-MNIST','CIFAR-10'],observed,color=colors[0],width=.64)
c.axhline(80,color='#9f3a35',ls='--',lw=1)
for i,v in enumerate(observed): c.text(i,v+1,f'{v:.2f}%',ha='center')
c.set(ylim=(0,108),title='(c) Observed peaks in our experiment',ylabel='Global test accuracy (%)')
n.axis('off')
n.text(.07,.75,'Reading the crossover',weight='bold',fontsize=11,transform=n.transAxes)
n.text(.07,.58,'At 60%, FedAvg reaches the target in 3.50\nrounds on average; the FedDyn variant\ntakes 3.83. At 80%, the corresponding\ntimes are 8.67 and 6.67 rounds. All six\nseeds attain both targets.',transform=n.transAxes,va='top',linespacing=1.5)
save(fig,'figure1.png')

fig,ax=plt.subplots(1,2,figsize=(8.2,3.18),layout='constrained')
for i,(d,title) in enumerate((('cifar','CIFAR-10'),('mnist','MNIST'))):
    vals=list(data['decay']['gaps'][d][0])
    a=ax[i]; allvals=[list(v.values()) for v in data['decay']['gaps'][d]]
    for s,y in enumerate(allvals):
        a.plot(range(4),y,marker='o',color='.65',lw=1,ms=3)
        if d=='mnist' and s in (1,5): a.annotate(f's{s}',(s==5 and 2 or 1,y[s==5 and 2 or 1]),xytext=(3,4),textcoords='offset points',fontsize=8)
    if d=='cifar': a.plot(range(4),[mean(v) for v in zip(*allvals)],marker='o',color=colors[0],lw=1.9,label='Mean of six seeds')
    else: a.plot([0,3],[mean(v[0] for v in allvals),mean(v[3] for v in allvals)],marker='o',ls='none',color=colors[0],label='Endpoint means')
    a.axhline(0,color='.35',lw=.65)
    a.set(xticks=range(4),xticklabels=[f'{float(v):.2f}' for v in vals],title=f'({chr(97+i)}) {title}, α = 0.1',xlabel='Learning-rate decay')
    a.legend(frameon=False,fontsize=8)
ax[0].set_ylabel('Round-51 accuracy gap (pp)')
save(fig,'figure2.png')

fig,ax=plt.subplots(figsize=(8.4,3.6),layout='constrained')
for i,(rule,label) in enumerate(zip(('first','ma5','ma10','sust5'),('First passage','5-round mean','10-round mean','Sustained-5'))):
    vals=[row['rules'][rule]['methods']['feddyn'] for row in data['reference_targets'].values()]
    x=np.arange(7)+(i-1.5)*.19
    ax.bar(x,[v['mean'] or 0 for v in vals],width=.18,label=label,color=colors[i])
    for xx,v in zip(x,vals):
        if v['n']: ax.text(xx,v['mean']+.45,str(v['n']),ha='center',fontsize=7)
        else: ax.text(xx,.5,'0',ha='center',fontsize=7)
ax.set(ylim=(0,55),ylabel='Conditional mean RTT (rounds)',xticks=range(7),xticklabels=[f'{DATASETS[d]}\nα={a}\nt={data["reference_targets"][d+chr(124)+a]["target"]:.2f}' for d,a in CELLS])
ax.legend(ncol=4,frameon=False,loc='upper center',fontsize=8)
save(fig,'figure3.png')

