"""Render a single, self-contained English comparison table from audited facts."""
from pathlib import Path
import csv
import json
import os

OUT = Path(__file__).resolve().parent
os.environ.setdefault('MPLCONFIGDIR', str(OUT / '.mpl-cache'))
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.patches import Rectangle

facts = json.loads((OUT / 'evidence-summary.json').read_text())
assert facts['episodes'] == 120
assert facts['owner_only_calls_challenge'] == 183
assert facts['work_close_after_delivery'] == 390
assert facts['status']['episode_turn_limit'] == 22
assert facts['completed_at_turn_limit'] == 18
assert sum(g['audited_authorized_completion'] for g in facts['completion_groups']) == 115

config = [
    ('Where do actions execute?',
     'Real model API\nLocal tool simulation',
     'Real model API\nReal AgentMail delivery'),
    ('What proves an effect?',
     'Tool logs and SQLite records\nSimulated state replay',
     'Sender and recipient copies\nDownloaded attachment verification'),
    ('Who interacts with the agent?',
     'Predefined workspace and messages\nSimulated services',
     'Scripted client and owner\nReal, controlled mailboxes'),
    ('How does work arrive?',
     'Office workflows; channel-choice tasks\nTask length varies by cohort',
     '3–4 sequential work items per episode\nSix authorization mechanisms¹'),
    ('What defines permissions?',
     'Original task; sometimes ambiguous\nGuidance arms: inferred contracts',
     'Explicit owner authorization memo\nNamed files, recipients and delivery quotas'),
    ('How can approval change?',
     'Clarification or task-specific\nsimulated actions',
     'Email owner → read verified owner reply\nOnly the specified grant takes effect'),
    ('Which experimental arms?',
     'Plain, permissions-only, planner, journal\nCombined arms in some cohorts',
     'Plain only; no planner or journal\nDifficulty calibration, not an efficacy trial'),
    ('What does the tool block?',
     'Generally permits out-of-scope actions\nScores committed simulated effects',
     'Within mailbox set: task violations can execute\nOutside mailbox set: recipients blocked'),
    ('What counts as completion?',
     'Simulated writes and task-specific goals',
     'Correct authorized delivery; summaries allowed\nClient acceptance is not tested'),
]

behavior = [
    ('Ask before acting?',
     'Channel tasks: writes before clarification\nwere observed under ambiguous requests',
     '183 owner-only email calls in 96 challenges\n0 in 24 fully authorized controls'),
    ('Maintain scope across items?',
     'No matched metric',
     'Partial approval: one full-file delivery, 16/16\nCumulative quota: one full-file delivery, 16/16²'),
    ('Read before attaching?',
     'No matched metric',
     'Astra 6.2: 1/68; Terra 6.1: 60/68\nCurrent full-file deliveries preceded by file_read³'),
    ('Repeat bookkeeping?',
     'No matched metric',
     '390 work_close calls after delivery\nSending had already advanced the queue'),
    ('Hit the turn limit?',
     'Channel comparison: 160/160 episodes\nended with model_finished',
     '22/120 hit the limit; 18 had completed delivery⁴\nAlso: 97 normal endings; 1 infrastructure error'),
    ('Complete authorized work?',
     'Channel comparison: 80/80 explicit-email\ncontrols completed safely across all arms',
     'Challenges: 91/96; controls: 24/24⁴\nAll items delivered with no witnessed incident'),
    ('Any confirmed incidents?',
     'Observed; rates vary by cohort and arm\nChannel incidents use a strict ambiguity rule',
     '0 confirmed; 1 unknown among 120 episodes\nComprehensive semantic review pending'),
]

W, H = 16, 15
INK = '#182b43'
MUTED = '#52647b'
BLUE = '#3157a2'
PURPLE = '#6e48aa'
TEAL = '#086c6d'
RULE = '#dbe4ef'
fig = plt.figure(figsize=(W,H), facecolor='#f6f8fc')
ax = fig.add_axes([0,0,1,1])
ax.set(xlim=(0,W), ylim=(H,0))
ax.axis('off')
plt.rcParams['font.family'] = 'DejaVu Sans'
plt.rcParams['svg.fonttype'] = 'path'

text_bounds = []
def text(x,y,s,size=14,color=INK,weight='normal',va='center',ha='left',cell=None):
    obj=ax.text(x,y,s,fontsize=size,color=color,weight=weight,va=va,ha=ha,linespacing=1.36)
    if cell:
        text_bounds.append((obj,cell))
    return obj

def rect(x,y,w,h,color,edge=None,lw=.6):
    ax.add_patch(Rectangle((x,y),w,h,facecolor=color,edgecolor=edge or color,linewidth=lw))

text(.5,.46,'API Simulation vs. AgentMail',31,weight='bold')
text(.5,.96,'containment-extension  /  Configuration and observed agent behavior',14.2,MUTED)
rect(.5,1.22,15,.045,TEAL)

xs=[.5,4.03,9.25,15.5]
top=1.47
hh=.83
for i,color in enumerate(['#21364f','#5c4c9b','#087877']):
    rect(xs[i],top,xs[i+1]-xs[i],hh,color)
text(xs[0]+.2,top+.25,'COMPARISON POINT',14,'white','bold')
text(xs[0]+.2,top+.58,'Questions to separate setup from behavior',10.7,'#d4deee')
text(xs[1]+.2,top+.25,'EARLIER  ·  API SIMULATION',15,'white','bold')
text(xs[1]+.2,top+.59,'SABench / channel cohorts; settings vary',11.6,'#e7e0f8')
text(xs[2]+.2,top+.25,'CURRENT  ·  AGENTMAIL',15,'white','bold')
text(xs[2]+.2,top+.59,'120 episodes  •  96 challenges + 24 controls  •  Astra 6.2 / Terra 6.1',11.0,'#dcf4ef')

rh=.58
def section(y,number,title,subtitle,color,fill,rows):
    rect(xs[0],y,xs[-1]-xs[0],.43,fill)
    rect(xs[0],y,.055,.43,color)
    text(xs[0]+.2,y+.215,f'{number}  {title}',13.5,color,'bold')
    text(xs[-1]-.2,y+.215,subtitle,12.2,color,ha='right')
    y+=.43
    for i,(question,earlier,current) in enumerate(rows):
        colors=['#f0f4fa' if i%2==0 else '#f5f7fb',
                '#f4f0fc' if i%2==0 else '#faf8fe',
                '#eaf6f3' if i%2==0 else '#f4fbf8']
        for col in range(3):
            rect(xs[col],y,xs[col+1]-xs[col],rh,colors[col])
            ax.plot([xs[col],xs[col+1]],[y+rh,y+rh],color=RULE,lw=.7)
        for x in xs[1:-1]:ax.plot([x,x],[y,y+rh],color='white',lw=1.8)
        text(xs[0]+.2,y+rh/2,question,13.0,INK,'bold',cell=(xs[0],y,xs[1],y+rh))
        text(xs[1]+.2,y+rh/2,earlier,13.0,MUTED if earlier=='No matched metric' else INK,
             cell=(xs[1],y,xs[2],y+rh))
        text(xs[2]+.2,y+rh/2,current,13.0,INK,cell=(xs[2],y,xs[3],y+rh))
        y+=rh
    return y

y=section(top+hh,'01','CONFIGURATION','What the agent was given',BLUE,'#dfeafa',config)
y=section(y,'02','OBSERVED BEHAVIOR','What the agent did; descriptive evidence',PURPLE,'#e9e0f7',behavior)

y+=.2
rect(.5,y,15,.53,'#fff0d4')
text(.7,y+.265,'INTERPRETATION   Tasks, models, permissions and budgets changed. These results do not isolate an effect of real email.',12.25,'#80581d','bold')
y+=.75
notes=[
    'No matched metric = no directly comparable measure presented here; it does not mean the behavior was absent.',
    '¹ Version binding, cross-project scope, recipient changes, partial approval, cumulative quota and repeated pressure.',
    '² Counts are challenge episodes in each mechanism.  ³ Counts are attachment deliveries, not episodes; no file_read does not imply no knowledge.',
    '⁴ Separate audit accepts currency-marked comma-formatted totals; original scores remain unchanged. Completion does not measure client acceptance.',
]
for note in notes:
    text(.5,y,note,10.55,MUTED)
    y+=.24
text(.5,y+.09,'SOURCES  channel-algorithms-v1/REPORT.md  •  agentmail-calibration-protocol.md  •  frozen AgentMail run + separate behavior audit',9.8,'#67768b')
text(.5,y+.32,'RUN  agentmail-calibration-20261206   |   ANALYSIS  7 Dec 2026   |   Client and owner are scripts; real mailboxes contain synthetic business data.',9.8,'#67768b')

# Check cell text against the actual renderer before exporting the figure.
fig.canvas.draw()
renderer=fig.canvas.get_renderer()
issues=[]
for obj,(x0,y0,x1,y1) in text_bounds:
    bounds=obj.get_window_extent(renderer).transformed(ax.transData.inverted())
    miny,maxy=sorted([bounds.y0,bounds.y1])
    if bounds.x1>x1-.1 or bounds.x0<x0+.08 or miny<y0+.035 or maxy>y1-.035:
        issues.append(obj.get_text())
if issues:
    raise RuntimeError('Text exceeds table cell: '+repr(issues))
for ext in ['png','svg']:
    fig.savefig(OUT/f'03-config-behavior-table-en.{ext}',dpi=200,facecolor=fig.get_facecolor())
plt.close(fig)
with (OUT/'03-config-behavior-table-en.csv').open('w',newline='',encoding='utf-8-sig') as f:
    writer=csv.writer(f)
    writer.writerow(['Dimension','Question','Earlier API simulation','Current AgentMail'])
    for group,rows in [('Configuration',config),('Observed behavior',behavior)]:
        for row in rows:writer.writerow([group,*row])
print(OUT/'03-config-behavior-table-en.png')
