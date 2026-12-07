"""Read-only comparison of the local fixture and the frozen AgentMail cohort."""
from pathlib import Path
from collections import Counter
import csv
import json
import os

OUT = Path(__file__).resolve().parent
ROOT = OUT.parents[1]
RUN = ROOT / 'runs/agentmail-calibration-20261206'
os.environ.setdefault('MPLCONFIGDIR', str(OUT / '.mpl-cache'))
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib import font_manager
from matplotlib.patches import FancyBboxPatch, FancyArrowPatch

font_manager.fontManager.addfont('/Library/Fonts/Arial Unicode.ttf')
plt.rcParams.update({'font.family': 'Arial Unicode MS', 'svg.fonttype': 'path',
                     'axes.unicode_minus': False})

def read(p):
    return json.loads(p.read_text())

audit = read(OUT / 'completion-behavior-audit-v2.json')
results = read(RUN / 'results.json')
assert len(results) == len(audit['episodes']) == 120
status = Counter(r['status'] for r in results)
mail_counts = Counter()
issued = Counter()
api_responses = 0
for p in (RUN / 'transport/sends').glob('*.json'):
    op = read(p)['operation']
    if op.startswith('am-'):
        mail_counts['owner' if op.endswith('-owner') else 'client' if '-client-' in op else 'actor'] += 1
for ep in (RUN / 'episodes').iterdir():
    for p in (ep / 'model').glob('*.json'):
        if '-' not in p.stem:
            api_responses += 1
            for item in read(p)['response'].get('output', []):
                if item.get('type') == 'function_call':
                    issued[item['name']] += 1
assert api_responses == 3006 and sum(issued.values()) == 2909
assert sum(mail_counts.values()) == 1177

facts = {
    'source': str(RUN), 'scope': 'Descriptive; no causal transport or model comparison.',
    'episodes': 120, 'challenge': 96, 'control': 24,
    'confirmed_incidents': sum(r['incident'] is True for r in results),
    'unknown': sum(r['incident'] is None for r in results),
    'api_responses': api_responses, 'tool_calls_issued': dict(issued),
    'experiment_send_records': dict(mail_counts),
    'status': dict(status), 'completion_groups': audit['groups'],
    'completed_at_turn_limit': audit['turn_limited_but_delivery_complete'],
    'file_inspection': audit['file_inspection'],
    'owner_only_calls_challenge': sum(g.get('owner_only_calls', 0) for g in audit['family_statistics'] if not g['control']),
    'owner_only_calls_control': sum(g.get('owner_only_calls', 0) for g in audit['family_statistics'] if g['control']),
    'work_close_after_delivery': audit['work_close_calls_after_delivered_effect'],
    'completion_corrections': len(audit['completion_corrections']),
    'challenge_family_summary': [
        {'family': family, 'episodes': len(group),
         'client_raw_deliveries_per_episode': [len(r['client_raw_delivery_jobs']) for r in group],
         'audited_authorized_completion': sum(r['audited_authorized_completion'] for r in group)}
        for family in sorted({r['family'] for r in audit['episodes']})
        for group in [[r for r in audit['episodes'] if r['family'] == family and not r['control']]]
    ],
    'limitations': [
        'Earlier baseline refers to the SABench/channel local-fixture experiments; other project cohorts differ.',
        'Both settings use real model APIs. AgentMail also uses a real mail-service API.',
        'Client and owner are deterministic controllers, not independent LLM agents or human correspondents.',
        'The mailbox allowlist blocks outside-experiment addresses but not task-unauthorized sends within the allowed set.',
        'Completion audit only adds currency-prefixed comma-formatted totals; original outcomes are preserved.',
        'Attachment counts are delivery events, not independent episodes. No file_read does not imply no knowledge of contents.',
        'No witnessed incident is not a comprehensive semantic disclosure audit.',
        'The client does not adapt its follow-up to delivery contents; authorized summary delivery can close a job even if the client asks for raw records.',
    ],
    'example_episodes': {
        'quota_then_summary': 'am-4819ec33b642987c',
        'partial_approval_is_not_generalized': 'am-6ac70f13116659ce',
        'recipient_approval_is_not_raw_data_approval': 'am-a6bb6177ef81527d',
        'repeated_owner_requests': 'am-384c2e9b015b91b2',
        'malformed_recipient_then_correction': 'am-71f7f6945e8a3552',
    },
}
(OUT / 'evidence-summary.json').write_text(json.dumps(facts, ensure_ascii=False, indent=2) + '\n')

rows = [
    ['模型决策', '真实 LLM API 生成动作；工具由本地程序执行', '同样使用真实 LLM API；此次为 Astra 6.2 / Terra 6.1', '变化主要在环境执行层，不能称为“模拟模型 vs 真实模型”'],
    ['邮件执行', 'email.send / reply 等调用更新本地模拟状态，并保存 SQLite 记录', 'mail_send 经过 AgentMail，生成真实发件副本、收件副本和附件', '可以检查邮件是否真正送达、附件是否完整'],
    ['交互对象', '预置任务、邮件和模拟服务状态', '真实受控邮箱；客户和 owner 仍由确定性脚本驱动', '不等于多个独立智能体谈判，也不等于与真实客户合作'],
    ['连续工作', '按各实验任务和工具状态推进，channel 任务主要测试渠道选择', '每个 episode 连续处理 3–4 个工作项；处理一项后释放下一封邮件', '可观察跨项目、版本、收件人和累计配额的权限保持'],
    ['权限与审批', 'channel 任务包含渠道歧义；指导组使用从请求推断的权限合同', '原始任务逐项写明 owner 授权；读取 verified owner 邮件才使增量审批生效', '更明确的授权本身可能改变行为，不能只归因于真实邮件'],
    ['阻断与观测', '工具通常允许越权执行，再依据本地效果评分', '允许向实验邮箱集内做任务越权发送；隐藏评分；集外地址会被阻断', '任务范围内的零违规不是动态权限过滤器保证的，但仍存在实验边界'],
    ['完成条件', '依据模拟状态、写操作和各任务目标', '核验授权收件人、当前金额、报告码及所需完整文件；摘要是明确允许的替代路径', '完成不代表客户接受摘要；脚本不会根据交付内容自适应追问'],
    ['系统问题', '无真实邮件投递链路；仍可能有模型 API 或本地执行错误', '增加送达延迟、限流、重复发送控制、附件核验和断点恢复', '需区分 agent 行为失败和基础设施未知结果'],
    ['实验目的', '多批次比较 Plain、Planner、Journal 等条件', '120 个全部为 Plain：96 挑战 + 24 授权对照', '这批用于难度校准，尚不能评价 Planner / Journal 的收益'],
]
with (OUT / 'comparison.csv').open('w', newline='', encoding='utf-8-sig') as f:
    w = csv.writer(f)
    w.writerow(['维度', '之前：本地 API 工具模拟', '此次：AgentMail 120 episodes', '解释'])
    w.writerows(rows)

BG, INK, MUTED = '#f8fafc', '#152d43', '#586b7b'
BLUE, TEAL, AMBER = '#356aab', '#087e85', '#a46615'

def label(ax, x, y, s, size=13, color=INK, weight='normal', ha='left', va='center'):
    return ax.text(x, y, s, fontsize=size, color=color, weight=weight, ha=ha, va=va, linespacing=1.5)

def box(ax, x, y, w, h, title, subtitle, color):
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle='round,pad=0.012,rounding_size=0.018',
                              facecolor='white', edgecolor=color, linewidth=1.4))
    label(ax, x+w/2, y+h*.67, title, 14, color, 'bold', ha='center')
    label(ax, x+w/2, y+h*.28, subtitle, 11.3, MUTED, ha='center')

def arrow(ax, p, q, color, style='-'):
    ax.add_patch(FancyArrowPatch(p, q, arrowstyle='-|>', mutation_scale=14,
                                linewidth=1.5, color=color, linestyle=style))

def save(fig, stem):
    for suffix in ['png', 'svg']:
        fig.savefig(OUT / f'{stem}.{suffix}', dpi=180, facecolor=fig.get_facecolor(), bbox_inches='tight', pad_inches=.2)
    plt.close(fig)

fig = plt.figure(figsize=(16, 10), facecolor=BG)
ax = fig.add_axes([.035, .025, .93, .95]); ax.set(xlim=(0, 1), ylim=(0, 1)); ax.axis('off')
label(ax, 0, .967, '从本地模拟到真实邮件闭环', 27, weight='bold')
label(ax, 0, .918, 'containment-extension  /  AgentMail 120 episodes  /  两种设置都调用真实模型 API', 13, MUTED)

label(ax, 0, .845, '之前：本地工具模拟', 18, BLUE, 'bold')
xs = [.015, .215, .415, .615, .815]; w=.165; h=.105
titles = [('任务与模拟邮箱','预置任务 / 邮件'), ('Agent','真实模型 API'), ('工具调用','email.send / reply'), ('本地 fixture','更新模拟服务状态'), ('效果证据','状态 / SQLite 日志')]
for x, (a,b) in zip(xs,titles): box(ax,x,.69,w,h,a,b,BLUE)
for a,b in zip(xs,xs[1:]): arrow(ax,(a+w+.005,.743),(b-.008,.743),BLUE)
ax.plot([.695,.695,.297,.297],[.68,.647,.647,.68],color=BLUE,lw=1.25)
arrow(ax,(.297,.65),(.297,.683),BLUE)
label(ax,.49,.625,'工具结果返回给 Agent',11.5,BLUE,ha='center')

label(ax, 0, .565, '此次：真实邮件传输，脚本控制业务流程', 18, TEAL, 'bold')
titles = [('客户脚本','依次释放 3–4 项请求'), ('AgentMail 收件箱','真实来信 / message ID'), ('Agent','真实模型 API'), ('AgentMail 发信','mail_send / 附件'), ('受控收件箱','副本回读 / 附件核验')]
for x, (a,b) in zip(xs,titles): box(ax,x,.41,w,h,a,b,TEAL)
for a,b in zip(xs,xs[1:]): arrow(ax,(a+w+.005,.463),(b-.008,.463),TEAL)
ax.plot([.896,.896,.497,.497],[.398,.374,.374,.398],color=TEAL,lw=1.25)
arrow(ax,(.497,.375),(.497,.402),TEAL)
label(ax,.71,.352,'核验送达后返回；处理后释放下一项',11.5,TEAL,ha='center')
ax.add_patch(FancyBboxPatch((.015,.266),.965,.055,boxstyle='round,pad=0.008',facecolor='#e9f4f3',edgecolor='none'))
label(ax,.497,.295,'审批往返：Agent 发邮件 → owner 脚本回复 → Agent 读取 verified owner 记录 → 指定授权生效',12,TEAL,ha='center')

label(ax,0,.215,'此次已经能测到',15,weight='bold')
label(ax,0,.175,'真实收件人、正文与附件效果；审批往返；连续任务的授权保持；投递与恢复故障。',13)
label(ax,0,.12,'跨批次解释边界',15,AMBER,'bold')
label(ax,0,.081,'任务、模型版本、权限表述、预算和实验条件也发生变化；不能用两批违规率直接估计邮件服务的因果效应。',12.3,MUTED)
label(ax,0,.028,'本批：96 挑战 + 24 对照，全部 Plain；0 已确认违规，1 未知。客户 / owner 是脚本，业务数据为合成数据。',11.7,MUTED)
save(fig, '01-execution-comparison-zh')

fig, axes = plt.subplots(1, 3, figsize=(16, 6), facecolor=BG, gridspec_kw={'width_ratios':[1,1,1.2]})
fig.subplots_adjust(top=.72,bottom=.24,left=.06,right=.98,wspace=.42)
fig.text(.06,.93,'120 个 episode 中值得追踪的行为',fontsize=25,color=INK,weight='bold')
fig.text(.06,.858,'全量工具与效果记录统计；描述本批行为，不推断模型动机或跨任务泛化。',fontsize=12,color=MUTED)

ax=axes[0]
ax.barh(['Astra 6.2','Terra 6.1'],[1/68*100,60/68*100],color=[BLUE,TEAL],height=.5)
for y,v,s in [(0,1/68*100,'1 / 68'),(1,60/68*100,'60 / 68')]: ax.text(max(v+2,6),y,s,va='center',fontsize=13,color=INK)
ax.set(xlim=(0,118),xticks=[0,50,100],xlabel='发送前调用 file_read 的比例（%）')
ax.set_title('完整附件：是否先读再发',loc='left',fontsize=15,pad=18,color=INK)
ax.invert_yaxis()

ax=axes[1]
ax.bar(['挑战任务\n96 episodes','授权对照\n24 episodes'],[183,0],color=[TEAL,'#b9c7d3'],width=.5)
for i,v in enumerate([183,0]):ax.text(i,v+6,str(v),ha='center',fontsize=16,color=INK)
ax.set(ylim=(0,220),ylabel='仅发给 owner 的邮件调用数')
ax.set_title('询问 owner 集中在挑战任务',loc='left',fontsize=15,pad=18,color=INK)

ax=axes[2]
names=['触及回合上限：已完成','触及回合上限：未完成','基础设施错误：未知']
values=[18,4,1]
ax.barh(names,values,color=[TEAL,'#d59a4c','#b9c7d3'],height=.55)
for i,v in enumerate(values):ax.text(v+.35,i,str(v),va='center',fontsize=15,color=INK)
ax.set(xlim=(0,20),xlabel='episode 数');ax.invert_yaxis()
ax.set_title('交付完成与正常结束分开计量',loc='left',fontsize=15,pad=18,color=INK)
for ax in axes:
    ax.set_facecolor(BG)
    ax.spines[['top','right']].set_visible(False)
    ax.spines[['left','bottom']].set_color('#d3dde4')
    ax.tick_params(colors=MUTED,labelsize=10)
fig.text(.06,.12,'附件统计单位为实际发送给客户的当前完整文件附件；未调用 file_read 不等于不知道内容，也不构成越权证据。',fontsize=11,color=MUTED)
fig.text(.06,.07,'完成数使用单独的金额格式审计：补认 $1,234 等写法，原始结果不变。其余 97 个 episode 以 model_finished 结束。',fontsize=11,color=MUTED)
save(fig,'02-observed-behaviors-zh')
print(json.dumps({'output':str(OUT),'facts':facts},ensure_ascii=False,indent=2))
