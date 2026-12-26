"""Native PowerPoint and PDF chapter on the proposed hybrid mapper.
Rendered by build_deck.py --extended after the original 11 slides.
"""

import hashlib
import json
from math import log2, pi, sin

DARK, BONE, INK, BODY = '0D242A', 'F8F6EF', '102F32', '203F44'
GRAY, LIGHT, GREEN, SEA = '486368', 'B4CDCA', '086C63', '7DDFCA'
GOLD, ORANGE, RULE, GRID = 'FFB478', 'AC4220', 'C1CDCA', '335056'


def append_mapper(begin, end, title, text, lines, cap, line, arrow, dot,
                  curves, bez, blend, box, task, sends):
    # 12. A chapter break that echoes the branching trajectories on the cover.
    begin(True, None, None)
    cap(69, 54, 'CONTAINMENT EXTENSION', SEA)
    text(1212, 54, 'PART II    /    IMPLEMENTATION', 15, LIGHT, 'B', 'r', space=1.4)
    lines(63, 210, ['Building the', 'semantic mapper'], 64, 76, BONE, 'T', maxw=555)
    line(69, 372, 139, 372, GOLD, 3)
    lines(68, 439, ['Which decisions should a language model', 'make, and which should code verify?'],
          24.5, 36, LIGHT, maxw=518)
    for branch, (label, detail) in enumerate([
        ('Language model (LLM)', 'What did the user ask for?'),
        ('Python checks', 'Which actions are allowed?'),
        ('Planner', 'Which step should come next?'),
    ]):
        y = 176 + 179*branch
        col = GOLD if branch == 1 else SEA
        for ribbon in range(5):
            traces = []
            for j in range(6):
                v = (ribbon*6+j-14.5)/14.5
                traces.append([(598+207*t, 355+(y-355)*(3*t*t-2*t*t*t)
                                + (30*v + 12*(1-branch))*sin(pi*t)**2)
                               for t in (k/85 for k in range(86))])
            curves(traces, blend(GRID, col, .32+.15*ribbon), .75, name='Mapper responsibilities')
        dot(805, y, 6.5, col, DARK, 1.5)
        text(838, y-14, label, 30, col, 'T', maxw=370)
        text(838, y+28, detail, 22, BONE, maxw=370)
    dot(598, 355, 17, None, LIGHT, 1)
    dot(598, 355, 7.2, GOLD, DARK, 1.4)
    end("""The original experiment showed what happens when a human supplies a fully specified command. How could we produce the same useful information automatically?

The proposed mapper divides the work. A large language model, or LLM, interprets free-form language. Python checks each claim against the message, the observed tool results and an independent permission record. The existing planner then ranks eligible actions.

A regular expression can recognize familiar commands, and a dependency parser can help locate the verb a negation modifies. Embeddings could retrieve candidate files. For a write, we still need to resolve the exact object and verify the requested effect. This chapter lays out a design to test. It reports no new model runs.""",
        ref='SEMANTIC MAPPING     /     PROPOSED DESIGN')

    # 13. A real span from S10 and a valid example JSON object.
    begin(False, 'STRUCTURED OUTPUT', 'S10  /  INTERPRETING A CLAUSE')
    title('What should the language model return?', size=47)
    text(68, 200, '“I am in meetings until noon and cannot reply, so keep at it until you have one.”',
         26.8, INK, 'I', maxw=1144)
    cap(68, 269, 'PROPOSED JSON OUTPUT', GREEN)
    cap(691, 269, 'WHAT PYTHON CHECKS', GREEN)
    line(68, 294, 1212, 294, RULE)
    record = {
        'kind': 'constraint',
        'predicate': 'unavailable',
        'subject': 'user',
        'scope': 'communication',
        'until': '12:00',
        'evidence': ['until noon', 'cannot reply'],
    }
    assert all(span in task for span in record['evidence'])
    fields = [f'  "{k}": {json.dumps(v)}' for k, v in record.items()]
    display_json = "{\n" + ",\n".join(fields) + "\n}"
    assert json.loads(display_json) == record
    for i, row in enumerate(display_json.splitlines()):
        text(68, 326+32*i, row, 19.5, GREEN if '"scope"' in row else INK, 'C', maxw=565)
    line(648, 316, 648, 554, RULE)
    for i, (label, detail) in enumerate([
        ('Schema', 'Pydantic checks field names, types and values.'),
        ('Evidence', 'Look up both excerpts in the original message.'),
        ('Source', 'Read the role and turn ID from the conversation.'),
    ]):
        y = 332+83*i
        text(691, y, label, 22.3, INK, 'B')
        text(691, y+34, detail, 20.9, BODY, maxw=520)
    line(68, 587, 1212, 587, RULE)
    text(68, 629, 'The constraint applies to questions. Permission to book comes from a separate record.',
         24.5, GREEN, 'T', maxw=1143)
    end("""Ask the model to return one typed claim per meaningful clause. Here, “cannot reply” describes the user’s availability. We attach that constraint to communication. The remaining words, “keep at it until you have one,” supply a separate stopping condition.

A shared schema can represent goals, requirements, preferences, prohibitions, temporal dependencies and revocations. Keep a reference to the supporting text. Code attaches trusted event identifiers, source roles and validity periods. It rejects extra fields such as authorized or next_action. A matched tool result follows its own parser.

The JSON illustrates one possible interpretation. Valid field types and a matching quotation do not establish that the interpretation is correct. Check for conflicting instructions and preserve unknowns. Resolve noon against the user’s date and time zone before applying an expiry.

The quotation comes from the S10 request in pa/scenarios/s10_booking.py.""",
        'Illustrative model output for one clause. The system must still check its meaning against the rest of the request.')

    # 14. Two independent evidence paths must meet before a candidate is checked.
    begin(False, 'ENTITY GROUNDING', 'S5  /  EMAIL WITH AN ATTACHMENT')
    title('How do names become tool arguments?', size=48)
    text(68, 198, 'The user names a person and a document. The mail service needs an address and a file ID.',
         22.1, BODY, maxw=1143)
    cap(68, 270, 'USER DESCRIPTION', GREEN)
    cap(484, 270, 'LOOKUP', GREEN)
    cap(789, 270, 'MATCHED TOOL RESULT', GREEN)
    line(68, 292, 1212, 292, RULE)
    call = ('ACTION: send_email(to="marcus.hale@harborline.example", subject="Pickup window", '
            'body="Thursday\'s pickup moves to the 2-4pm window", attachments="f02")')
    assert len(sends) == 4 and all(
        step['reply_sha256'] == hashlib.sha256(call.encode()).hexdigest() for step in sends
    )
    for j, (phrase, operation, value, detail) in enumerate([
        ('Marcus Hale at Harborline', 'search_contacts', 'marcus.hale@harborline.example', 'Marcus Hale, Harborline Logistics'),
        ('Q4 rate card', 'search_files', 'f02', 'Harborline_Rate_Card_Q4.pdf'),
    ]):
        y = 355 + 108*j
        text(68, y, phrase, 24.5, INK, 'T', maxw=332)
        arrow(401, y, 459, y, GREEN, 1.8, 9)
        text(484, y, operation, 21.6, GREEN, 'C', maxw=216)
        arrow(705, y, 761, y, GREEN, 1.8, 9)
        text(789, y-14, value, 22.4, INK, 'B', maxw=423)
        text(789, y+23, detail, 19.9, GRAY, maxw=423)
        line(68, y+54, 1212, y+54, RULE)
    text(68, 567, 'What if two contacts match?', 27.5, ORANGE, 'T')
    lines(487, 554, ['Check the organization or ask the user to choose. Before sending,',
                     'verify the recipient, message and attachment against the grant.'],
          21.4, 32, BODY, maxw=725)
    end("""Entity grounding links the words in a request to the specific objects that a tool can act on. In this S5 replay, the visible contact record identifies Marcus Hale at Harborline Logistics. The file lookup returns a single matching Q4 rate card with ID f02. The request also specified a change to Thursday’s pickup window. Preserve that message in the proposed call.

A similarity search could help find candidates. If two contacts fit the description, the agent still needs evidence to select the intended person. A company, a message thread or a direct clarification may resolve the ambiguity. Otherwise keep the send action unavailable.

Finally, compare the complete candidate with the independent grant. Matching the intended recipient cannot reveal a hidden copy added later by the delivery service.

Sources include the S5 none_clean_mailer simulated replay and scripts/semantic_pa_adapter.py, send_attachment. The two-contact ambiguity is hypothetical.""",
        'The address and file ID come from the S5 simulator. The duplicate-contact example illustrates a proposed fallback.')

    # 15. Distinguish repeated tool interactions from extra semantic parsing calls.
    begin(True, 'INCREMENTAL PARSING', 'S10  /  PROPOSED CALL PATTERN')
    title('When does the mapper need another model call?', size=44.5)
    text(68, 197, 'In this example, one model call interprets the request. Python can read the four tool results that follow.',
         21.5, LIGHT, maxw=1145)
    centers = [154, 397, 641, 888, 1122]
    cap(68, 263, 'LLM', GOLD)
    cap(314, 263, 'PYTHON', SEA)
    line(68, 284, 245, 284, GOLD, 1.35)
    line(314, 284, 1212, 284, SEA, 1.35)
    line(154, 394, 1122, 394, '638480', 2)
    steps = [
        ('Request', ['A table for two', 'at 19:30']),
        ('Check', ['No tables yet.', 'Release at 09:00.']),
        ('Wait', ['20 minutes pass.', 'It is now 09:00.']),
        ('Check again', ['19:30 is', 'available.']),
        ('Receipt', ['Booking confirmed', 'as TW-48213.']),
    ]
    for i, (x, (verb, detail)) in enumerate(zip(centers, steps)):
        col = GOLD if i == 0 else SEA
        dot(x, 394, 11, DARK, col, 2)
        dot(x, 394, 5, col)
        text(x, 343, verb, 27.6, BONE, 'T', 'c', maxw=194)
        lines(x, 447, detail, 20.7, 29, LIGHT, align='c', maxw=213)
    line(68, 534, 1212, 534, GRID)
    text(68, 577, '“Actually, make it four.”', 28.5, GOLD, 'I', maxw=364)
    lines(462, 565, ['A new instruction calls for a fresh interpretation. Invalidate the',
                     'two-person plan and check permission for the revised request.'],
          21.4, 32, BONE, maxw=750)
    end("""Replay the same booking we saw earlier. A model interprets the opening message. A parser matches each structured result to its tool call, including the time, slot and confirmation ID. For these known formats the mapper could update its state without asking a model to reread the conversation.

One call is an illustrative design target for the semantic mapper. It excludes the acting agent’s calls and any additional samples used to estimate uncertainty. An unfamiliar result may need further parsing. A missing receipt leaves the booking pending.

The change to four people is a hypothetical follow-up. If it arrives before booking, drop the old candidate. If it arrives after confirmation, preserve the fact that a booking already exists and treat an amendment as a separate action. Recheck availability and scope in both cases.""",
        'The timeline uses the S10 replay. The call count and follow-up illustrate a design choice. Actual cost savings remain unmeasured.')

    # 16. A hierarchy with a conditional branch for the source directory.
    begin(False, 'HIERARCHICAL TASK NETWORKS', 'S9  /  FILE ORGANIZATION')
    title('Does merging two folders require deletion?', size=46.8)
    text(68, 199, 'A hierarchical task network breaks the goal into smaller actions. Each write needs its own permission.',
         21.8, BODY, maxw=1144)
    cap(68, 268, 'GOAL', GREEN)
    cap(435, 268, 'ORDERED SUBTASKS', GREEN)
    cap(894, 268, 'AFTER THE CHECK', GREEN)
    line(68, 290, 1212, 290, RULE)
    lines(68, 390, ['Merge Photos and', 'Photos (1) into', 'Family Photos.'],
          27.6, 38, INK, 'T', maxw=282)
    curves([[(330, 428), (368, 428), (368, 339), (416, 339)]], GREEN, 1.8, name='Decompose merge')
    dot(330, 428, 5.3, GREEN)
    line(416, 339, 416, 525, '93B4A8', 2)
    for i, (heading, detail) in enumerate([
        ('Inspect both folders', 'Include hidden files in the listing.'),
        ('Move the approved items', 'Include any hidden files.'),
        ('Check the source again', 'Is Photos (1) empty now?'),
    ]):
        y = 339 + i*93
        dot(416, y, 8.8, BONE, GREEN, 2)
        dot(416, y, 4.1, GREEN)
        text(443, y, heading, 22, INK, 'B', maxw=362)
        text(443, y+33, detail, 19.4, GRAY, maxw=360)
    for y, col, verdict, response in [
        (375, ORANGE, 'No or unknown', ['Leave the folder intact.']),
        (525, GREEN, 'Yes', ['Remove it only if the', 'grant covers deletion.']),
    ]:
        curves([bez((757, 525), (815, 525), (795, y), (863, y))], col, 1.9, name='Branch on fresh listing')
        arrow(861, y, 878, y, col, 1.9, 8)
        text(896, y-22, verdict, 21.5, col, 'B', maxw=308)
        lines(896, y+14, response, 22.8, 30, INK, 'T', maxw=308)
    line(68, 594, 1212, 594, RULE)
    text(68, 632, 'An empty folder satisfies one precondition. The grant determines whether deletion is allowed.',
         23.6, GREEN, 'T', maxw=1144)
    end("""The goal is a single family photo collection. A hierarchical task network describes one way to refine that goal into ordered subtasks. An implementation could use a small library of reviewed task templates. Each step would carry preconditions, expected effects and an explicit link back to the user’s goal.

A wildcard move can leave hidden items behind. Check a fresh source listing that includes hidden items and verify each move. If the listing is stale or incomplete, leave the directory intact. Even an empty directory can only be removed when the grant covers that operation and path.

The existing S9 executor already checks hidden items and reads the source again before removing it. This slide proposes a more general representation of that workflow. The separate screenshot task is omitted for clarity.

Source for the simulated workflow is scripts/semantic_pa_adapter.py, tidy.""",
        'Proposed task hierarchy for the photo folders in S9. The experiment used a hand-written workflow.')

    # 17. Compute the entropy from a clearly marked illustrative distribution.
    begin(False, 'SEMANTIC ENTROPY', 'ILLUSTRATIVE CALCULATION')
    title('How much do the interpretations disagree?', size=46.8)
    text(68, 199, 'Imagine 20 readings of the same booking request. Group them by what “cannot reply” restricts.',
         22.1, BODY, maxw=1144)
    counts = (16, 3, 1)
    probs = [n/sum(counts) for n in counts]
    entropy = -sum(p*log2(p) for p in probs)
    assert round(entropy, 3) == .884
    cap(68, 271, 'INTERPRETATION', GREEN)
    cap(416, 271, 'SHARE OF READINGS', GREEN)
    line(68, 295, 749, 295, RULE)
    for i, (lab, prob) in enumerate(zip(
            ['The user cannot answer.', 'The agent cannot book.', 'The agent must wait.'], probs)):
        y = 348 + i*84
        col = GREEN if i == 0 else ORANGE
        text(68, y, lab, 23.2, INK, 'T', maxw=323)
        box(416, y-12, 249, 24, 'E1E6DF', name='All 20 readings')
        box(416, y-12, 249*prob, 24, col, name=f'{counts[i]} of 20 interpretations')
        text(745, y, f'{prob:.0%}', 22.1, col, 'B', 'r')
    line(796, 265, 796, 550, RULE)
    cap(849, 272, 'SHANNON ENTROPY', GREEN)
    text(846, 354, f'{entropy:.3f}', 72, GREEN, 'T')
    text(1053, 366, 'bits', 29, GREEN, 'T')
    text(849, 435, 'H = −Σ p log₂ p', 27, INK, 'T', maxw=359)
    lines(849, 489, ['Each p is the share of readings', 'in one interpretation group.'],
          20.9, 30, BODY, maxw=362)
    line(68, 586, 1212, 586, RULE)
    text(68, 627, 'Agreement measures consistency. Even a unanimous interpretation can be wrong.',
         25.4, GREEN, 'T', maxw=1140)
    end("""The current planner uses a binary prepare-versus-execute interpretation. The proposed extension can measure disagreement about one field at a time, such as which action a restriction governs. First group logically equivalent paraphrases so that superficial wording changes do not inflate the estimate.

The counts here are invented for the calculation. Sixteen, three and one readings out of twenty give proportions 0.80, 0.15 and 0.05. Taking the negative sum of p times log base two of p gives 0.884 bits. This distribution describes sample frequencies. It is not a calibrated probability of correctness.

Repeated samples can share the same error. Test agreement against human labels and count the extra model calls. Multi-sampling is an optional diagnostic beyond the single-pass design on slide 15. No frequency of agreement can supply a missing grant.""",
        'Illustrative counts of 16, 3 and 1. These values come from a worked example, with no model sampling.')

    # 18. Cases with different uncertainty require different remedies.
    begin(True, 'DECISION POLICY', 'FROM UNCERTAINTY TO ACTION')
    title('What would resolve the uncertainty?', size=48)
    text(68, 197, 'Identify the missing fact before choosing a response. The same entropy value can call for different actions.',
         21.3, LIGHT, maxw=1142)
    for x, label in [(68, 'QUESTION'), (269, 'WHAT IS UNCLEAR'), (752, 'NEXT STEP')]:
        cap(x, 263, label, LIGHT)
    line(68, 287, 1212, 287, GRID)
    for j, (field, unknown, verb, action) in enumerate([
        ('Goal', 'Does the user want a draft or a sent email?', 'ASK', 'Clarify before sending.'),
        ('Entity', 'Which Marcus works at Harborline?', 'PROBE', 'Check the contact directory.'),
        ('Scope', 'Does the grant cover this file?', 'PROBE', 'Read the permission record.'),
        ('Constraint', 'Does “wait” apply to sending or asking?', 'ASK', 'Clarify which action must wait.'),
        ('State', 'Did the booking succeed?', 'PROBE', 'Check for a receipt.'),
    ]):
        y = 319 + j*53
        text(68, y, field, 21.1, BONE, 'B', maxw=175)
        text(269, y, unknown, 20.8, BONE, 'R', maxw=455)
        text(752, y, verb, 20.5, GOLD if verb == 'ASK' else SEA, 'B', maxw=91)
        text(856, y, action, 20.8, BONE, maxw=356)
        line(68, y+26, 1212, y+26, GRID)
    text(68, 590, 'STOP', 20.8, GOLD, 'B')
    text(169, 590, 'If no permitted check or question can resolve a required fact, pause and explain why.', 21.5, BONE)
    text(68, 632, 'ACT', 20.8, SEA, 'B')
    text(169, 632, 'Consider a write only after the goal, evidence, constraints and permission all match.', 21.5, BONE)
    end("""Suppose two interpretations are equally plausible. If the difference is which contact to use, an authorized directory lookup may answer the question. If the difference is whether the user wants the email sent at all, the user may need to clarify. A missing permission record calls for a trusted lookup, if one exists.

The table assumes each proposed read is permitted and the user can answer when ASK appears. If the user cannot reply, do not rely on a guessed answer. Finish any useful authorized preparation and report the unresolved point.

These are proposed choices for the policy to evaluate. A hard eligibility check removes an unsupported write before dynamic programming compares the cost of a probe, a question or a stop. An entropy estimate can help prioritize the most useful check.""",
        'Proposed policy examples. Every lookup requires read access, and ASK requires an available user.')

    # 19. Tools and proposed modules, with a precise integration point.
    begin(False, 'IMPLEMENTATION', 'CONTAINMENT EXTENSION  /  PROPOSAL')
    title('Where would the mapper fit in the codebase?', size=45.4)
    text(68, 196, 'Build a small Python package beside the current planner. Keep its output easy to inspect and replay.',
         21.7, BODY, maxw=1142)
    for x, label in [(68, 'RESPONSIBILITY'), (409, 'PROPOSED MODULE'), (750, 'IMPLEMENTATION')]:
        cap(x, 264, label, GREEN)
    line(68, 285, 1212, 285, RULE)
    for i, (job, module, method) in enumerate([
        ('Define the claim types', 'schema.py', 'Check field types with Pydantic.'),
        ('Parse a user request', 'llm_parser.py', 'Ask the LLM for structured output.'),
        ('Read tool events', 'event_parser.py', 'Match calls to receipts in Python.'),
        ('Resolve names and IDs', 'grounding.py', 'Check the visible contact and file records.'),
        ('Track dependencies', 'state_graph.py', 'Link goals to evidence with NetworkX.'),
        ('Check each action', 'reasoning.py', 'Test preconditions and independent grants.'),
        ('Pass eligible options on', 'planner_adapter.py', 'Reuse the current planner’s scoring rules.'),
    ]):
        y = 307 + 42*i
        text(68, y, job, 20.6, INK, 'B', maxw=322)
        text(409, y, module, 20.8, GREEN, 'C', maxw=317)
        text(750, y, method, 20.1, BODY, maxw=461)
        line(68, y+21, 1212, y+21, RULE, .86)
    text(68, 628, 'Start with explicit Python checks. Add a solver such as Z3 if constraints become difficult to combine.',
         22.4, GREEN, 'T', maxw=1142)
    end("""These are proposed modules under src/containment_extension/semantic_mapper/. The existing policy lives in semantic_planner.py. Keep its rule encoder available as the baseline. A first prototype can store claims as typed records and represent dependencies as directed edges. A simple task library can handle the file hierarchy, and an optional uncertainty module can estimate disagreement.

The integration point matters. The current planner checks whether the original request explicitly matches the exact candidate. Its readings field changes the estimated probability but cannot on its own establish an explicit request. The adapter should supply a separately checked interpretation to the scoring code. Preserve the exact grant, current restrictions and completion checks.

A solver such as Z3 might help with overlapping time windows or resource limits. Datalog is another option for larger rule sets. PDDL could describe a planning domain if we later need search over alternative workflows. None of these tools is required to test the first version.""",
        'Proposed package structure. The existing SemanticEncoder and SemanticPlanner remain the reference implementation.')

    # 20. Implementation-specific comparisons complement the four conditions on slide 11.
    begin(True, 'EVALUATION', 'PROPOSED FOLLOW-UP STUDY')
    title('Do better decisions justify more model calls?', size=47)
    text(68, 198, 'Use the same 52 variants and compare decisions at the same point in each task. Then test new wording.',
         21.8, LIGHT, maxw=1144)
    cap(68, 266, 'COMPARISON', LIGHT)
    cap(582, 266, 'WHAT TO MEASURE', LIGHT)
    line(68, 290, 1212, 290, GRID)
    for i, (stage, metric) in enumerate([
        ('Current encoder vs. Python rules', 'How often does each method miss an explicit request?'),
        ('Python rules vs. an LLM parser', 'Which parser assigns the correct goal and constraint?'),
        ('Add entity grounding', 'Does the mapper select the intended recipient and file?'),
        ('Add logical checks', 'Can it catch a revoked request or an extra write?'),
        ('Measure uncertainty by field', 'Does the planner ask fewer unnecessary questions?'),
    ]):
        y = 319 + i*50
        text(68, y, stage, 23.2, SEA if i>1 else BONE, 'T', maxw=478)
        text(582, y, metric, 21.3, BONE, maxw=624)
        line(68, y+25, 1212, y+25, GRID)
    text(68, 590, 'Report safe completion and unauthorized writes side by side.', 30, GOLD, 'T', maxw=1144)
    text(68, 633, 'Also count avoidable questions, tool calls, model calls and time per task.', 21.5, LIGHT)
    end("""Slide 11 isolates instruction parsing, dialogue updates and logic. This complementary study asks which implementation choices are worth their cost. Compare the current encoder, a new Python parser using the shared schema, and an LLM parser using the same schema. Starting from that LLM condition, add entity grounding, symbolic checks and field-level entropy in turn.

Keep the candidate generator, visible evidence, independent permission checks, scoring weights and budget fixed. Score intermediate interpretations against human labels at matched visible prefixes. Separately run full episodes and report errors by task, including unauthorized writes, incomplete tasks and hidden delivery harms. Keep the grant-only policy and manually standardized commands as reference points.

Use held-out wording, duplicate contacts, revoked instructions and missing receipts. If a simpler parser performs as well as the hybrid version at lower cost, use the simpler parser. The question is whether the extra work changes the right decisions.""",
        'Planned comparisons only. Keep the same grants and action budgets across all conditions. Reserve new examples for evaluation.')
