from __future__ import annotations

import html
import json
from typing import Any


def _esc(s: Any) -> str:
    return html.escape("" if s is None else str(s))


def render_brief_html(plan: dict[str, Any]) -> str:
    meta = plan.get("meta") or {}
    fw = plan.get("framework") or {}
    structure = plan.get("structure") or {}
    vps = plan.get("view_points") or []
    atts = plan.get("attachments") or []
    plan_json = json.dumps(plan, indent=2)
    plan_json_js = json.dumps(plan_json)

    overrides = fw.get("judgment_overrides") or []
    ov_rows = "".join(
        f"<tr><td>{_esc(o.get('scope'))}</td><td>{_esc(o.get('method'))}</td>"
        f"<td>{_esc(o.get('rationale'))}</td></tr>"
        for o in overrides
    )

    alt_rows = "".join(
        f"<li><strong>{_esc(a.get('name'))}</strong> {_esc(a.get('description') or '')}</li>"
        for a in structure.get("alternatives") or []
    )

    vp_rows = "".join(
        "<label class='check'>"
        f"<input type='checkbox' data-kind='vp' data-name='{_esc(v.get('name'))}' "
        f"{'checked' if v.get('include_by_default', True) else ''}/> "
        f"<strong>{_esc(v.get('name'))}</strong> — {_esc(v.get('role') or '')}: "
        f"{_esc(v.get('description') or '')}</label>"
        for v in vps
    )

    att_rows = "".join(
        "<label class='check'>"
        f"<input type='checkbox' data-kind='att' data-title='{_esc(a.get('title'))}' "
        f"{'checked' if a.get('include_by_default', True) else ''}/> "
        f"<strong>{_esc(a.get('title'))}</strong> "
        f"({_esc((a.get('source') or {}).get('kind'))}: "
        f"{_esc((a.get('source') or {}).get('value'))})</label>"
        for a in atts
    )

    rejected = "".join(f"<li>{_esc(x)}</li>" for x in fw.get("rejected_alternatives") or [])
    analyses = "".join(f"<li>{_esc(x)}</li>" for x in structure.get("suggested_analyses") or [])

    v2_note = ""
    if fw.get("subnetwork_mode") == "v2":
        v2_note = (
            "<p class='callout'><strong>Why v2:</strong> connection-attached subnetworks are more "
            "general (including feedback of subnetworks) but less documented in classic ANP tutorials. "
            "Confirm this mode intentionally.</p>"
        )

    feedback = fw.get("feedback") or "none"
    feedback_chip = ""
    if feedback != "none":
        label = (
            "alternatives feed back"
            if feedback == "alternative"
            else "general feedback"
        )
        feedback_chip = f'<span class="chip">feedback: {_esc(label)}</span>'

    formula = fw.get("synthesis_formula") or {}
    formula_block = ""
    if formula:
        formula_block = (
            "<h3>Synthesis formula</h3>"
            f"<p><strong>{_esc(formula.get('name') or 'Formula')}</strong>: "
            f"<code>{_esc(formula.get('expr') or '')}</code></p>"
            f"<p>{_esc(formula.get('note') or '')}</p>"
        )

    sketch = fw.get("influence_sketch") or ""
    sketch_block = (
        f"<h3>Influence sketch</h3><pre>{_esc(sketch)}</pre>" if sketch else ""
    )

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8"/>
<title>{_esc(meta.get('title') or 'Design brief')}</title>
<style>
  :root {{ --ink:#1a1a1a; --muted:#5c5c5c; --line:#d8d8d8; --accent:#0b6e4f; --paper:#fafafa; }}
  body {{ font-family: "Segoe UI", system-ui, sans-serif; color: var(--ink); background: var(--paper);
         margin: 0; padding: 2rem; line-height: 1.45; max-width: 920px; }}
  h1 {{ font-size: 1.6rem; margin: 0 0 .25rem; }}
  h2 {{ font-size: 1.15rem; margin-top: 1.75rem; border-bottom: 1px solid var(--line); padding-bottom: .25rem; }}
  .muted {{ color: var(--muted); }}
  .chips {{ display: flex; flex-wrap: wrap; gap: .4rem; margin: 1rem 0; }}
  .chip {{ background: #e8f5f0; color: var(--accent); border-radius: 999px; padding: .25rem .7rem;
           font-size: .8rem; font-weight: 650; }}
  .callout {{ background: #fff8e6; border: 1px solid #f0d78c; padding: .75rem 1rem; border-radius: 8px; }}
  .check {{ display: block; margin: .35rem 0; }}
  details {{ margin: .5rem 0; }}
  button {{ background: var(--accent); color: #fff; border: none; border-radius: 8px;
            padding: .55rem 1rem; font-weight: 650; cursor: pointer; }}
  table {{ border-collapse: collapse; width: 100%; }}
  td, th {{ border: 1px solid var(--line); padding: .35rem .5rem; text-align: left; font-size: .9rem; }}
  pre {{ background: #fff; border: 1px solid var(--line); padding: .75rem; overflow: auto; font-size: .8rem; }}
</style>
</head>
<body>
  <h1>{_esc(meta.get('title') or meta.get('decision_name') or 'Design brief')}</h1>
  <p class="muted">Pattern <code>{_esc(meta.get('pattern_id'))}</code> · Decision
     <strong>{_esc(meta.get('decision_name'))}</strong></p>
  <div class="chips">
    <span class="chip">form: {_esc(fw.get('model_form'))}</span>
    {feedback_chip}
    <span class="chip">merits: {_esc(fw.get('control_merits'))}</span>
    <span class="chip">mode: {_esc(fw.get('subnetwork_mode'))}</span>
    <span class="chip">judgments: {_esc(fw.get('default_judgment_method'))}</span>
  </div>
  {v2_note}

  <h2>1. Framework and rationale</h2>
  <p>{_esc(fw.get('rationale'))}</p>
  <p>{_esc(fw.get('discussion'))}</p>
  {sketch_block}
  {formula_block}
  <h3>Rejected alternatives</h3>
  <ul>{rejected or '<li class="muted">(none listed)</li>'}</ul>

  <h2>2. Framework details</h2>
  <p>{_esc(structure.get('discussion'))}</p>
  <h3>Alternatives</h3>
  <ul>{alt_rows}</ul>
  <h3>Judgment overrides</h3>
  <table><thead><tr><th>Scope</th><th>Method</th><th>Rationale</th></tr></thead>
  <tbody>{ov_rows or '<tr><td colspan="3" class="muted">None</td></tr>'}</tbody></table>
  <h3>Suggested analyses</h3>
  <ul>{analyses or '<li class="muted">(none)</li>'}</ul>
  <details><summary>Networks (raw)</summary>
  <pre>{_esc(json.dumps(structure.get('networks') or [], indent=2))}</pre></details>
  <details><summary>Synthesizer</summary>
  <pre>{_esc(json.dumps(structure.get('synthesizer') or dict(), indent=2))}</pre></details>

  <h2>3. Default view points</h2>
  <p class="muted">Uncheck to exclude before export / apply.</p>
  {vp_rows or '<p class="muted">None</p>'}

  <h2>4. Attachments</h2>
  {att_rows or '<p class="muted">None</p>'}

  <p style="margin-top:1.5rem">
    <button type="button" id="dl">Download edited plan.json</button>
  </p>
  <p class="muted">Canonical build input is the plan file. After review, run
    <code>smanp apply-plan</code> on the confirmed plan.</p>

<script type="application/json" id="plan">{plan_json}</script>
<script>
const original = JSON.parse({plan_json_js});
document.getElementById('dl').onclick = () => {{
  const plan = JSON.parse(JSON.stringify(original));
  const vpChecked = new Set([...document.querySelectorAll("input[data-kind=vp]:checked")]
    .map(el => el.getAttribute('data-name')));
  const attChecked = new Set([...document.querySelectorAll("input[data-kind=att]:checked")]
    .map(el => el.getAttribute('data-title')));
  (plan.view_points || []).forEach(v => {{
    v.include_by_default = vpChecked.has(v.name);
  }});
  (plan.attachments || []).forEach(a => {{
    a.include_by_default = attChecked.has(a.title);
  }});
  const blob = new Blob([JSON.stringify(plan, null, 2)], {{type: 'application/json'}});
  const a = document.createElement('a');
  a.href = URL.createObjectURL(blob);
  a.download = (plan.meta && plan.meta.decision_name ? plan.meta.decision_name : 'plan')
    .replace(/\\s+/g, '-') + '-confirmed.json';
  a.click();
}};
</script>
</body>
</html>
"""
