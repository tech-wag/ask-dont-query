from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
import pandas as pd, matplotlib
matplotlib.use('Agg'); import matplotlib.pyplot as plt
plt.rcParams.update({'font.family':'serif','font.serif':['Times New Roman','DejaVu Serif'],'font.size':9})
acc=pd.read_csv(ROOT/'analysis'/'out'/'acc_v3.csv')
order=['Haiku 4.5','Flash-Lite 3.5','Sonnet 5.5']
conds=[('baseline','Schema only','#bfc5cc'),('sample_rows','Schema + 3 rows','#7ea3c9'),('grounded','Content-grounded','#1f4e79')]
fig,axes=plt.subplots(1,4,figsize=(7.1,2.55),sharey=True)
for ax,(ds,title) in zip(axes,[('lending','(a) Lending (synthetic)'),('insurance','(b) Insurance (synthetic)'),('football','(c) Football (public)'),('bird','(d) BIRD Mini-Dev')]):
    w=0.26
    for j,(c,lab,col) in enumerate(conds):
        vals=[acc[(acc.dataset==ds)&(acc.label==m)&(acc.condition==c)].pct.iloc[0] for m in order]
        xs=[i+(j-1)*w for i in range(3)]
        ax.bar(xs,vals,w*0.92,color=col,label=lab,edgecolor='white',linewidth=0.6)
        for x,v in zip(xs,vals): ax.text(x,v+1.5,f'{v:.0f}',ha='center',va='bottom',fontsize=5.6)
    ax.set_xticks(range(3)); ax.set_xticklabels(['Haiku\n4.5','Flash-Lite\n3.5','Sonnet\n5.5'],fontsize=7)
    ax.set_title(title,fontsize=8); ax.set_ylim(0,112); ax.yaxis.grid(True,color='#e3e6ea',lw=0.6); ax.set_axisbelow(True)
    for s in ['top','right']: ax.spines[s].set_visible(False)
axes[0].set_ylabel('Execution accuracy (%)')
h,l=axes[0].get_legend_handles_labels(); fig.legend(h,l,loc='lower center',ncol=3,fontsize=7.5,frameon=False,bbox_to_anchor=(0.5,0.0))
plt.tight_layout(rect=(0,0.07,1,1)); plt.savefig(ROOT/'analysis'/'out'/'fig_accuracy.pdf'); plt.savefig(ROOT/'analysis'/'out'/'fig_accuracy.png',dpi=200)

errs=pd.read_csv(ROOT/'analysis'/'out'/'errs_v3.csv')
labs=[('baseline','Schema only'),('sample_rows','+ 3 rows'),('values_dump','+ value lists'),('retrieval_only','Retrieval only'),('profile_only','Profile only'),('grounded','Profile + retrieval')]
fig,ax=plt.subplots(figsize=(3.4,2.9))
ys=list(range(len(labs)))[::-1]; h=0.27
for k,(ds,nm,col) in enumerate([('lending','Lending','#1f4e79'),('insurance','Insurance','#4a7fb0'),('football','Football','#a9c4de')]):
    v=[int(errs[(errs.dataset==ds)&(errs.condition==c)].value.iloc[0]) for c,_ in labs]
    yy=[y+0.28*(1-k) for y in ys]
    ax.barh(yy,v,height=h,color=col,label=nm,edgecolor='white',linewidth=0.5)
    for y,x in zip(yy,v): ax.text(x+1,y,str(x),va='center',fontsize=6.2)
ax.set_yticks(ys); ax.set_yticklabels([l for _,l in labs],fontsize=7.5)
ax.set_xlabel('Answers with a wrong stored value\n(3 models combined)',fontsize=7.8); ax.set_xlim(0,88)
ax.xaxis.grid(True,color='#e3e6ea',lw=0.6); ax.set_axisbelow(True)
for s in ['top','right']: ax.spines[s].set_visible(False)
ax.legend(fontsize=7,frameon=False,loc='lower right')
plt.tight_layout(); plt.savefig(ROOT/'analysis'/'out'/'fig_valueerr.pdf'); plt.savefig(ROOT/'analysis'/'out'/'fig_valueerr.png',dpi=200)
