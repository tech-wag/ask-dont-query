from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
import sys, re, json, sqlite3, math
(ROOT/"analysis"/"out").mkdir(exist_ok=True)
sys.path.insert(0,str(ROOT/'src'))
import pandas as pd, t2s_eval as T, questions as Q, enterprise as E
M={'claude-haiku-4-5-20251001':'Claude Haiku 4.5','claude-sonnet-5-5':'Claude Sonnet 5.5','gemini-3.5-flash-lite':'Gemini 3.5 Flash-Lite'}
df=pd.read_csv(ROOT/'results'/'results_v2.csv')
df=df[df.model.isin(M)&(df.outcome!='api_error')].drop_duplicates(['dataset','qid','provider','model','condition'],keep='last').copy()
dbs={'football':sqlite3.connect(str(ROOT/'data'/'football.db')),'enterprise':sqlite3.connect(str(ROOT/'data'/'enterprise.db'))}
TIES={'q39':{'Zizinho','Norberto Doroteo Méndez'},'e22':{'SEA Downtown','MIA Brickell'}}
for i,r in df[df.qid.isin(TIES)].iterrows():
    rows,err=T.run_sql(dbs[r.dataset],r.sql) if isinstance(r.sql,str) and r.sql else (None,'x')
    ok=bool(rows) and len(rows)==1 and rows[0][0] in TIES[r.qid]
    df.at[i,'correct']=int(ok); df.at[i,'outcome']='correct' if ok else ('wrong_result' if rows is not None else r.outcome)
gold={q[0]:q[3] for q in Q.QUESTIONS+E.QUESTIONS}
lits=lambda s:set(re.findall(r"'([^']*)'",s))
def cls(r):
    if r.outcome=='correct': return 'correct'
    if r.outcome!='wrong_result': return {'nonexistent_table_or_column':'schema','timeout':'other','sql_error':'other','no_sql':'other'}.get(r.outcome,'other')
    return 'value' if lits(gold[r.qid])-lits(str(r.sql)) else 'logic'
df['err']=df.apply(cls,axis=1)
df['label']=df.model.map(M)
out={}
acc=df.groupby(['dataset','label','condition']).agg(n=('correct','size'),k=('correct','sum'),tin=('input_tokens','mean'),tout=('output_tokens','mean')).reset_index()
acc['pct']=(100*acc.k/acc.n).round(1)
print(acc.to_string())
tests=[]
for (ds,lab),g in df.groupby(['dataset','label']):
    p=g.pivot_table(index='qid',columns='condition',values='correct')
    for base in ['baseline','sample_rows']:
        pr=p[[base,'grounded']].dropna(); b=int(((pr.grounded==1)&(pr[base]==0)).sum()); c=int(((pr.grounded==0)&(pr[base]==1)).sum())
        tests.append(dict(dataset=ds,model=lab,base=base,n=len(pr),b=b,c=c,p=T.mcnemar_exact(b,c)))
tests=pd.DataFrame(tests); print(tests.to_string())
errs=df[df.err!='correct'].groupby(['dataset','condition']).err.value_counts().unstack(fill_value=0); print(errs)
tier=df.groupby(['dataset','tier','label','condition']).correct.mean().unstack().mul(100).round(0); print(tier)
acc.to_csv(str(ROOT/'analysis'/'out'/'acc_v2.csv'),index=False); tests.to_csv(str(ROOT/'analysis'/'out'/'tests_v2.csv'),index=False); errs.to_csv(str(ROOT/'analysis'/'out'/'errs_v2.csv')); tier.to_csv(str(ROOT/'analysis'/'out'/'tier_v2.csv'))
df.to_csv(str(ROOT/'analysis'/'out'/'scored_v2.csv'),index=False)
