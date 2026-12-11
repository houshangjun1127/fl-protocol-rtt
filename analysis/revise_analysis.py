"""Recompute manuscript summaries from archived traces. No training or writes to input directories."""
import argparse
import hashlib
import json
import math
import statistics as stats
from collections import Counter
from itertools import combinations, product
from pathlib import Path

METHODS = ('fedavg', 'fedavgm', 'fedproxw', 'fedadam', 'feddyn', 'scaffold', 'uniform')
CELLS = [(d, a) for d in ('mnist','fashion','cifar10') for a in (('0.1',) if d == 'cifar10' else ('0.05','0.1','0.3'))]
TARGETS = [i / 100 for i in range(30,91)]
FINE = [i / 200 for i in range(110,185)]
RULES = ('first','ma5','ma10','sust5')
INF = math.inf
NAMES = dict(zip(METHODS, ('FedAvg','FedAvgM','BlendAvg','FedAdam','FedDyn variant','SCAFFOLD variant','Uniform')))
DATASETS = {'mnist':'MNIST','fashion':'Fashion-MNIST','cifar10':'CIFAR-10'}

def read(path):
    return json.loads(path.read_text(encoding='utf-8-sig'))

def archives(folder):
    out = {}
    for d, a in CELLS:
        for m, s in product(METHODS,range(6)):
            path, = folder.glob(f'{d}_a{a}_{m}_*_s{s}.json')
            raw = read(path)
            acc = [v['acc'] for v in raw['trace']]
            cfg = raw['cfg']
            assert [v['round'] for v in raw['trace']] == list(range(1,61)), path
            assert (cfg['dataset'],cfg['alpha'],cfg['method'],cfg['seed']) == (d,float(a),m,s), path
            out[d,a,m,s] = (path,acc,cfg)
    return out

def series(acc, rule):
    if rule == 'first':
        return list(enumerate(acc,1))
    k = int(rule[-2:] if rule.endswith('10') else rule[-1])
    if rule.startswith('ma'):
        return [(i+k,sum(acc[i:i+k])/k) for i in range(len(acc)-k+1)]
    return [(i+1,min(acc[i:i+k])) for i in range(len(acc)-k+1)]

def hit(seq,t):
    return next((i for i,v in seq if v >= t),INF)

def winners(values):
    best = min(values.values(),default=INF)
    return frozenset(m for m,v in values.items() if v == best and v < INF)

def unique_margin(values):
    a = sorted(values.values())
    return a[1]-a[0] if len(a)>=2 else 0

def summary(values, penalty=61):
    observed = [v for v in values if v < INF]
    return {'n':len(observed),'mean':stats.mean(observed) if observed else None,
            'rmtt':stats.mean(min(v,penalty) for v in values),
            'times':[None if v == INF else v for v in values]}

def groups(run):
    return {rule:{key:{t:hit(series(acc,rule),t) for t in TARGETS}
                   for key,(_,acc,_) in run.items()}
            for rule in (*RULES,'sust3','sust10')}

def compare(tables, lhs, rhs):
    all_counts = Counter()
    by_cell = {}
    for d,a in CELLS:
        count = Counter()
        for s,t in product(range(6),TARGETS):
            x,y = ({m:tables[r][d,a,m,s][t] for m in METHODS} for r in (lhs,rhs))
            rx,ry = ({m for m,v in c.items() if v < INF} for c in (x,y))
            common = rx & ry
            if len(common) < 2:
                continue
            x,y = ({m:c[m] for m in common} for c in (x,y))
            wx,wy = winners(x),winners(y)
            count['units'] += 1
            count['legacy'] += min(wx) != min(wy)
            count['set_change'] += wx != wy
            count['disjoint'] += not wx & wy
            count['disjoint_equal_reach'] += (not wx & wy) and rx == ry
            count['disjoint_different_reach'] += (not wx & wy) and rx != ry
            strict = min(unique_margin(x),unique_margin(y)) >= 2
            count['strict_eligible'] += strict
            count['strict_disjoint'] += strict and not wx & wy
            for m,n in combinations(sorted(common),2):
                dx,dy = x[m]-x[n],y[m]-y[n]
                if min(abs(dx),abs(dy)) >= 2:
                    count['pairs'] += 1
                    count['pair_reversals'] += dx*dy < 0
        by_cell[f'{d}|{a}'] = dict(count)
        all_counts.update(count)
    return {**all_counts,'by_cell':by_cell}

def finite_sustained(tables, d, a, m):
    rows=[]
    touch=0
    for s,t in product(range(6),TARGETS):
        first,sust = (tables[r][d,a,m,s][t] for r in ('first','sust5'))
        touch += first < INF
        if sust < INF:
            rows.append((sust-first,s,t,first,sust))
    return {'both':len(rows),'touch_only':touch-len(rows),'touch':touch,
            'median':stats.median(v[0] for v in rows) if rows else None,
            'mean':stats.mean(v[0] for v in rows) if rows else None,
            'maximum':max(rows) if rows else None}

def cell_summary(tables,d,a):
    target = max(t for t in TARGETS if sum(tables['first'][d,a,m,s][t] < INF for m,s in product(METHODS,range(6))) >= 30)
    out={'target':target,'rules':{}}
    for rule in RULES:
        times={m:[tables[rule][d,a,m,s][target] for s in range(6)] for m in METHODS}
        ws=[winners({m:times[m][s] for m in METHODS}) for s in range(6)]
        out['rules'][rule]={'methods':{m:summary(times[m],57 if rule=='sust5' else 61) for m in METHODS},
                           'solo':dict(Counter(next(iter(w)) for w in ws if len(w)==1)),
                           'ties':sum(len(w)>1 for w in ws), 'none':sum(not w for w in ws)}
    return out

def rmt_checks(tables):
    results={}
    for rule in RULES:
        results[rule]=row={'pair_match':0,'pair_n':0,'set_match':0,'set_n':0,'set_mismatch':[],'pair_mismatch':[]}
        for d,a in CELLS:
            for t in TARGETS:
                summaries = {m:summary([tables[rule][d,a,m,s][t] for s in range(6)],57 if rule=='sust5' else 61) for m in METHODS}
                cond={m:q['mean'] for m,q in summaries.items() if q['n']}
                cap={m:q['rmtt'] for m,q in summaries.items()}
                if cond:
                    wc,wr=winners(cond),winners(cap)
                    row['set_n']+=1
                    row['set_match']+=wc==wr
                    if wc!=wr:
                        row['set_mismatch'].append([d,a,t,sorted(wc),sorted(wr)])
                for m,n in combinations(cond,2):
                    sign=lambda z:(z>1e-9)-(z<-1e-9)
                    row['pair_n']+=1
                    equal=sign(cond[m]-cond[n])==sign(cap[m]-cap[n])
                    row['pair_match']+=equal
                    if not equal:
                        row['pair_mismatch'].append([d,a,t,m,n,cond[m]-cond[n],cap[m]-cap[n]])
    return results

def stage1(folder, run):
    selections=[]
    for d,a in CELLS:
        path=folder/f'tuned_{d}_a{a}.json'
        configs=read(path)
        for method in ('fedavgm','fedproxw','fedadam','feddyn'):
            saved=configs[f'{d}|{a}|{method}']
            candidates=[]
            for entry in saved['settings']:
                trace=entry['trace']
                score=trace[33]['acc']
                assert trace[33]['round']==34
                acc=[x['acc'] for x in trace]
                peak=max(acc)
                drop=100*(peak-min(acc[acc.index(peak):]))
                sd=stats.pstdev(acc[-10:])
                candidates.append({'label':entry['label'],'score34':score,'sd10':sd,'drop_pp':drop,'stable':sd<=.01 and drop<=5})
            best=max(candidates,key=lambda v:(v['stable'],v['score34']))
            used=[run[d,a,method,s][2] for s in range(6)]
            assert all(all(c[k]==v for k,v in saved['best_hp'].items()) for c in used)
            selections.append({'dataset':d,'alpha':a,'method':method,'source':path.name,'saved':saved['label'],
                               'reconstructed':best['label'],'stable':best['stable'],'candidates':candidates})
    return selections

def target_leaders(tables):
    result={}
    for d,a in CELLS:
        per_target={t:{m:[tables['first'][d,a,m,s][t] for s in range(6)] for m in METHODS} for t in TARGETS}
        means={t:{m:stats.mean(v) for m,v in by.items()} for t,by in per_target.items()
               if all(max(v)<INF for v in by.values())}
        ws={t:winners(v) for t,v in means.items()}
        den=num=strict_den=strict_num=0
        for t,u in combinations(means,2):
            den+=1
            num+=not ws[t]&ws[u]
            if min(unique_margin(means[t]),unique_margin(means[u])) > 2:
                strict_den+=1
                strict_num+=not ws[t]&ws[u]
        result[f'{d}|{a}']={'targets':len(means),'pairs':den,'disjoint':num,'strict_pairs':strict_den,'strict_disjoint':strict_num}
    return result

def pairwise_target_reversals(run):
    grid=[i/100 for i in range(30,96)]
    screens={'gap1':(1,.01,5),'default':(2,.01,5),'gap3':(3,.01,5),
             'sd005':(2,.005,5),'sd020':(2,.02,5),'drop3':(2,.01,3),'drop10':(2,.01,10)}
    result={key:{} for key in screens}
    for d,a in CELLS:
        times={}
        quality={}
        for m,s in product(METHODS,range(6)):
            acc=run[d,a,m,s][1]
            peak=max(acc)
            quality[m,s]=(stats.pstdev(acc[-10:]),100*(peak-min(acc[acc.index(peak):])))
            values=series(acc,'first')
            times[m,s]=[hit(values,t) for t in grid]
        by_screen={name:{'eligible':0,'reversals':0,'screened':0,'pairs':set(),'screened_pairs':set()} for name in screens}
        for m,n in combinations(sorted(METHODS),2):
            differences=[[x-y if x<INF and y<INF else None for x,y in zip(times[m,s],times[n,s])] for s in range(6)]
            worst=[tuple(max(quality[m,s][i],quality[n,s][i]) for i in (0,1)) for s in range(6)]
            for i,j in combinations(range(len(grid)),2):
                eligible=[(s,row[i],row[j]) for s,row in enumerate(differences) if row[i] is not None and row[j] is not None]
                if len(eligible)<2:
                    continue
                for name,(gap,sd,drop) in screens.items():
                    row=by_screen[name]
                    row['eligible']+=1
                    count=Counter()
                    stable=Counter()
                    for s,x,y in eligible:
                        if x*y<0 and min(abs(x),abs(y))>=gap:
                            direction=(m,n) if x<0 else (n,m)
                            count[direction]+=1
                            stable[direction]+=worst[s][0]<=sd and worst[s][1]<=drop
                    for direction,n_seed in count.items():
                        if n_seed>=2:
                            row['reversals']+=1
                            row['pairs'].add('→'.join(direction))
                        if stable[direction]>=2:
                            row['screened']+=1
                            row['screened_pairs'].add('→'.join(direction))
        for name,v in by_screen.items():
            result[name][f'{d}|{a}']={**v,'pairs':sorted(v['pairs']),'screened_pairs':sorted(v['screened_pairs'])}
    return result

def decay_analysis(folder):
    gaps={}
    for d in ('cifar','mnist'):
        gaps[d]=[]
        for s in range(6):
            record=read(folder/f'_decay_{d}_s{s}.json')
            gaps[d].append({k:100*(record['fedavg'][k]['late']-record['scaffold'][k]['late']) for k in ('0.9','0.95','0.98','1.0')})
    diff=[x['1.0']-x['0.9'] for x in gaps['cifar']]
    population=sorted(stats.mean(s) for s in product(diff,repeat=6))
    q=lambda p:population[int(p*(len(population)-1))]
    return {'gaps':gaps,'paired':diff,'mean':stats.mean(diff),'median':stats.median(diff),'interval':[q(.025),q(.975)]}

def validation(run, release, previous, historical):
    d,a='mnist','0.1'
    baseline={(m,s):run[d,a,m,s][1] for m,s in product(METHODS,range(6))}
    val=baseline.copy()
    old=baseline.copy()
    for m,s in product(('fedavgm','fedproxw','feddyn'),range(6)):
        p,=(release/'results/valretune').glob(f'valretune_mnist_a0.1_{m}_*_s{s}.json')
        val[m,s]=[x['acc'] for x in read(p)['trace']]
    if historical:
        recorded=read(historical)
        expected=set(product(('fedavgm','fedproxw','fedadam'),range(6)))
        assert {(entry['method'],entry['seed']) for entry in recorded}==expected
        for entry in recorded:
            old[entry['method'],entry['seed']]=entry['accuracy']
    else:
        for m,s in product(('fedavgm','fedproxw','fedadam'),range(6)):
            p,=(previous/'_backup_stageA_bug').glob(f'mnist_a0.1_{m}_*_s{s}.json')
            old[m,s]=[x['acc'] for x in read(p)['trace']]
    def cond(arr,t,m):
        v=[hit(series(arr[m,s],'first'),t) for s in range(6)]
        return stats.mean(vv) if (vv:=[n for n in v if n<INF]) else INF
    def leader(arr,t):
        return winners({m:cond(arr,t,m) for m in METHODS})
    return {'base_vs_val_equal_sets':sum(leader(baseline,t)==leader(val,t) for t in TARGETS),
            'base_vs_old_disjoint_sets':sum(not leader(baseline,t)&leader(old,t) for t in TARGETS),
            'old_fedadam_090':cond(old,.9,'fedadam'),'base_fedadam_090':cond(baseline,.9,'fedadam'),
            'crossing_grid':[[t,cond(baseline,t,'fedavg')-cond(baseline,t,'feddyn'),cond(val,t,'fedavg')-cond(val,t,'feddyn')] for t in FINE if .595<=t<=.70]}

def focal_pair(run):
    return {str(t):{m:summary([hit(series(run['mnist','0.1',m,s][1],'first'),t) for s in range(6)])
                    for m in ('fedavg','feddyn')} for t in (.60,.615,.64,.665,.80,.90)}

def restricted_rule_comparison(tables):
    results={}
    for rule in RULES[1:]:
        valid=disjoint=0
        for d,a in CELLS:
            for t in TARGETS:
                by_rule=[]
                for r in ('first',rule):
                    times={m:[tables[r][d,a,m,s][t] for s in range(6)] for m in METHODS}
                    shift=4 if r=='sust5' else 0
                    means={m:stats.mean(min(z+shift,61) for z in v) for m,v in times.items()}
                    by_rule.append(means)
                if not all(min(v.values())<61 for v in by_rule):
                    continue
                valid+=1
                disjoint+=not winners(by_rule[0]) & winners(by_rule[1])
        results[rule]={'units':valid,'disjoint':disjoint}
    return results

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--release',type=Path,required=True)
    origins=p.add_mutually_exclusive_group(required=True)
    origins.add_argument('--development-results',type=Path)
    origins.add_argument('--historical-accuracies',type=Path)
    p.add_argument('--output',type=Path,required=True)
    args=p.parse_args()
    folder=args.release/'results/rank_inv'
    run=archives(folder)
    previous=args.development_results/'rank_inv' if args.development_results else None
    tables=groups(run)
    result={'traces':len(run),
            'manifest':{p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p,_,_ in run.values()},
            'comparisons':{f'{x}/{y}':compare(tables,x,y) for x,y in [('first','ma5'),('first','ma10'),('ma5','ma10'),('first','sust3'),('first','sust5'),('first','sust10')]},
            'reference_targets':{f'{d}|{a}':cell_summary(tables,d,a) for d,a in CELLS},
            'sustained':{f'{d}|{a}':{m:finite_sustained(tables,d,a,m) for m in METHODS} for d,a in CELLS},
            'rmtt':rmt_checks(tables),'target_leaders':target_leaders(tables),
            'stage_a':stage1(folder,run),'decay':decay_analysis(folder),
            'validation':validation(run,args.release,previous,args.historical_accuracies),'focal_pair':focal_pair(run),
            'restricted_rule_comparison':restricted_rule_comparison(tables),
            'pairwise_target_reversals':pairwise_target_reversals(run)}
    if previous:
        comparison=archives(previous)
        result['byte_matches_between_trees']=sum(p.read_bytes()==comparison[k][0].read_bytes() for k,(p,_,_) in run.items())
    args.output.write_text(json.dumps(result,ensure_ascii=False,indent=2,allow_nan=False),encoding='utf-8')

if __name__=='__main__':
    main()
