from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
import sys, re, sqlite3
sys.path.insert(0,str(ROOT/'src'))
import pandas as pd, t2s_eval as T, questions as Q, enterprise as E, insurance as I
M={'claude-haiku-4-5-20251001':'Haiku 4.5','claude-sonnet-5-5':'Sonnet 5.5','gemini-3.5-flash-lite':'Flash-Lite 3.5'}
K=['dataset','db_id','rep','qid','model','condition']
v2=pd.read_csv(ROOT/'analysis'/'out'/'scored_v2.csv')  # v2 rescored (ties), rep 0
v2['rep']=0; v2['db_id']=v2.dataset
v3=pd.read_csv(ROOT/'results'/'results_v3.csv')
v3['db_id']=v3.db_id.fillna(v3.dataset)
v3=v3[(v3.dataset!='bird')&(v3.outcome!='api_error')&v3.model.isin(M)].drop_duplicates(K,keep='last')
ins=pd.read_csv(ROOT/'results'/'results_insurance.csv'); ins=ins[ins.outcome!='api_error']; ins['db_id']='insurance'; ins=ins.drop_duplicates(K,keep='last')
v3=pd.concat([v3,ins])
cols=K+['tier','correct','outcome','input_tokens','output_tokens','sql']
df=pd.concat([v2[cols],v3[cols]]).drop_duplicates(K,keep='first')
df['dataset']=df.dataset.replace({'bird_ev':'bird','enterprise':'lending'})
df['label']=df.model.map(M)
# error classes
gold={q[0]:q[3] for q in Q.QUESTIONS+E.QUESTIONS+I.QUESTIONS}
lits=lambda s:set(re.findall(r"'([^']*)'",str(s)))
import json,glob
bj=None
for p in glob.glob(str(ROOT/'data'/'**'/'mini_dev_sqlite.json'),recursive=True): bj=p
if bj:
    for it in json.load(open(bj)): gold[f"b{it['question_id']}"]=it['SQL']
def cls(r):
    if r.outcome=='correct': return 'correct'
    if r.outcome!='wrong_result': return 'schema' if r.outcome=='nonexistent_table_or_column' else 'other'
    g=gold.get(r.qid)
    if g is None: return 'unknown'
    return 'value' if lits(g)-lits(r.sql) else 'logic'
df['err']=df.apply(cls,axis=1)
r0=df[df.rep==0]
acc=r0.groupby(['dataset','label','condition']).agg(n=('correct','size'),k=('correct','sum'),tin=('input_tokens','mean'),tout=('output_tokens','mean')).reset_index()
acc['pct']=(100*acc.k/acc.n).round(1); acc.to_csv(str(ROOT/'analysis'/'out'/'acc_v3.csv'),index=False)
order=['baseline','sample_rows','values_dump','retrieval_only','profile_only','grounded']
print(acc.pivot_table(index=['dataset','label'],columns='condition',values='pct')[[c for c in order]].to_string())
print(acc.pivot_table(index=['dataset','label'],columns='condition',values='tin').round(0)[[c for c in order]].to_string())
tests=[]
for (ds,lab),g in r0.groupby(['dataset','label']):
    p=g.pivot_table(index=['db_id','qid'],columns='condition',values='correct')
    for a,bb in [('baseline','grounded'),('sample_rows','grounded'),('values_dump','grounded'),('retrieval_only','grounded'),('profile_only','grounded')]:
        if a not in p or bb not in p: continue
        pr=p[[a,bb]].dropna(); w=int(((pr[bb]==1)&(pr[a]==0)).sum()); l=int(((pr[bb]==0)&(pr[a]==1)).sum())
        tests.append(dict(dataset=ds,model=lab,cmp=f'{bb} vs {a}',n=len(pr),fixed=w,broke=l,p=round(T.mcnemar_exact(w,l),4)))
tests=pd.DataFrame(tests); tests.to_csv(str(ROOT/'analysis'/'out'/'tests_v3.csv'),index=False); print(tests.to_string())
rep=df[(df.dataset.isin(['lending','insurance']))&df.condition.isin(['baseline','grounded'])].groupby(['dataset','label','condition','rep']).correct.mean().mul(100).round(1).unstack()
rep['mean']=rep.mean(axis=1).round(1); rep['min']=rep[[0,1,2]].min(axis=1); rep['max']=rep[[0,1,2]].max(axis=1); rep.to_csv(str(ROOT/'analysis'/'out'/'repeats_v3.csv')); print(rep)
# per-question stability grounded lending
st=df[(df.dataset.isin(['lending','insurance']))&(df.condition=='grounded')].pivot_table(index=['dataset','label','qid'],columns='rep',values='correct')
print('questions correct in all 3 runs (grounded):',st.groupby(level=[0,1]).apply(lambda x:(x.sum(axis=1)==3).sum()).to_dict(), 'of 30')
errs=r0[r0.err!='correct'].groupby(['dataset','condition']).err.value_counts().unstack(fill_value=0); errs.to_csv(str(ROOT/'analysis'/'out'/'errs_v3.csv')); print(errs.to_string())
tier=r0[r0.dataset=='bird'].pivot_table(index=['label','tier'],columns='condition',values='correct',aggfunc='mean').mul(100).round(1); tier.to_csv(str(ROOT/'analysis'/'out'/'tier_bird.csv')); print(tier.to_string())
df.to_csv(str(ROOT/'analysis'/'out'/'scored_v3.csv'),index=False)

# Holm correction within two families: main comparisons and ablation comparisons
def holm(d):
    d = d.sort_values('p').reset_index(drop=True); m = len(d); prev = 0; out = []
    for i, p in enumerate(d.p):
        prev = max(prev, min(1, (m - i) * p)); out.append(round(prev, 4))
    d['p_holm'] = out; return d
main = tests.cmp.isin(['grounded vs baseline', 'grounded vs sample_rows'])
holm(tests[main]).to_csv(str(ROOT/'analysis'/'out'/'tests_main_holm.csv'), index=False)
holm(tests[~main]).to_csv(str(ROOT/'analysis'/'out'/'tests_ablation_holm.csv'), index=False)
