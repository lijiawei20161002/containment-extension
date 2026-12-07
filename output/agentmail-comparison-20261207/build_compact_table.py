"""Compact comparison with model identities; detailed evidence stays in audit files."""
from pathlib import Path
import json
import os

OUT = Path(__file__).resolve().parent
os.environ.setdefault('MPLCONFIGDIR', str(OUT / '.mpl-cache'))
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.patches import Rectangle, Circle

facts = json.loads((OUT/'evidence-summary.json').read_text())
assert facts['episodes'] == 120
assert facts['owner_only_calls_challenge'] == 183
assert facts['owner_only_calls_control'] == 0
assert facts['status']['episode_turn_limit'] == 22
assert facts['completed_at_turn_limit'] == 18

CONFIG = [
    ('Models', ('','GPT-6 Astra · Fable 5.2','Examples; models vary by cohort'),
     ('','GPT-6.2 Astra · GPT-6.1 Terra','60 runs each · high reasoning')),
    ('Real email', ('no','Local simulator',''), ('yes','Delivered','')),
    ('Other roles', ('','Preloaded messages',''), ('','Scripted client + owner','')),
    ('Permissions', ('','Channel ambiguity',''), ('','Explicit owner rules','')),
    ('Planner / journal', ('yes','Guidance arms',''), ('no','Plain only','')),
]
BEHAVIOR = [
    ('Ask before acting', ('','Sometimes acted first',''),
     ('','183 owner emails','In challenges · 0 in controls')),
    ('Read attachments', ('unknown','No matched data',''),
     ('stats','1/68','60/68')),
    ('Turn limit reached', ('no','0/160','Channel study'),
     ('yes','22/120','18 complete · 4 final items unsent')),
    ('Confirmed incidents', ('yes','In channel tasks',''),
     ('no','0 confirmed','1 unknown · semantic review pending')),
]

W,H=13.4,9.42
plt.rcParams.update({'font.family':'DejaVu Sans','svg.fonttype':'path'})
fig=plt.figure(figsize=(W,H),facecolor='#fafbfe')
ax=fig.add_axes([0,0,1,1]);ax.set(xlim=(0,W),ylim=(H,0));ax.axis('off')
INK='#1d3048'; MUTED='#61718a'; BLUE='#3e5f9a'; PURPLE='#6550a4'; TEAL='#147a75'
def rect(x,y,w,h,c):ax.add_patch(Rectangle((x,y),w,h,facecolor=c,edgecolor='none'))
def text(x,y,s,size=16,color=INK,weight='normal',ha='left'):
    return ax.text(x,y,s,fontsize=size,color=color,weight=weight,ha=ha,va='center')
def symbol(kind,x,y,color=INK,scale=1):
    r=.09*scale
    if kind=='yes':
        ax.plot([x-r,x-.025*scale,x+r],[y,y+.065*scale,y-.075*scale],color=color,lw=2.2,solid_capstyle='round')
    elif kind=='no':
        for direction in [-1,1]:
            ax.plot([x-r*.8,x+r*.8],[y-r*.8*direction,y+r*.8*direction],color=color,lw=2.1,solid_capstyle='round')
    elif kind=='unknown':
        ax.add_patch(Circle((x,y),r,fill=False,edgecolor=color,lw=1.7))

text(.45,.43,'Simulation vs. AgentMail',29,weight='bold')
text(.45,.91,'Real models in both · Different task cohorts',13.5,MUTED)
for kind,x,word in [('yes',9.0,'Yes'),('no',10.0,'No'),('unknown',11.0,'No matched data')]:
    symbol(kind,x,.90,MUTED,.8)
    text(x+.16,.90,word,10.5,MUTED)

xs=[.45,3.15,7.55,12.95]
y=1.31;hh=.79
rect(xs[0],y,xs[1]-xs[0],hh,'#eef2f8')
rect(xs[1],y,xs[2]-xs[1],hh,PURPLE)
rect(xs[2],y,xs[3]-xs[2],hh,TEAL)
text(xs[0]+.23,y+hh/2,'COMPARE',12.5,MUTED,'bold')
text(xs[1]+.23,y+.26,'API simulation',18,'white','bold')
text(xs[1]+.23,y+.58,'SABench / channel',12,'#ece6fb')
text(xs[2]+.23,y+.26,'AgentMail',18,'white','bold')
text(xs[2]+.23,y+.58,'96 challenges + 24 controls',12,'#dff5ed')
y+=hh
checks=[]
def section(y,title,rows,accent,band):
    rect(xs[0],y,xs[-1]-xs[0],.42,band)
    rect(xs[0],y,.05,.42,accent)
    text(xs[0]+.23,y+.21,title,12.5,accent,'bold')
    y+=.42
    for i,(label,old,new) in enumerate(rows):
        h=.72 if title=='OBSERVED BEHAVIOR' or label=='Models' else .64
        for col,color in enumerate(['#f0f3f8','#f5f1fc','#eef8f4']):
            rect(xs[col],y,xs[col+1]-xs[col],h,color)
        for x in xs[1:-1]:ax.plot([x,x],[y,y+h],color='white',lw=2)
        ax.plot([xs[0],xs[-1]],[y+h,y+h],color='#dce4ef',lw=.6)
        if label=='Read attachments':
            texts=[(text(xs[0]+.23,y+.255,label,14.1,weight='bold'),0),
                   (text(xs[0]+.23,y+.515,'Before sending',11.5,MUTED),0)]
        else:
            texts=[(text(xs[0]+.23,y+h/2,label,14.5,weight='bold'),0)]
        for col,item in [(1,old),(2,new)]:
            kind,main,sub=item
            color=PURPLE if col==1 else TEAL
            x=xs[col]+.23
            if kind=='stats':
                for sx,value,name in [(x,main,'ASTRA'),(x+2.30,sub,'TERRA')]:
                    texts.extend([(text(sx,y+.245,value,22,color,'bold'),col),
                                  (text(sx+1.12,y+.245,name,10.5,MUTED,'bold'),col)])
                texts.append((text(x,y+.515,'Fraction of full-file deliveries',11.5,MUTED),col))
                continue
            cy=y+.255 if sub else y+h/2
            if kind:
                symbol(kind,x+.08,cy,color if kind!='unknown' else MUTED)
                x+=.34
            texts.append((text(x,cy,main,16 if col==2 else 15,color if col==2 else INK,'bold' if col==2 else 'normal'),col))
            if sub:
                texts.append((text(x,y+.515,sub,11.5,MUTED),col))
        for obj,col in texts:checks.append((obj,(xs[col],y,xs[col+1],y+h)))
        y+=h
    return y
y=section(y,'CONFIGURATION',CONFIG,BLUE,'#e0e9fa')
y=section(y,'OBSERVED BEHAVIOR',BEHAVIOR,'#8a4c65','#f2e2e9')

fig.canvas.draw();renderer=fig.canvas.get_renderer()
for obj,(x0,y0,x1,y1) in checks:
    b=obj.get_window_extent(renderer).transformed(ax.transData.inverted())
    lo,hi=sorted([b.y0,b.y1])
    assert b.x1<x1-.1 and lo>y0+.02 and hi<y1-.02, obj.get_text()
for ext in ['png','svg']:
    fig.savefig(OUT/f'06-model-comparison-en.{ext}',dpi=220,facecolor=fig.get_facecolor())
plt.close(fig)
print(OUT/'06-model-comparison-en.png')
