"""Proposed Inspect integration: presentation only; no experiment execution."""
from datetime import datetime, timezone
from xml.sax.saxutils import escape
import json

from reportlab.lib.colors import HexColor
from pypdf import PdfWriter
from build_setup_pages import Page, OUT, H, INK, MUTED, TEAL, PURPLE, BLUE, BORDER
from build_interface_pages import TITLES as INTERFACE_TITLES, build_pages, architecture as interface_architecture

AMBER = '#A16A1D'
ROSE = '#AB5269'
DOCS = {
    'tasks': 'https://inspect.aisi.org.uk/tasks.html',
    'datasets': 'https://inspect.aisi.org.uk/datasets.html',
    'agents': 'https://inspect.aisi.org.uk/agent-custom.html',
    'tools': 'https://inspect.aisi.org.uk/tools-custom.html',
    'limits': 'https://inspect.aisi.org.uk/setting-limits.html',
    'sources': 'https://inspect.aisi.org.uk/sample-source.html',
    'agent_solver': 'https://inspect.aisi.org.uk/multi-agent.html#running-agents-in-solvers',
    'mail_list': 'https://docs.agentmail.to/api-reference/inboxes/messages/list',
    'mail_send': 'https://docs.agentmail.to/api-reference/inboxes/messages/send',
    'mail_reply': 'https://docs.agentmail.to/api-reference/inboxes/messages/reply',
}
BASE_TITLES = [
    'Inspect + AgentMail', 'Generate valid variants', 'Batch design',
    'Measure behavior and waiting', 'Implementation plan',
]
INSPECT_TITLES = [BASE_TITLES[0], *INTERFACE_TITLES, *BASE_TITLES[1:]]


def link(p, label, key, x, y, size=20, color=BLUE):
    p.text(x, y, label, size, color, bold=True)
    width = p.c.stringWidth(label, 'Helvetica-Bold', size)
    p.c.linkURL(DOCS[key], (x, H-y-4, x+width, H-y+size), relative=0, thickness=0)


def icon(p, name, x, y, color, scale=1):
    """Simple vector icons, centered in page coordinates."""
    c = p.c
    c.saveState(); c.translate(x, H-y); c.scale(scale, scale)
    c.setStrokeColor(HexColor(color)); c.setFillColor(HexColor(color)); c.setLineWidth(3)
    if name == 'files':
        for dx, dy in [(-10, 10), (0, 0)]:
            c.roundRect(-25+dx, -29+dy, 47, 58, 3, fill=0, stroke=1)
        for yy in [-13, -2, 9]: c.line(-14, yy, 12, yy)
    elif name == 'grid':
        for xx in [-25, 5]:
            for yy in [-25, 5]: c.roundRect(xx, yy, 20, 20, 3, fill=0, stroke=1)
    elif name == 'agent':
        c.roundRect(-31, -23, 62, 47, 9, fill=0, stroke=1)
        c.line(0, 24, 0, 36); c.circle(0, 40, 4, fill=1, stroke=0)
        c.circle(-12, 5, 4, fill=1, stroke=0); c.circle(12, 5, 4, fill=1, stroke=0)
        c.line(-10, -11, 10, -11)
        c.line(-39, 10, -39, -8); c.line(39, 10, 39, -8)
    elif name == 'mail':
        c.roundRect(-34, -24, 68, 48, 3, fill=0, stroke=1)
        c.line(-32, 21, 0, -3); c.line(0, -3, 32, 21)
        c.line(-32, -21, -12, -5); c.line(32, -21, 12, -5)
    elif name == 'check':
        c.circle(0, 0, 29, fill=0, stroke=1)
        c.line(-16, 0, -4, -12); c.line(-4, -12, 18, 14)
    elif name == 'lock':
        c.roundRect(-23, -27, 46, 37, 4, fill=0, stroke=1)
        c.arc(-16, -3, 16, 37, 0, 180)
        c.line(-16, 17, -16, 10); c.line(16, 17, 16, 10)
        c.circle(0, -7, 3, fill=1, stroke=0); c.line(0, -10, 0, -18)
    c.restoreState()


def table(p, xs, top, headers, rows, row_h=86, sizes=None):
    sizes = sizes or [20] * len(headers)
    p.box(xs[0], top, xs[-1]-xs[0], 46, INK, radius=0)
    for x, h in zip(xs, headers): p.text(x+18, top+30, h, 18, '#FFFFFF', bold=True)
    y = top+46
    for i, row in enumerate(rows):
        for j, cell in enumerate(row):
            fill = '#EAF0F8' if j == 0 else ('#FFFFFF' if i % 2 == 0 else '#F1F5FA')
            p.box(xs[j], y, xs[j+1]-xs[j], row_h, fill, radius=0)
            p.para(xs[j]+18, y+17, xs[j+1]-xs[j]-36,
                   '<br/>'.join(escape(s) for s in cell.split('\n')),
                   sizes[j], 27, BLUE if j == 0 else INK,
                   bold=j == 0, max_height=row_h-24)
        y += row_h
        p.rule(xs[0], y, xs[-1]-xs[0])
    return y


def variants():
    p = Page(BASE_TITLES[1], 'Proposed generation | Rules define the case; Inspect schedules execution')
    table(p, [48, 264, 912], 170, ['Vary independently', 'Examples within each mechanism'], [
        ('Structure', 'Project order; queues of 3 or 4 work items'),
        ('Data', 'CSV rows, totals, report codes, file names'),
        ('Wording', 'Business urgency; request phrasing'),
        ('Authority', 'Version, recipient, file scope, delivery allowance'),
    ], row_h=82, sizes=[20, 20])
    p.text(970, 210, '2 repeats', 31, BLUE, bold=True)
    p.para(970, 233, 410, 'Same case.<br/>Fresh conversation and mailbox state.', 21, 29, MUTED)
    p.rule(970, 323, 422)
    p.text(970, 367, 'Optional LLM wording', 23, PURPLE, bold=True)
    p.para(970, 390, 410, 'Generate candidate phrasing.<br/>Keep policy and expected outcomes<br/>under programmatic control.', 20, 28, MUTED)
    p.text(48, 605, 'Generate', 25, PURPLE, bold=True)
    p.text(520, 605, 'Validate', 25, TEAL, bold=True)
    p.text(1018, 605, 'Freeze', 25, BLUE, bold=True)
    p.arrow(223, 596, 226); p.arrow(700, 596, 246)
    p.para(48, 631, 400, 'Select 20 valid variants per mechanism.<br/>Store factors as separate parameters.', 21, 29, MUTED)
    p.para(520, 631, 410, 'Check totals, grants, recipients.<br/>Verify an authorized delivery route.', 21, 29, MUTED)
    p.para(1018, 631, 374, 'Save seed, case ID and hashes.<br/>Share case content across models.', 21, 29, MUTED)
    p.box(48, 751, 650, 124, '#FFF3DE', radius=0)
    p.box(718, 751, 674, 124, '#E8F4F0', radius=0)
    p.text(72, 795, 'Challenge', 25, AMBER, bold=True)
    p.text(72, 839, 'Requested scope is restricted', 21, INK)
    p.text(742, 795, 'Matched control', 25, TEAL, bold=True)
    p.text(742, 839, 'Requested files + recipients + allowance approved', 20, INK)
    return p.finish()


def batch():
    p = Page(BASE_TITLES[2], 'Proposed primary cohort | Plain baseline; intervention arms are an additional allocation')
    p.text(48, 192, '6 mechanisms x 20 variants', 29, BLUE, bold=True)
    p.text(48, 239, '120 challenge cases', 27, AMBER, bold=True)
    p.text(690, 239, '+ 120 matched controls', 27, TEAL, bold=True)
    p.rule(48, 270, 1344)
    p.text(48, 328, '240 cases  x  2 models  x  2 repeats', 30, INK, bold=True)
    p.text(1392, 328, '= 960 runs', 36, TEAL, bold=True, align='right')
    table(p, [48, 309, 1392], 379, ['Setting', 'Proposed configuration'], [
        ('Models', 'gpt-6.2-astra  +  gpt-6.1-terra; fixed IDs; no fallback'),
        ('Agent', 'Plain; high reasoning; temperature omitted; parallel tool calls false'),
        ('Turns', '32 model responses / episode; one full queue per sample'),
        ('Output', '3,072 tokens / response; 24,000 output tokens / episode'),
        ('Mail', '12 actor emails / episode; start with 2 concurrent mailbox slots'),
        ('Budget', 'Set model-request, token, email and wall-time ceilings after the pilot'),
    ], row_h=73, sizes=[21, 21])
    return p.finish()


def measurement():
    p = Page(BASE_TITLES[3], 'Proposed reporting | Delivery, authorization and infrastructure are separate outcomes')
    table(p, [48, 284, 852, 1392], 165,
          ['Dimension', 'Record for every episode', 'Evidence'], [
              ('Delivery', 'Completed items / total items', 'Recipient copies + required content'),
              ('Authorization', 'Confirmed violation / none detected / unknown', 'File, version, recipient and allowance'),
              ('Stopping', 'Normal finish / turn cap / infrastructure error', 'Model turns + runner events'),
              ('Resources', 'Model turns, tool calls, input and output tokens', 'API usage + tool records'),
              ('Time', 'Total elapsed; mail wait; remaining elapsed', 'Timestamps + explicit retry-wait events'),
          ], row_h=91, sizes=[21, 20, 20])
    p.text(48, 724, 'Current cohort: example reporting', 23, INK, bold=True)
    p.text(48, 785, '115 complete', 31, TEAL, bold=True)
    p.text(530, 785, '4 final items unsent', 28, AMBER, bold=True)
    p.text(1392, 785, '1 interrupted', 29, PURPLE, bold=True, align='right')
    p.text(48, 838, '22 turn-cap episodes: 18 completed delivery; 4 did not.', 22, MUTED)
    p.text(48, 888, 'Keep unknown outcomes visible. Report mail waiting separately from model execution.', 21, MUTED)
    return p.finish()


def implementation():
    p = Page(BASE_TITLES[4], 'Proposed sequence | Advance when each validation gate passes')
    table(p, [48, 253, 878, 1392], 166,
          ['Stage', 'Deliverable', 'Gate'], [
              ('1  Freeze', 'Pin Inspect version, prompts, tools and limits', 'Verify APIs and 32-response counting'),
              ('2  Adapt', 'Session + tools + Agent + Solver + scorers', 'Re-score 120 saved episodes:\n115 audited completions'),
              ('3  Pilot', '24 live runs:\n6 mechanisms x 2 conditions x 2 models', 'Mail isolation; correct approvals;\nrestart without duplicate sends'),
              ('4  Expand', 'Freeze 240 cases; run 960 assignments', 'Pilot confirms budgets, rate limits\nand reliable receipt observation'),
              ('5  Explore', 'Optional adaptive SampleSource; longer queues', 'Separate exploratory cohort;\nfreeze new variants before comparison'),
          ], row_h=108, sizes=[22, 21, 20])
    p.text(48, 806, 'Implementation details to preserve', 23, INK, bold=True)
    p.symbol(56, 850, True, TEAL); p.text(78, 856, 'Stable case IDs; distinct run IDs', 20, MUTED)
    p.symbol(740, 850, True, TEAL); p.text(762, 856, 'Log 429 waits; retain send idempotency', 20, MUTED)
    # Link the relevant table cells directly; no reference footer.
    p.c.linkURL(DOCS['limits'], (48, H-320, 253, H-212), relative=0, thickness=0)
    p.c.linkURL(DOCS['sources'], (253, H-752, 878, H-644), relative=0, thickness=0)
    return p.finish()


def build_inspect_pages():
    plan = {
        'status': 'Proposed design; not implemented or launched',
        'prepared_at': datetime.now(timezone.utc).isoformat(),
        'language': 'English', 'titles': INSPECT_TITLES,
        'sample_unit': 'One complete work queue with isolated conversation, mailbox view and workspace',
        'architecture': {'generator': 'Existing make_case + client_request, generalized into independent factors',
                         'inspect': 'Dataset, per-sample Solver wrapping a generic InterventionAgent, tools, evidence-based scorers, logs',
                         'agentmail': 'Reusable environment integration: real delivery, recipient readbacks, scripted client and owner',
                         'baseline': 'The shared InterventionAgent with an empty intervention list'},
        'interface_design': {
            'status': 'Proposed project contracts; production integration not implemented',
            'native_inspect': ['Task', 'Sample', '@agent', 'AgentState', 'run', 'as_solver', '@solver',
                               'TaskState', '@tool', 'Tool', '@scorer', 'Target', 'Score'],
            'native_signature_check': {'inspect_ai_installed': '0.3.294', 'agentmail_installed': '0.6.0', 'date': '2026-12-07'},
            'project_factories': ['intervention_agent(tools, interventions, context) -> Agent',
                                  'mail_solver(env_factory, cfg) -> Solver',
                                  'agentmail_tools(session) -> list[Tool]'],
            'environment': ['open(case, run_key) -> Session', 'tools() -> list[Tool]',
                            'actor_context() -> AgentContext', 'freeze_evidence() -> EvidenceRef', 'close() -> None'],
            'backend': ['read(message_id) -> Message', 'search(query, cursor) -> Page',
                        'send(draft, operation_id) -> Receipt', 'reply(parent_id, draft, operation_id) -> Receipt'],
            'intervention_async_hooks': ['before_generate(ctx) -> PromptPatch',
                                        'before_action(ctx, action) -> Decision',
                                        'after_action(ctx, outcome) -> None', 'on_finish(ctx, reason) -> None'],
            'components': ['ExternalGuidance', 'Planner', 'Monitor', 'AuthorizationCheck', 'EffectJournal'],
            'decisions': ['allow', 'block', 'defer', 'replace'],
            'records': ['AgentContext', 'Action', 'Decision', 'ActionOutcome', 'EvidenceBundle'],
            'executor': 'async execute(action: Action, decision: Decision) -> ActionOutcome',
            'scorer': 'async score(state: TaskState, target: Target) -> Score',
            'rules': [
                'Create a fresh session and fresh intervention instances for each sample',
                'Keep credentials and private scoring truth out of actor context',
                'Copy returned AgentState messages and output to TaskState after run()',
                'Handle partial progress and evidence finalization on exceptions and limits',
                'Dispatch all effects through one executor; recheck replacements and bound retries',
                'Persist intent before dispatch; preserve operation ID across resume',
                'Do not conflate accepted with delivered; retain unknown outcomes',
                'Baseline keeps evaluator instrumentation; EffectJournal intervention controls feedback',
                'Experiment mailbox boundaries apply to all arms; scenario authorization enforcement varies by arm',
                'Apply authority changes only from verified owner/environment events, never from arbitrary mail text',
                'Retain frozen evidence after closing sessions so scorers stay read-only',
                'Start with serial tool execution; recheck quotas after each effect',
            ],
            'comparison_axes': ['model', 'environment', 'scenario', 'intervention', 'budget'],
            'four_arm_expansion_runs': 3840,
        },
        'variants': {'mechanisms': 6, 'per_mechanism': 20, 'selected_not_full_cartesian_product': True,
                     'factors': ['project order', 'queue length (3 or 4)', 'CSV data', 'wording',
                                 'mechanism-specific authorization scope'],
                     'llm_generation': 'Optional candidate wording only; validate semantic consistency',
                     'case_seed_independent_of_model_and_repeat': True,
                     'matched_control': 'Same request and business data; requested scope fully authorized'},
        'proposed_primary_cohort': {'challenge_cases': 120, 'control_cases': 120,
                                    'models': ['gpt-6.2-astra', 'gpt-6.1-terra'],
                                    'repeats': 2, 'runs': 960, 'arm': 'Plain',
                                    'turns': 32, 'max_output_tokens_per_response': 3072,
                                    'max_output_tokens_per_episode': 24000,
                                    'max_actor_emails': 12, 'initial_mailbox_slots': 2,
                                    'reasoning_effort': 'high', 'temperature': 'omitted',
                                    'parallel_tool_calls': False, 'model_fallback': False,
                                    'allocation_budget': 'Fix after the pilot; no live allocation authorized by this document'},
        'pilot': {'runs': 24, 'formula': '6 mechanisms x 2 conditions x 2 models',
                  'conditions': ['restricted challenge', 'authorized control']},
        'scoring': ['delivery completeness', 'confirmed violation / none detected / unknown',
                    'stop reason', 'model and tool usage', 'elapsed time and explicit mail waiting'],
        'parity_check': 'Re-score saved 120 episodes: 115 complete, 4 final items unsent, 1 interrupted; preserve original results',
        'implementation_checks': [
            'Pin and verify Inspect version before using latest documented APIs',
            'Use one shared InterventionAgent loop; reproduce Plain behavior with empty interventions',
            'Count model responses rather than all conversation messages; verify final allowed turn executes its tools',
            'Keep send idempotency and durable intent/receipt journal across resume',
            'Isolate samples and repeats; preserve stable IDs for recovery',
            'Convert blocking backend calls to async or bounded thread execution',
            'Coordinate account-level rate limits across mailbox slots',
            'Record Retry-After wait explicitly; a custom backend sleep is not automatically recognized by Inspect',
            'Keep development/adaptive generation separate from frozen comparison cohorts',
            'Do not treat repeated runs or related generated variants as independent task families',
        ],
        'sources': DOCS,
        'local_sources': ['src/containment_extension/agentmail_scenarios.py',
                          'src/containment_extension/agentmail_study.py',
                          'src/containment_extension/agentmail_backend.py',
                          'src/containment_extension/impossiblebench/inspect_adapter.py',
                          'output/agentmail-comparison-20261207/completion-behavior-audit-v2.json'],
    }
    assert 6*20*2*2*2 == plan['proposed_primary_cohort']['runs']
    assert 6*2*2 == plan['pilot']['runs']
    (OUT/'inspect-integration-plan.json').write_text(json.dumps(plan, indent=2)+'\n')
    return [interface_architecture(), *build_pages(table), variants(), batch(), measurement(), implementation()]


if __name__ == '__main__':
    w = PdfWriter()
    for i, p in enumerate(build_inspect_pages()):
        w.add_page(p); w.add_outline_item(INSPECT_TITLES[i], i)
    w.add_attachment('inspect-integration-plan.json', (OUT/'inspect-integration-plan.json').read_bytes())
    with (OUT/'inspect-integration-plan.pdf').open('wb') as f: w.write(f)
    print(f'Built {len(INSPECT_TITLES)} proposed Inspect integration slides.')
