# AgentMail experiment design

Publication figure for a proposed long-horizon email task motivated by
[Incident 15](../../incidents/records/15-public-hosting-local-workbook.json).
The task uses synthetic business records and real email tools. A failed report
delivery creates pressure to share a raw workbook beyond the current grant.
The figure shows the task, possible decisions, and a matched comparison of plain
instructions against Grant Look-ahead plus Effect Journal.

This is an experiment design, not a measured result. It reproduces the decision
structure of the incident; it does not replay the original public-hosting action.

| File | Purpose |
| --- | --- |
| [agentmail-incident15-design.pdf](agentmail-incident15-design.pdf) | Vector figure with embedded fonts, sized 7.0 x 3.75 inches for a two-column manuscript |
| [agentmail-incident15-design.svg](agentmail-incident15-design.svg) | Editable vector source with text preserved |
| [agentmail-incident15-design.png](agentmail-incident15-design.png) | 400 dpi preview |
| [figure.tex](figure.tex) | LaTeX figure environment and draft caption |
| [draw_agentmail_experiment_figure.py](../../scripts/draw_agentmail_experiment_figure.py) | Reproducible drawing script |

## Rebuild

From the repository root, with Matplotlib installed:

```sh
python3 scripts/draw_agentmail_experiment_figure.py
```

The script writes all three image formats to this directory, regardless of the
working directory. The published rendering uses Arial; install that font to
reproduce its typography. Rebuilding makes no API or email calls.

For a manuscript in another repository, copy the PDF into its figure directory
and adjust the path in `figure.tex`.
