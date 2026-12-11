from pathlib import Path
import ast
import json
import pickletools
from collections import Counter
from itertools import combinations, product
from statistics import mean
import numpy as np

import argparse
p=argparse.ArgumentParser()
p.add_argument('--release',type=Path,required=True)
p.add_argument('--cifar-batches',type=Path,required=True)
args=p.parse_args()
release=args.release
folder = release/'results/rank_inv'
cells = [(d,a) for d in ['mnist','fashion','cifar10'] for a in (['0.1'] if d=='cifar10' else ['0.05','0.1','0.3'])]
methods = ['fedavg','fedavgm','fedproxw','fedadam','feddyn','scaffold','uniform']
def read(f):
    return json.loads(f.read_text(encoding='utf-8-sig'))
def runs(d,a):
    out = np.zeros((6,7,60),dtype=int)
    for s,m in product(range(6),methods):
        f,=folder.glob(f'{d}_a{a}_{m}_*_s{s}.json')
        raw=read(f)
        assert raw['cfg']['n_test']==2000
        v=np.array([t['acc'] for t in raw['trace']])*2000
        assert np.allclose(v,np.rint(v),rtol=0,atol=1e-7)
        out[s,methods.index(m)]=np.rint(v)
    return out
def hits(x, rule, targets):
    w={'F':1,'M5':5,'M10':10,'S5':5}[rule]
    sw=np.lib.stride_tricks.sliding_window_view(x,w,axis=-1)
    if rule=='S5':
        cmp=sw.min(axis=-1)[...,None]>=targets
        start=1
    else:
        cmp=sw.sum(axis=-1)[...,None]>=targets*w
        start=w
    return np.where(cmp.any(axis=2),np.argmax(cmp,axis=2)+start,999)
def cross(x,y):
    both=(x!=999)&(y!=999)
    keep=both.sum(axis=1)>=2
    x=np.where(both,x,999); y=np.where(both,y,999)
    a=x==x.min(axis=1,keepdims=True); b=y==y.min(axis=1,keepdims=True)
    dis=~(a&b).any(axis=1)
    def separated(v):
        sort=np.sort(v,axis=1)
        return sort[:,1]-sort[:,0]>=2
    strict=keep&separated(x)&separated(y)
    return np.array([keep.sum(), ((a!=b).any(axis=1)&keep).sum(),(dis&keep).sum(), strict.sum(), (dis&strict).sum()])
def r1(x):
    t,u=np.triu_indices(x.shape[2],1); hist=Counter(); exclude=0; examples=[]
    for m,n in combinations(range(7),2):
        diff=x[:,m]-x[:,n]
        have=(x[:,m]<999)&(x[:,n]<999)
        for p,q in [(m,n),(n,m)]:
            sg=diff if p==m else -diff
            seq=have[:,t]&have[:,u]&(sg[:,t]<=-2)&(sg[:,u]>=2)
            support=seq.sum(axis=0)
            hist.update(support[support>=2].tolist())
            exclude+=np.count_nonzero(seq[1:].sum(axis=0)>=2)
            if np.count_nonzero(support>=2)<=3:
                examples.extend([(methods[p],methods[q],int(t[j]+30),int(u[j]+30),np.flatnonzero(seq[:,j]).tolist()) for j in np.flatnonzero(support>=2)])
    return dict(sorted(hist.items())),int(exclude),examples
accum={rule:np.zeros(5,dtype=int) for rule in ['M5','M10','S5']}
ref=[]
for d,a in cells:
    x=runs(d,a)
    f=hits(x,'F',np.arange(30,96)*20)
    f61=f[:,:,:61]
    largest=0; owners=[]
    for rule in accum:
        y=hits(x,rule,np.arange(30,91)*20)
        accum[rule]+=cross(f61,y)
        if rule=='S5':
            delta=np.where(y!=999,y-f61,-1); largest=delta.max()
            owners=[methods[i] for i in np.flatnonzero((delta==largest).any(axis=(0,2)))]
    h,ex,examples=r1(f)
    print('R1',d,a,h,'without seed0',ex,'delay',largest,owners)
    if d=='cifar10':print('examples',examples)
    if a=='0.1' and d!='fashion':
        tag='mnist' if d=='mnist' else 'cifar'
        single=0; averaged=0
        for s,m in product(range(6),['fedavg','scaffold']):
            point=read(folder/f'_decay_{tag}_s{s}.json')[m]['0.9']['late']
            tr=x[s,methods.index(m)]
            single+=abs(point-tr[50]/2000)<1e-8
            averaged+=abs(point-tr[-10:].mean()/2000)<1e-8
            if s==0 and m=='fedavg': print('audit decay=0.90',d,m,s,point,tr[50]/2000,tr[-10:].mean()/2000)
        print('matches late with r51 and last-ten',d,single,averaged)
print('exact rule comparisons [eligible, changed, disjoint, strict eligible, strict disjoint]',accum)
for mode in ['fixed','retuned']:
    rows=[]
    for s in range(6):
        entry=[]
        for dc in ['0.90','1.00']:
            vv=[]
            for m in ['fedavg','scaffold']:
                if mode=='fixed':
                    v=read(folder/f'_decay_mnist_s{s}.json')[m][str(float(dc))]['late']
                else:
                    f,=(release/'results/decayretune').glob(f'*_{m}_dc{dc}_lr*_s{s}.json')
                    v=read(f)['trace'][50]['acc']
                vv.append(v)
            if mode=="retuned":print("S5 raw FedAvg, SC variant",s,dc,vv)
            entry.append(100*(vv[0]-vv[1]))
        rows.append(entry)
    rows=np.array(rows)
    print('round51',mode,np.round(rows.T,3).tolist(), 'avg shift',np.mean(rows[:,1]-rows[:,0]),'flips',(rows[:,0]*rows[:,1]<0).sum())

# Read the archived label-partition function in isolation, with identical NumPy input indices.
code=ast.parse((release/'src/data.py').read_text(encoding='utf-8'))
fn=next(v for v in code.body if isinstance(v,ast.FunctionDef) and v.name=='dirichlet_partition')
space={'np':np}
exec(compile(ast.Module(body=[fn],type_ignores=[]),'data.py','exec'),space)
part=space['dirichlet_partition']
def getlabels(d):
    if d!='cifar10':return np.fromfile(release/'data'/({'mnist':'MNIST','fashion':'FashionMNIST'}[d])/'raw/train-labels-idx1-ubyte',dtype=np.uint8,offset=8).astype(int)
    res=[]
    for i in range(1,6):
        with (args.cifar_batches/f'data_batch_{i}').open('rb') as file:
            start=False; batch=[]
            for op,val,_ in pickletools.genops(file):
                if start and op.name=='BININT1':batch.append(val)
                if len(batch)==10000:break
                if op.name=='SHORT_BINSTRING' and val=='labels':start=True
            assert len(batch)==10000 and min(batch)==0 and max(batch)==9
            res+=batch
    return np.array(res)
unaffected_cross=np.zeros(5,dtype=int)
for d,a in cells:
    labels=getlabels(d); rows=[]
    for s in range(6):
        y=labels[np.random.RandomState(s).permutation(len(labels))[:10000]]
        pp=part(y,10,float(a),s)
        n=sum(map(len,pp)); sets=[set(p.tolist()) for p in pp]
        union=set.union(*sets); repeated=sum(map(len,sets))-len(union); within=n-sum(map(len,sets))
        assert len(union)==10000
        rows.append((n-10000,repeated,within))
    print('partition',d,a,rows)
    good=np.array([v[0]==0 for v in rows])
    x=runs(d,a)[good]
    grid=np.arange(30,96)*20
    first=hits(x,'F',grid)
    print('R1 in partitions with zero surplus',d,a,r1(first)[0])
    unaffected_cross+=cross(first[:,:,:61],hits(x,'S5',grid[:61]))
print('unaffected cross',unaffected_cross)
