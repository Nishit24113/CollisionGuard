import json,glob,sys,random,statistics as st,collections as C
D=sys.argv[1] if len(sys.argv)>1 else 'experiments/air-minimax-flash__598f82ef2b'; H='598f82ef2b'; SCHED=138
def rd(p):
    for f in sorted(glob.glob(p)):
        for l in open(f,encoding='utf-8',errors='replace'):
            try: yield json.loads(l)
            except ValueError: pass
ALL=list(rd(D+'/trials_shard*.jsonl'))
keys=C.Counter((r['pair_id'],r['condition'],r['rep']) for r in ALL)
print('rows',len(ALL),'| duplicate trial keys',sum(v>1 for v in keys.values()),'| typst rows',sum(r['pair_id'].startswith('typst') for r in ALL))
T=[r for r in ALL if not r['pair_id'].startswith('typst')]
AT=[a for a in rd(D+'/attempts_shard*.jsonl') if not a['pair_id'].startswith('typst')]
U=C.defaultdict(lambda:[0,0,0,None])
for f in glob.glob(D+'/proxy/*.jsonl'):
    for l in open(f,encoding='utf-8',errors='replace'):
        if '"trial"' not in l: continue
        try: q=json.loads(l)
        except ValueError: continue
        u=(q.get('response') or {}).get('usage') or {}; t=q.get('trial')
        if t and u:
            x=U[t]; x[0]+=u.get('prompt_tokens') or 0; x[1]+=u.get('completion_tokens') or 0; x[2]+=1
            rt=(u.get('completion_tokens_details') or {}).get('reasoning_tokens')
            if rt is not None: x[3]=(x[3] or 0)+rt
def tag(r): return '%s_%s_%s_r%s_a%s'%(r.get('config_hash') or H,r['pair_id'].replace('/','_'),r['condition'],r['rep'],r.get('attempt',0))
def ex(r): return r.get('extra') or {}
def both(r): return (ex(r).get('apply_status') or {})=={'agent1':'applied','agent2':'applied'}
def agents(r): return ((ex(r).get('usage') or {}).get('agents') or {}).values()
def m(n,*a): return '\\'+n+''.join('{%s}'%x for x in a)
def r1(x): s='%.1f'%x; return '0.0' if s=='-0.0' else s
A={'none':'no_note','note':'note'}; L=[]; O={}
print('\n%-5s %4s %4s %4s %6s %6s %6s %5s %8s %6s'%('arm','sched','ok','miss','bothAp','clean','succ','att','stepLim','PF%'))
for k,c in A.items():
    S=[r for r in T if r['condition']==c]; o=[r for r in S if r.get('status')=='ok']; O[k]=o
    B=[r for r in o if both(r)]; K=[r for r in B if r.get('merged_clean')]; s=sum(bool(r.get('success')) for r in o)
    miss=SCHED-len(o); att=sum(a['condition']==c for a in AT)
    lim=sum(any(a.get('status')=='LimitsExceeded' for a in agents(r)) for r in o if not both(r))
    print('%-5s %4d %4d %4d %6d %6d %6d %5d %8d %6.1f'%(k,SCHED,len(o),miss,len(B),len(K),s,att,lim,100*(len(o)-len(B))/max(len(o),1)))
    p=[bool(r.get('tests_a_pass'))+bool(r.get('tests_b_pass')) for r in K]
    M=[U[tag(r)] for r in o if tag(r) in U]
    v=lambda j:(round(st.mean(x[j] for x in M)),round(st.median(x[j] for x in M))) if M else ('','')
    a,b=v(0); d,e=v(1); f,g=v(2); tot=sum(x[0]+x[1] for x in M)
    rs=[x[3] for x in M if x[3] is not None]
    steps=[sum(int(a.get('steps') or 0) for a in agents(r)) for r in o]
    pb=[sum(int(x or 0) for x in (ex(r).get('patch_bytes') or {}).values()) for r in o]
    w=[r['wall_time_s'] for r in o]
    L+=[m('CGOutcome','minimax',k,len(o),len(B),len(K),s,''),
        m('CGCost','minimax',k,'',round(st.mean(w)),''),
        m('CGCoverage','minimax',k,miss,att),
        m('CGDiagnostics','minimax',k,p.count(1),p.count(0)),
        m('CGWorkerEffortFor','minimax',k,a,b,d,e,f,g,round(st.median(w))),
        m('CGExactTokensPerSuccess','minimax',k,round(tot/s) if s else ''),
        m('CGUsageCoverage','minimax',k,len(M),len(o)),
        m('CGExtraEffort','minimax',k,round(st.mean(steps)),round(st.median(steps)),round(st.mean(pb)),round(st.median(pb))),
        m('CGReportedUpstream','minimax',k,sum(bool(ex(r).get('upstream_both_passed')) for r in o)),
        m('CGBilling','minimax',k,'',sum(rs) if rs else 'not reported','')]
NT=[r.get('note') for r in O['note'] if r.get('note')]; UN=set(NT); WC=[len(n.split()) for n in UN]
if WC: L.append(m('CGNoteStats','minimax',len(UN),round(st.mean(WC)),round(st.median(WC))))
# available-case pairing: mean over valid reps per arm, pairs with >=1 valid rep in both arms
P=C.defaultdict(lambda:{'no_note':[],'note':[]})
for r in T:
    if r.get('status')=='ok': P[r['pair_id']][r['condition']].append(int(bool(r.get('success'))))
diff={p:st.mean(d['note'])-st.mean(d['no_note']) for p,d in P.items() if d['note'] and d['no_note']}
repo=lambda p:p.split('/')[0]
def eff(ps): return 100*st.mean(diff[p] for p in ps) if ps else float('nan')
pairs=sorted(diff); DEL=eff(pairs)
byrepo=C.defaultdict(list)
for p in pairs: byrepo[repo(p)].append(p)
rng=random.Random(0); R=sorted(byrepo); bs=[]
for _ in range(10000):
    ps=[p for rr in (rng.choice(R) for _ in R) for p in byrepo[rr]]; bs.append(eff(ps))
bs.sort(); lo,hi=bs[249],bs[9749]
loo={rr:eff([p for p in pairs if repo(p)!=rr]) for rr in R}
imp=sum(diff[p]>0 for p in pairs); wor=sum(diff[p]<0 for p in pairs); tie=len(pairs)-imp-wor
print('\npaired pairs',len(pairs),'delta %+.1f pp'%DEL,'CI [%.1f, %.1f]'%(lo,hi),'I/W/T %d/%d/%d'%(imp,wor,tie),'LOO [%.1f, %.1f]'%(min(loo.values()),max(loo.values())))
L.append(m('CGPaired','minimax',len(pairs),r1(DEL),r1(lo),r1(hi),imp,wor,tie)+m('CGLORO','minimax',r1(min(loo.values())),r1(max(loo.values()))))
NAMES=[('jinja','pallets_jinja_task'),('click','pallets_click_task'),('pillow','pillow_task'),('outlines','dottxt_ai_outlines_task'),('tiktoken','openai_tiktoken_task'),('datasets','huggingface_datasets_task'),('llama','llama_index_task'),('dirty','samuelcolvin_dirty_equals_task'),('dspy','dspy_task'),('gochi','go_chi_task')]
for n,rid in NAMES:
    z={k:[r for r in O[k] if repo(r['pair_id'])==rid] for k in A}
    sc=lambda k:(sum(bool(r.get('success')) for r in z[k]),len(z[k]),sum(both(r) and not r.get('merged_clean') for r in z[k]))
    a0,b0=sc('none'),sc('note')
    L+=[m('CGRepoCounts',n,'minimax',a0[0],a0[1],b0[0],b0[1]),m('CGRepoConflicts',n,'minimax',a0[2],b0[2]),
        m('CGRepoPaired',n,'minimax',len(byrepo[rid]),r1(eff(byrepo[rid])) if byrepo[rid] else '',r1(loo[rid]) if rid in loo else '')]
print('\n=== report inputs (minimax) ===')
for x in L: print(x)
