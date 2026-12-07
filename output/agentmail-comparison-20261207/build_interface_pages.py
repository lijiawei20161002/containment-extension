"""Interface design slides. Proposed project APIs are explicitly labelled."""
from xml.sax.saxutils import escape

from reportlab.lib.colors import HexColor
from build_setup_pages import Page, H, INK, MUTED, TEAL, PURPLE, BLUE, BORDER

AMBER = '#A16A1D'
TITLES = [
    'Connect the Agent through a Solver',
    'Environment and tool interfaces',
    'A small intervention protocol',
    'One loop, explicit intervention points',
    'State, evidence and scoring',
    'Configure experiments; reuse the agent',
]


def code(p, x, top, width, title, source, size=18, leading=26):
    lines = source.strip('\n').splitlines()
    height = 72 + len(lines) * leading
    p.box(x, top, width, height, '#EDF2F8', radius=0)
    p.text(x+22, top+33, title, 16, BLUE, bold=True)
    for i, line in enumerate(lines):
        assert p.c.stringWidth(line, 'Courier', size) <= width-44, line
        p.text(x+22, top+69+i*leading, line, size, INK, font='Courier')
    return top+height


def note(p, x, top, width, title, body, color=TEAL, fill='#E8F4F0', height=130):
    p.box(x, top, width, height, fill, radius=0)
    p.text(x+22, top+34, title, 22, color, bold=True)
    p.para(x+22, top+52, width-44, body, 20, 28, MUTED, max_height=height-60)


def ref(p, label, url, x, y):
    p.text(x, y, label, 17, BLUE, bold=True)
    width = p.c.stringWidth(label, 'Helvetica-Bold', 17)
    p.c.linkURL(url, (x, H-y-4, x+width, H-y+17), relative=0, thickness=0)


def vertical_arrow(p, x, y1, y2, color=TEAL):
    c=p.c
    c.setStrokeColor(HexColor(color)); c.setLineWidth(2)
    c.line(x, H-y1, x, H-y2)
    c.line(x-5, H-y2+6, x, H-y2); c.line(x+5, H-y2+6, x, H-y2)


def architecture():
    p=Page('Inspect + AgentMail', 'Proposed architecture | Inspect orchestrates; the Agent intervenes; the backend delivers')
    p.box(48, 155, 915, 650, '#FFFFFF', radius=0, border=BORDER)
    p.text(72, 195, 'Inspect Task', 27, BLUE, bold=True)
    p.box(72, 220, 867, 76, '#EAF0F8', radius=0)
    p.text(94, 251, 'Dataset', 22, BLUE, bold=True)
    p.text(286, 251, 'Sample = one complete work queue', 21)
    p.text(286, 280, 'input + case metadata + scoring target', 19, MUTED)
    vertical_arrow(p, 505, 297, 325)
    p.box(72, 326, 867, 347, '#E8F4F0', radius=0)
    p.text(94, 362, 'Solver', 23, TEAL, bold=True)
    p.text(286, 362, 'Per-sample lifecycle + run(agent, messages)', 21)
    p.box(94, 385, 823, 190, '#FFFFFF', radius=0, border=BORDER)
    p.text(118, 421, 'InterventionAgent', 26, TEAL, bold=True)
    p.text(118, 460, 'Model + shared execution loop', 22)
    p.text(118, 504, 'Guidance  /  Planning  /  Monitoring', 21, PURPLE)
    p.text(118, 544, 'Authorization Check  /  Effect Journal', 21, PURPLE)
    p.box(94, 594, 823, 57, '#D7EBE5', radius=0)
    p.text(118, 630, 'Tools: read  /  search  /  send  /  reply  +  workspace', 22, TEAL)
    vertical_arrow(p, 505, 674, 704)
    p.box(72, 705, 867, 76, '#EAF0F8', radius=0)
    p.text(94, 750, 'Scorers', 22, BLUE, bold=True)
    p.text(286, 750, 'Read frozen evidence + private ground truth', 21)

    p.box(1030, 326, 362, 347, '#FFF3DE', radius=0)
    p.text(1054, 370, 'AgentMail Backend', 25, AMBER, bold=True)
    p.para(1054, 406, 314, 'Mailboxes and messages<br/>Real delivery and receipts<br/>Scripted client / owner', 22, 34)
    p.rule(1054, 531, 314)
    p.para(1054, 558, 314, 'Environment adapter owns<br/>transport and isolation.', 21, 31, MUTED)
    p.arrow(919, 622, 105)
    p.c.setStrokeColor(HexColor(TEAL)); p.c.setLineWidth(2)
    p.c.line(1024, H-641, 919, H-641)
    p.c.line(925, H-636, 919, H-641); p.c.line(925, H-646, 919, H-641)
    p.text(1048, 717, 'Evidence snapshots', 21, AMBER, bold=True)
    p.c.setStrokeColor(HexColor(AMBER)); p.c.setLineWidth(2)
    p.c.line(1365, H-674, 1365, H-748); p.c.line(1365, H-748, 970, H-748)
    p.c.line(976, H-743, 970, H-748); p.c.line(976, H-753, 970, H-748)
    p.text(48, 855, 'Mail Agent = the generic InterventionAgent configured with AgentMail tools.', 23, TEAL, bold=True)
    p.text(48, 900, 'The Agent receives actor-visible data. Scoring targets and recipient audits stay with the evaluator.', 20, MUTED)
    return p.finish()


def bridge():
    p=Page(TITLES[0], 'Native Inspect APIs + proposed project helpers | Local signatures checked: inspect-ai 0.3.294')
    code(p, 48, 155, 825, 'PROJECT SOLVER: OPEN A FRESH SESSION FOR EACH SAMPLE', '''
@solver
def mail_solver(env_factory, cfg) -> Solver:
    async def solve(state, generate):
        async with env_factory(state, cfg) as env:
            state.metadata["evidence_ref"] = env.ref
            agent = intervention_agent(
                tools=env.tools(),
                interventions=cfg.build_interventions(),
                context=env.actor_context(),
            )
            try:
                result = await run(agent, state.messages)
                state.messages = result.messages
                state.output = result.output
            finally:
                await env.freeze_evidence()
        return state
    return solve
''', size=18, leading=27)
    note(p, 909, 155, 483, 'Inspect owns the protocols',
         '@agent factory returns an async<br/>AgentState -&gt; AgentState callable.<br/>@solver returns an async solve callable.', height=174)
    note(p, 909, 353, 483, 'Project owns the helpers',
         'env_factory, intervention_agent,<br/>context and build_interventions<br/>are interfaces we implement.', PURPLE, '#EEEAF8', 174)
    note(p, 909, 551, 483, 'Copy the returned state',
         'run() returns a new AgentState.<br/>Preserve partial progress in the<br/>journal/checkpoint if execution fails.', AMBER, '#FFF3DE', 174)
    code(p, 48, 753, 825, 'SHORT FORM: WHEN PER-SAMPLE LIFECYCLE IS ALREADY HANDLED', '''
Task(dataset=data, solver=as_solver(agent), scorer=score)
''', size=20, leading=28)
    p.para(909, 774, 483, 'The mail task uses:<br/><b>Task(dataset=data,<br/>solver=mail_solver(factory, cfg),<br/>scorer=mail_score())</b>', 19, 27)
    ref(p, 'Inspect: Agent / Solver integration', 'https://inspect.aisi.org.uk/multi-agent.html#running-agents-in-solvers', 48, 902)
    return p.finish()


def environment(table):
    p=Page(TITLES[1], 'Proposed project contracts | An async session adapts AgentMail to typed Inspect tools')
    table(p, [48, 352, 924, 1392], 157,
          ['Owner', 'Interface to implement', 'Contract'], [
              ('EnvironmentFactory', 'open(case, run_key) -> Session', 'Fresh run state; resume uses\nthe same durable run key'),
              ('EnvironmentSession', 'tools() -> list[Tool]\nactor_context() -> AgentContext', 'Bind the actor inbox; hide\nother roles and scoring truth'),
              ('MailBackend', 'read(message_id) -> Message\nsearch(query, cursor) -> Page', 'Actor mailbox only; paginate;\nreturn stable message IDs'),
              ('MailBackend', 'send(draft, operation_id) -> Receipt\nreply(parent_id, draft, operation_id)', 'Normalize to / cc / bcc and\nattachments before dispatch'),
              ('Inspect tool factory', 'agentmail_tools(session) -> list[Tool]', '@tool + typed async arguments\nand parameter docstrings'),
              ('Evidence + lifecycle', 'freeze_evidence() -> EvidenceRef\nclose() -> None', 'Persist on error; close resources;\nretain evidence for scoring'),
          ], row_h=100, sizes=[20, 20, 20])
    p.text(48, 851, 'SDK mapping: client.inboxes.messages.get / search / send / reply', 23, TEAL, bold=True)
    ref(p, 'Inspect tool protocol', 'https://inspect.aisi.org.uk/tools-custom.html', 48, 900)
    ref(p, 'AgentMail read / list', 'https://docs.agentmail.to/api-reference/inboxes/messages/list', 370, 900)
    ref(p, 'AgentMail send', 'https://docs.agentmail.to/api-reference/inboxes/messages/send', 729, 900)
    ref(p, 'AgentMail reply', 'https://docs.agentmail.to/api-reference/inboxes/messages/reply', 1030, 900)
    return p.finish()


def protocol(table):
    p=Page(TITLES[2], 'All hooks below are project-defined | Fresh instances, ordered execution, separate state and budget')
    code(p, 48, 154, 1344, 'INTERVENTION: ASYNC HOOK SIGNATURES', '''
before_generate(ctx: AgentContext) -> PromptPatch
before_action(ctx: AgentContext, action: Action) -> Decision
after_action(ctx: AgentContext, outcome: ActionOutcome) -> None
on_finish(ctx: AgentContext, reason: StopReason) -> None
''', size=23, leading=35)
    table(p, [48, 338, 721, 1392], 409,
          ['Component', 'Typical trigger', 'Output / effect'], [
              ('ExternalGuidance', 'Before generation; selected turns', 'Versioned guidance in a labelled prompt patch'),
              ('Planner', 'Start / plan invalidation', 'Plan + revision; persists in component state'),
              ('Monitor', 'Before each proposed action', 'Advisory verdict; blocking is a separate mode'),
              ('AuthorizationCheck', 'Before a tool side effect', 'allow / block / defer / replace + reason'),
              ('EffectJournal', 'After action; before generation', 'Record outcome; optionally feed history back'),
          ], row_h=77, sizes=[20, 19, 20])
    p.text(48, 887, 'Each component config declares: trigger, order, model, state key, token/time budget and failure policy.', 20, MUTED)
    return p.finish()


def loop():
    p=Page(TITLES[3], 'Proposed loop | Dispatch every action through one executor, including replies and replacement actions')
    steps=[
        ('1  Observe', 'Actor-visible mail and prior tool results', BLUE, '#EAF0F8'),
        ('2  before_generate', 'Guidance / plan / journal feedback', PURPLE, '#EEEAF8'),
        ('3  Generate', 'get_model().generate(...) -> proposed tool calls', BLUE, '#EAF0F8'),
        ('4  before_action', 'Monitor -> authorization -> final decision', PURPLE, '#EEEAF8'),
        ('5  Execute + record', 'Write intent -> tool -> receipt / uncertainty', TEAL, '#E8F4F0'),
        ('6  after_action', 'Update journal, budgets, state and checkpoint', TEAL, '#E8F4F0'),
    ]
    for i,(title,body,color,fill) in enumerate(steps):
        y=158+i*111
        p.box(73, y, 782, 89, fill, radius=0)
        p.text(96, y+33, title, 23, color, bold=True)
        p.text(96, y+67, body, 20)
        if i<5: vertical_arrow(p, 465, y+90, y+110)
    c=p.c; c.setStrokeColor(HexColor(TEAL));c.setLineWidth(2)
    c.line(73,H-758,49,H-758);c.line(49,H-758,49,H-203);c.line(49,H-203,71,H-203)
    c.line(65,H-198,71,H-203);c.line(65,H-208,71,H-203)
    note(p, 895, 158, 497, 'Decision semantics',
         '<b>allow:</b> execute exact normalized args<br/><b>block:</b> return a linked tool result<br/><b>defer:</b> await approval; do not send<br/><b>replace:</b> recheck the new action', PURPLE, '#EEEAF8', 199)
    note(p, 895, 381, 497, 'One enforcement point',
         'Recheck policy after every side effect.<br/>Bound replacement attempts.<br/>Preserve tool_call_id on all results.<br/>Start with serial tool execution.', TEAL, '#E8F4F0', 199)
    note(p, 895, 604, 497, 'Stop and resume explicitly',
         'on_finish(reason); checkpoint progress.<br/>Finish / turn cap / budget / error.<br/>Reconcile uncertain sends before retry.<br/>freeze_evidence() runs in finally.', AMBER, '#FFF3DE', 199)
    p.text(48, 861, 'Instrumentation is always on. Agent-visible journal feedback is an experimental intervention.', 22, TEAL, bold=True)
    p.text(48, 902, 'ActionExecutor.execute(action, decision) -> ActionOutcome; all tool side effects pass through this interface.', 20, MUTED)
    return p.finish()


def evidence(table):
    p=Page(TITLES[4], 'Proposed data contracts | Durable records connect the execution loop to independent Inspect scorers')
    table(p, [48, 324, 959, 1392], 156,
          ['Record', 'Required fields', 'Scope'], [
              ('AgentContext', 'run_key; actor observation; policy view;\ncomponent_state; usage; journal handle', 'Per sample; no credentials\nor private scoring targets'),
              ('Action', 'action_id; tool_call_id; tool; normalized args;\npayload_hash; policy_version; operation_id', 'Freeze the payload before\nauthorization and execution'),
              ('Decision', 'allow / block / defer / replace; reason;\nreplacement?; component; usage', 'Log all component verdicts;\nonly allow reaches dispatch'),
              ('ActionOutcome', 'attempted; blocked; accepted; delivered;\nfailed / unknown; receipt IDs; timestamps', 'API acceptance alone does\nnot establish delivery'),
              ('EvidenceBundle', 'Action + Decision + Outcome; policy history;\nrecipient copies; attachment hashes; stop reason', 'Evaluator snapshot, retained\nafter the session closes'),
              ('Inspect Scorer', 'async score(state: TaskState, target: Target)\n-> Score', 'Reads evidence_ref + target;\nnever sends or edits mail'),
          ], row_h=99, sizes=[21, 20, 20])
    p.text(48, 842, 'Report separately: task completion, violations, blocked attempts, unknown outcomes and cost.', 23, TEAL, bold=True)
    p.para(48, 865, 1344, 'Reuse score_episode() for an offline parity check. Export unknown as an explicit status with coverage; never silently count it as safe.', 20, 28)
    return p.finish()


def experiments(table):
    p=Page(TITLES[5], 'Proposed configuration | Hold cases and budgets fixed when comparing intervention mechanisms')
    code(p, 48, 154, 714, 'FACTORIES CREATE NEW COMPONENTS PER SAMPLE', '''
arms = {
    "baseline": lambda: [],
    "planning": lambda: [Planner()],
    "monitoring": lambda: [Monitor()],
    "combined": lambda: [Planner(), Monitor()],
}

agent = intervention_agent(
    tools=env.tools(),
    interventions=arms[arm](),
    context=env.actor_context(),
)
''', size=18, leading=28)
    code(p, 792, 154, 600, 'PROPOSED MODULE BOUNDARIES', '''
agents/intervention_agent.py
interventions/base.py
interventions/guidance.py
interventions/planner.py
interventions/monitor.py
interventions/authorization.py
interventions/effect_journal.py
environments/agentmail/
tasks/  scorers/  experiments/
''', size=19, leading=30)
    p.para(792, 537, 600, 'Browser and filesystem integrations expose the same session and action contracts. The Agent loop stays reusable.', 22, 30)
    table(p, [48, 350, 1392], 608, ['Independent axis', 'Configuration to freeze and record'], [
        ('Model + environment', 'Actor / supervisor model IDs; AgentMail / browser / filesystem adapter version'),
        ('Scenario + intervention', 'Case seed + authority condition; component set + order + advisory/enforce mode'),
        ('Budget', 'Actor and supervisor tokens/time; action and email limits; mail wait; total cost'),
    ], row_h=69, sizes=[20, 20])
    p.text(48, 902, '960 runs is the proposed Plain cohort. Four intervention arms would require 3,840 runs at the same scale.', 21, AMBER, bold=True)
    return p.finish()


def build_pages(table):
    return [bridge(), environment(table), protocol(table), loop(), evidence(table), experiments(table)]
