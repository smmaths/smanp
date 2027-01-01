from __future__ import annotations

from smanp.storage.gate import GateError

import argparse
import json
import sys
from pathlib import Path

from smanp.branding import PRODUCT_NAME, PRODUCT_TAGLINE
from smanp.ipc.client import WindowUnreachable, call_open_window, find_open_window
from smanp.library import DecisionAPI
from smanp.reports.cli_path import remember_running_binary


def _api(path: str) -> DecisionAPI:
    api = DecisionAPI()
    api.open(path)
    return api


def _print(obj) -> None:
    print(json.dumps(obj, indent=2))


def _live_or_file(path: str, op: str, **params):
    """Prefer the open smanp-ui window; otherwise read/write the package on disk.

    Per product rules: if a window has the path but does not answer, do not fall
    back to writing the file.
    """
    if find_open_window(path) is not None:
        try:
            return call_open_window(path, {"op": op, **params})
        except WindowUnreachable:
            raise SystemExit(
                "This decision is open in smanp-ui, but the window did not answer. "
                "Close the window or retry; the CLI will not write the file while "
                "the app has it open."
            ) from None
    return None


def cmd_init(args: argparse.Namespace) -> int:
    path = Path(args.path)
    if path.suffix != ".smanp":
        path = path.with_suffix(".smanp")
    if path.exists() and not args.force:
        raise SystemExit(f"Refusing to overwrite {path} (use --force)")
    api = DecisionAPI()
    api.new(args.name or path.stem)
    api.save(path)
    print(f"Created {path}")
    return 0


def cmd_info(args: argparse.Namespace) -> int:
    api = _api(args.path)
    d = api.decision
    out = {
        "name": d.name,
        "path": str(api.path),
        "subnetwork_mode": d.subnetwork_mode,
        "view_points": [vp.to_dict() for vp in d.view_points],
        "clusters": [c.name for c in d.root.clusters],
        "documents": [doc.to_dict() for doc in d.documents],
        "attachments": [a.to_dict() for a in d.attachments],
    }
    if d.migration_notes:
        out["migration_notes"] = list(d.migration_notes)
    _print(out)
    return 0


def cmd_import_sdmod(args: argparse.Namespace) -> int:
    src = Path(args.path)
    if not src.exists():
        raise SystemExit(f"File not found: {src}")
    api = DecisionAPI()
    warnings = api.import_sdmod(src)
    dest = Path(args.out) if args.out else src.with_suffix(".smanp")
    if dest.suffix != ".smanp":
        dest = dest.with_suffix(".smanp")
    if dest.exists() and not args.force:
        raise SystemExit(f"Refusing to overwrite {dest} (use --force)")
    api.save(dest)
    print(f"Imported {src} → {dest}")
    if warnings:
        print(f"{len(warnings)} warning(s):")
        for w in warnings:
            print(f"  - {w}")
    return 0


def cmd_save_as(args: argparse.Namespace) -> int:
    api = _api(args.path)
    dest = Path(args.dest)
    if dest.suffix != ".smanp":
        dest = dest.with_suffix(".smanp")
    if dest.exists() and not args.force:
        raise SystemExit(f"Refusing to overwrite {dest} (use --force)")
    if args.name:
        api.set_name(args.name)
    saved = api.save(dest)
    print(f"Saved {saved}")
    return 0


def cmd_add_view_point(args: argparse.Namespace) -> int:
    api = _api(args.path)
    vp = api.add_view_point(args.name)
    api.save()
    _print(vp.to_dict())
    return 0


def cmd_add_alt(args: argparse.Namespace) -> int:
    api = _api(args.path)
    node = api.add_alternative(args.name, description=args.description or "")
    api.save()
    _print(node.to_dict())
    return 0


def cmd_add_cluster(args: argparse.Namespace) -> int:
    api = _api(args.path)
    cluster = api.add_cluster(args.name, network_id=args.network)
    api.save()
    _print(cluster.to_dict())
    return 0


def cmd_add_node(args: argparse.Namespace) -> int:
    api = _api(args.path)
    node = api.add_node(args.cluster, args.name, network_id=args.network)
    api.save()
    _print(node.to_dict())
    return 0


def cmd_connect(args: argparse.Namespace) -> int:
    api = _api(args.path)
    conn = api.connect(args.source, args.dest, network_id=args.network)
    api.save()
    _print(conn.to_dict())
    return 0


def cmd_set_mode(args: argparse.Namespace) -> int:
    api = _api(args.path)
    if args.output:
        result = api.convert_subnetwork_mode(args.mode)
        target = result.save_new(args.output)
        _print({"path": str(target), "approximations": result.approximations})
        return 0
    if api.has_any_subnetworks() and api.decision.subnetwork_mode != args.mode:
        raise ValueError("Use --output NEW.smanp to convert into a separate model.")
    api.set_subnetwork_mode(args.mode)
    api.save()
    print("ok")
    return 0


def cmd_create_subnet(args: argparse.Namespace) -> int:
    api = _api(args.path)
    net = api.create_subnetwork(
        parent_node_id=args.parent_node,
        connection_id=args.connection,
        name=args.name,
        network_id=args.network,
    )
    api.save()
    _print({"id": net.id, "name": net.name})
    return 0


def cmd_set_subnet_inverted(args: argparse.Namespace) -> int:
    api = _api(args.path)
    inverted = args.inverted if isinstance(args.inverted, bool) else str(args.inverted).lower() in (
        "1",
        "true",
        "yes",
    )
    net = api.set_subnetwork_inverted(
        inverted=inverted,
        parent_node_id=args.parent_node,
        connection_id=args.connection,
    )
    api.save()
    host_inverted = False
    if args.parent_node:
        for n in api.decision.networks.values():
            try:
                _, node = n.find_node(args.parent_node)
                host_inverted = bool(node.is_inverted)
                break
            except KeyError:
                continue
    _print({"id": net.id, "name": net.name, "host_is_inverted": host_inverted})
    return 0


def _parse_bool(value: object) -> bool:
    if isinstance(value, bool):
        return value
    return str(value).lower() in ("1", "true", "yes")


def cmd_set_node_inverted(args: argparse.Namespace) -> int:
    api = _api(args.path)
    node = api.set_node_inverted(
        args.node,
        _parse_bool(args.inverted),
        network_id=args.network,
    )
    api.save()
    _print({"id": node.id, "name": node.name, "is_inverted": node.is_inverted})
    return 0


def cmd_set_node_interpreter(args: argparse.Namespace) -> int:
    api = _api(args.path)
    node = api.set_node_interpreter(
        args.node,
        args.interpreter,
        network_id=args.network,
    )
    api.save()
    _print({"id": node.id, "name": node.name, "interpreter": node.interpreter})
    return 0


def cmd_set_node_combiner(args: argparse.Namespace) -> int:
    api = _api(args.path)
    node = api.set_node_combiner(
        args.node,
        args.kind,
        expr=args.expr or "",
        binding=args.binding,
        invert_mode=args.invert_mode,
        network_id=args.network,
    )
    api.save()
    _print(
        {
            "id": node.id,
            "name": node.name,
            "combiner": node.combiner,
            "combiner_expr": node.combiner_expr,
            "formula_binding": node.formula_binding,
            "formula_invert_mode": node.formula_invert_mode,
        }
    )
    return 0


def cmd_set_network_interpreter(args: argparse.Namespace) -> int:
    api = _api(args.path)
    net = api.set_network_interpreter(args.interpreter, network_id=args.network)
    api.save()
    _print({"id": net.id, "name": net.name, "interpreter": net.interpreter})
    return 0


def cmd_set_method(args: argparse.Namespace) -> int:
    api = _api(args.path)
    api.set_comparison_method(args.comparison, args.method, network_id=args.network)
    api.save()
    print("ok")
    return 0


def _read_payload(args: argparse.Namespace):
    sources = [bool(getattr(args, "payload", None)), bool(getattr(args, "file", None)), bool(getattr(args, "stdin", False))]
    if sum(sources) > 1:
        raise ValueError("Use one of inline JSON, --file or stdin")
    if getattr(args, "file", None):
        return json.loads(Path(args.file).read_text(encoding="utf-8"))
    if getattr(args, "stdin", False) or getattr(args, "payload", None) == "-":
        return json.loads(sys.stdin.read())
    if getattr(args, "payload", None):
        return json.loads(args.payload)
    raise ValueError("Provide a JSON payload")


def cmd_set_judgment(args: argparse.Namespace) -> int:
    from smanp.plugins.markdown_prompt import METHOD, update_scores
    from smanp.plugins.upgrade import revision

    from smanp.plugin import JudgmentConflict

    conflict = None
    payload = _read_payload(args)
    params = dict(comparison=args.comparison, view_point=args.view_point, network=args.network)
    conditional = args.expect_markdown_hash is not None or args.expect_option_revision is not None
    if conditional:
        params.update(scores=payload, expected_hash=args.expect_markdown_hash,
                      expected_revision=args.expect_option_revision)
        live = _live_or_file(args.path, "update-scores", **params)
        if live is not None:
            _print(live)
            return 0
    elif find_open_window(args.path):
        raise ValueError("Close the owning window before an unconditional write")
    original = revision(args.path)
    api = _api(args.path)
    if conditional:
        update_scores(api, **params)
    else:
        net = api.decision.network(args.network)
        active = net.comparison_methods.get(args.comparison,"pairwise")
        plugin = getattr(api.catalog.method(active), "plugin", None)
        if getattr(plugin, "agent_workflow", None):
            prior = net.judgments.get(args.comparison, {}).get(args.view_point)
            edit = getattr(plugin, "edit_input", None)
            if edit is None:
                raise ValueError("Use the declared plugin operations for this method")
            payload = edit(prior, payload)
        elif api.catalog.qualified(active) == METHOD:
            if not isinstance(payload,dict) or set(payload)!={"markdown"}:
                raise ValueError("Supply only markdown or use both score revision checks")
            prior = net.judgments.get(args.comparison,{}).get(args.view_point)
            if isinstance(prior,dict):
                payload = {**prior,**payload}
        try:
            api.set_judgment(args.comparison, args.view_point, payload, network_id=args.network)
        except JudgmentConflict as exc:
            # Structurally valid judgments remain available for consistency analysis.
            conflict = str(exc)

    def guard():
        if revision(args.path)!=original or find_open_window(args.path):
            raise ValueError("Decision changed or opened while preparing the update")
    api.save(before_replace=guard)
    if conflict:
        print(f"Saved for repair. Synthesis blocked. {conflict}", file=sys.stderr)
    print("ok")
    return 0


def cmd_get_judgment(args: argparse.Namespace) -> int:
    from smanp.plugins.markdown_prompt import judgment

    params = dict(comparison=args.comparison, view_point=args.view_point, network=args.network)
    live = _live_or_file(args.path, "get-judgment", **params)
    _print(live if live is not None else judgment(_api(args.path), **params))
    return 0


def cmd_describe(args: argparse.Namespace) -> int:
    api = _api(args.model) if args.model else DecisionAPI()
    capability = args.capability
    kind = "prioritizer"
    try:
        item = api.catalog.method(capability)
        plugin = getattr(item, "plugin", None)
        name = item.label
    except KeyError:
        item = api.catalog.analysis(capability)
        plugin = getattr(item, "plugin", None)
        name = item.name
        kind = "analysis"
    readme = ""
    if plugin is not None:
        package = api.catalog.qualified(capability).split(":", 1)[0] if ":" in api.catalog.qualified(capability) else ""
        files = api.catalog.files(package) if package else {}
        raw = files.get("README.md")
        if raw:
            readme = raw.decode("utf-8")
    payload = {
        "id": capability,
        "kind": kind,
        "name": name,
        "docs": readme,
        "contributor_text_untrusted": True,
    }
    if plugin is not None:
        payload["editor"] = getattr(plugin, "editor", None) or getattr(plugin, "result_view", None)
        elicit = getattr(plugin, "elicitation", None)
        if callable(elicit):
            try:
                payload["survey"] = elicit()
            except TypeError:
                payload["survey"] = None
    if args.model and args.comparison and kind == "prioritizer":
        payload["options"] = api.comparison_options(None, args.comparison)
    _print(payload)
    return 0


def cmd_try(args: argparse.Namespace) -> int:
    api = DecisionAPI()
    method = api.catalog.method(args.capability)
    case = json.loads(Path(args.input).read_text(encoding="utf-8"))
    options = case.get("options") or {key: key for key in (case.get("expected") or {})}
    from smanp.plugin.testing import comparison

    ctx = comparison({key: key for key in options})
    if hasattr(method, "plugin"):
        from smanp.plugin import calculate

        result = calculate(method.plugin, case["payload"], ctx, settings=case.get("settings"), capability_id=method.id)
        _print({"status": result.status, "priorities": dict(result.priorities)})
    else:
        weights = method.local_priority(case["payload"], list(options))
        _print({"status": "ready", "priorities": weights})
    return 0


def cmd_prioritizer_prompt(args: argparse.Namespace) -> int:
    from smanp.plugins.markdown_prompt import prioritizer_prompt

    params = dict(comparison=args.comparison, view_point=args.view_point, network=args.network, all_stale=args.all_stale, selector=args.plugin)
    live = _live_or_file(args.path, "prioritizer-prompt", **params)
    print(live["prompt"] if live is not None else prioritizer_prompt(args.path, **params))
    return 0


def cmd_backfill_from_supermatrix(args: argparse.Namespace) -> int:
    """Recover pairwise (or direct) judgments from a scaled/unscaled supermatrix."""
    import numpy as np

    api = _api(args.path)
    if args.excel:
        from pyanp.general import get_matrix

        sheet: int | str
        try:
            sheet = int(args.sheet)
        except (TypeError, ValueError):
            sheet = args.sheet
        matrix = get_matrix(args.excel, sheet=sheet)
    elif args.csv:
        matrix = np.loadtxt(args.csv, delimiter=",")
    else:
        raise SystemExit("Provide --excel or --csv")

    vps = None
    if args.view_points:
        resolved: list[str] = []
        for token in args.view_points:
            try:
                api.decision.view_point(token)
                resolved.append(token)
            except KeyError:
                vp = api.decision.view_point_by_name(token)
                if vp is None:
                    raise SystemExit(f"Unknown view point: {token}") from None
                resolved.append(vp.id)
        vps = resolved

    result = api.backfill_pairwise_from_supermatrix(
        matrix,
        view_point_ids=vps,
        network_id=args.network,
        method_id=args.method,
    )
    api.save()
    _print(result)
    return 0


def cmd_priority(args: argparse.Namespace) -> int:
    api = _api(args.path)
    result = api.local_priority(
        args.comparison,
        args.view_point,
        network_id=args.network,
        use_saved_priorities=args.use_saved_priorities,
    )
    if api._reused_rows:
        _print(
            {
                "priorities": result,
                "saved_priorities": list(api._reused_rows),
                "provenance": "saved",
            }
        )
    else:
        _print(result)
    return 0


def cmd_list_comparisons(args: argparse.Namespace) -> int:
    api = _api(args.path)
    net = api.decision.network(args.network)
    _print(net.list_comparisons())
    return 0


def cmd_set_context(args: argparse.Namespace) -> int:
    api = _api(args.path)
    text = Path(args.file).read_text(encoding="utf-8") if args.file else args.text
    if text is None:
        raise SystemExit("Provide --text or --file")
    ref = api.set_context_markdown(text)
    api.save()
    _print(ref.to_dict())
    return 0


def cmd_unpack(args: argparse.Namespace) -> int:
    api = _api(args.path)
    if args.document:
        doc = api.decision.document(args.document)
        body = api.decision.document_bodies[doc.id]
        if args.out:
            Path(args.out).write_text(body, encoding="utf-8")
        else:
            print(body)
        return 0
    if args.attachment:
        att = api.decision.attachment(args.attachment)
        data = api.decision.attachment_bytes[att.id]
        out = Path(args.out) if args.out else Path(att.original_filename)
        out.write_bytes(data)
        print(str(out))
        return 0
    raise SystemExit("Provide --document or --attachment")


def cmd_add_attachment(args: argparse.Namespace) -> int:
    api = _api(args.path)
    data = Path(args.file).read_bytes()
    ref = api.add_attachment(
        Path(args.file).name,
        data,
        title=args.title,
        owner=args.owner or "model",
    )
    api.save()
    _print(ref.to_dict())
    return 0


def cmd_methods(args: argparse.Namespace) -> int:
    api = _api(args.path) if args.path else DecisionAPI()
    _print([{"id": m.id, "label": m.label} for m in api.catalog.methods()])
    return 0


def cmd_list_synthesizers(args: argparse.Namespace) -> int:
    api = _api(args.path)
    _print([s.to_dict() for s in api.list_synthesizers()])
    return 0


def cmd_list_analysis_types(args: argparse.Namespace) -> int:
    api = _api(args.path) if args.path else DecisionAPI()

    _print(
        [
            {
                "id": t.id,
                "name": t.name,
                "description": t.description,
                "requires_synthesizer": t.requires_synthesizer,
            }
            for t in api.list_analysis_types()
        ]
    )
    return 0


def cmd_list_analyses(args: argparse.Namespace) -> int:
    api = _api(args.path)
    _print([a.to_dict() for a in api.list_analyses()])
    return 0


def cmd_add_analysis(args: argparse.Namespace) -> int:
    api = _api(args.path)
    options = json.loads(args.options) if args.options else None
    item = api.add_analysis(
        args.type_id,
        args.name,
        synthesizer_id=args.synthesizer,
        options=options,
    )
    api.save()
    _print(item.to_dict())
    return 0


def cmd_update_analysis(args: argparse.Namespace) -> int:
    api = _api(args.path)
    kwargs: dict = {}
    if args.name is not None:
        kwargs["name"] = args.name
    if args.synthesizer is not None:
        kwargs["synthesizer_id"] = args.synthesizer
    if args.options is not None:
        kwargs["options"] = json.loads(args.options)
    item = api.update_analysis(args.analysis, **kwargs)
    api.save()
    _print(item.to_dict())
    return 0


def cmd_remove_analysis(args: argparse.Namespace) -> int:
    api = _api(args.path)
    api.remove_analysis(args.analysis)
    api.save()
    print("ok")
    return 0


def cmd_run_analysis(args: argparse.Namespace) -> int:
    api = _api(args.path)
    _print(api.run_analysis(args.analysis))
    return 0


def cmd_list_reports(args: argparse.Namespace) -> int:
    live = _live_or_file(args.path, "list-reports")
    if live is not None:
        _print(live)
        return 0
    api = _api(args.path)
    rows = []
    for r in api.list_reports():
        st = api.get_report_status(r.id)
        rows.append(
            {
                "id": r.id,
                "name": r.name,
                "status": st.kind,
                "label": st.label,
                "files": [f.name for f in r.files],
                "instructions_changed_at": r.instructions_changed_at,
            }
        )
    _print({"model_changed_at": api.decision.model_changed_at, "reports": rows})
    return 0


def cmd_add_report(args: argparse.Namespace) -> int:
    live = _live_or_file(
        args.path, "add-report", name=args.name, template=args.template
    )
    if live is not None:
        _print(live)
        return 0
    api = _api(args.path)
    item = api.add_report(args.name, template_id=args.template)
    api.save()
    _print(item.to_dict())
    return 0


def cmd_report_instructions(args: argparse.Namespace) -> int:
    live = _live_or_file(args.path, "report-instructions", report=args.report)
    if live is not None:
        print(live.get("text", ""))
        return 0
    api = _api(args.path)
    print(api.report_instructions(args.report))
    return 0


def cmd_set_report_instructions(args: argparse.Namespace) -> int:
    text = Path(args.file).read_text(encoding="utf-8") if args.file else args.text
    if text is None:
        raise SystemExit("Provide --text or --file")
    live = _live_or_file(
        args.path, "set-report-instructions", report=args.report, text=text
    )
    if live is not None:
        print("ok")
        return 0
    api = _api(args.path)
    item = api.get_report(args.report)
    api.set_report_instructions(item.id, text)
    api.save()
    print("ok")
    return 0


def cmd_add_report_attachment(args: argparse.Namespace) -> int:
    live = _live_or_file(
        args.path,
        "add-report-attachment",
        report=args.report,
        name=args.name,
        file=str(Path(args.file).resolve()),
    )
    if live is not None:
        _print(live)
        return 0
    api = _api(args.path)
    item = api.get_report(args.report)
    rf = api.add_report_attachment(item.id, args.name, file_path=args.file)
    api.save()
    _print(rf.to_dict())
    return 0


def cmd_add_synthesizer(args: argparse.Namespace) -> int:
    api = _api(args.path)
    vps = None
    if args.view_points:
        resolved: list[str] = []
        for token in args.view_points:
            try:
                api.decision.view_point(token)
                resolved.append(token)
            except KeyError:
                vp = api.decision.view_point_by_name(token)
                if vp is None:
                    raise SystemExit(f"Unknown view point: {token}") from None
                resolved.append(vp.id)
        vps = resolved
    syn = api.add_synthesizer(
        args.name,
        view_point_ids=vps,
        combine=args.combine,
        limit_method=args.limit_method,
        formula_kind=args.formula_kind,
        formula_expr=args.formula_expr or "",
        formula_binding=args.formula_binding,
        formula_invert_mode=args.formula_invert_mode,
        use_structures=_parse_bool(args.use_structures),
    )
    api.save()
    _print(syn.to_dict())
    return 0


def cmd_update_synthesizer(args: argparse.Namespace) -> int:
    api = _api(args.path)
    kwargs: dict = {}
    if args.name is not None:
        kwargs["name"] = args.name
    if args.combine is not None:
        kwargs["combine"] = args.combine
    if args.limit_method is not None:
        kwargs["limit_method"] = args.limit_method
    if args.formula_kind is not None:
        kwargs["formula_kind"] = args.formula_kind
    if args.formula_expr is not None:
        kwargs["formula_expr"] = args.formula_expr
    if args.formula_binding is not None:
        kwargs["formula_binding"] = args.formula_binding
    if args.formula_invert_mode is not None:
        kwargs["formula_invert_mode"] = args.formula_invert_mode
    if getattr(args, "use_structures", None) is not None:
        kwargs["use_structures"] = _parse_bool(args.use_structures)
    if args.view_points is not None:
        resolved: list[str] = []
        for token in args.view_points:
            try:
                api.decision.view_point(token)
                resolved.append(token)
            except KeyError:
                vp = api.decision.view_point_by_name(token)
                if vp is None:
                    raise SystemExit(f"Unknown view point: {token}") from None
                resolved.append(vp.id)
        kwargs["view_point_ids"] = resolved
    syn = api.update_synthesizer(args.synthesizer, **kwargs)
    api.save()
    _print(syn.to_dict())
    return 0


def cmd_remove_synthesizer(args: argparse.Namespace) -> int:
    api = _api(args.path)
    api.remove_synthesizer(args.synthesizer)
    api.save()
    print("ok")
    return 0


def cmd_synthesize(args: argparse.Namespace) -> int:
    api = _api(args.path)
    _print(api.synthesize(args.synthesizer, use_saved_priorities=args.use_saved_priorities))
    return 0


def cmd_validate_plan(args: argparse.Namespace) -> int:
    from smanp.plans import load_plan, validate_plan

    plan = load_plan(args.plan)
    errors = validate_plan(plan)
    if errors:
        for err in errors:
            print(f"error: {err}", file=sys.stderr)
        return 1
    print("ok")
    return 0


def cmd_render_plan(args: argparse.Namespace) -> int:
    from smanp.plans import load_plan, render_brief_html, validate_plan

    plan = load_plan(args.plan)
    errors = validate_plan(plan)
    if errors:
        for err in errors:
            print(f"error: {err}", file=sys.stderr)
        return 1
    out = Path(args.output)
    out.write_text(render_brief_html(plan), encoding="utf-8")
    print(str(out))
    return 0


def cmd_apply_plan(args: argparse.Namespace) -> int:
    from smanp.plans import apply_plan, load_plan, validate_plan

    plan = load_plan(args.plan)
    errors = validate_plan(plan)
    if errors:
        for err in errors:
            print(f"error: {err}", file=sys.stderr)
        return 1
    api = apply_plan(plan, args.out, force=bool(args.force))
    print(str(api.path))
    return 0


def cmd_list_agent_skills(args: argparse.Namespace) -> int:
    from smanp.agent_skills import list_skills
    from smanp.agent_skills.catalog import skills_as_json

    skills = list_skills(target=args.target)
    if args.json:
        print(skills_as_json(skills))
        return 0
    if not skills:
        print("(none)")
        return 0
    for skill in skills:
        targets = ",".join(skill.get("targets") or [])
        print(
            f"{skill.get('id')}\t{skill.get('version')}\t[{targets}]\t{skill.get('title')}"
        )
        desc = (skill.get("description") or "").strip().replace("\n", " ")
        if desc:
            print(f"  {desc}")
    return 0


def cmd_show_agent_skill(args: argparse.Namespace) -> int:
    from smanp.agent_skills import show_skill

    _print(show_skill(args.skill_id))
    return 0


def cmd_install_agent_skill(args: argparse.Namespace) -> int:
    from smanp.agent_skills import install_skill

    written = install_skill(
        args.skill_id,
        target=args.target,
        user=bool(args.user) or (args.project is None and args.dir is None),
        project=Path(args.project) if args.project else None,
        directory=Path(args.dir) if args.dir else None,
        force=bool(args.force),
    )
    for path in written:
        print(str(path))
    print(
        f"Installed {args.skill_id} for {args.target}. "
        "Ask your agent to follow the skill protocol (plan.yaml → render-plan → confirm → apply-plan)."
    )
    return 0


def cmd_uninstall_agent_skill(args: argparse.Namespace) -> int:
    from smanp.agent_skills import uninstall_skill

    dest = uninstall_skill(
        args.skill_id,
        target=args.target,
        user=bool(args.user) or (args.project is None and args.dir is None),
        project=Path(args.project) if args.project else None,
        directory=Path(args.dir) if args.dir else None,
    )
    print(f"removed {dest}")
    return 0


def cmd_set_survey(args: argparse.Namespace) -> int:
    api = _api(args.path)
    ask = False if args.exclude else True if args.include else None
    entry = api.set_comparison_survey(
        args.comparison,
        prompt=args.prompt,
        instructions=args.instructions,
        help=args.help_text,
        pair_question=args.pair_question,
        pair_mode="" if args.pair_mode == "default" else args.pair_mode,
        reference=args.reference,
        ask=ask,
        network_id=args.network,
    )
    api.save()
    _print({"comparison": args.comparison, "survey": entry})
    return 0


def cmd_export_survey(args: argparse.Namespace) -> int:
    from smanp.survey.html import render_html

    api = _api(args.path)
    intro = Path(args.intro_file).read_text(encoding="utf-8") if args.intro_file else args.intro
    spec = api.build_survey(title=args.title, intro=intro, network_id=args.network)
    html_path = Path(args.html) if args.html else None
    spec_path = Path(args.spec) if args.spec else None
    if html_path is None and spec_path is None:
        html_path = Path(args.path).with_name(f"{Path(args.path).stem}-questionnaire.html")
    written = []
    if html_path is not None:
        html_path.write_text(render_html(spec), encoding="utf-8")
        written.append(str(html_path))
    if spec_path is not None:
        spec_path.write_text(json.dumps(spec, indent=2, ensure_ascii=False), encoding="utf-8")
        written.append(str(spec_path))
    _print(
        {
            "written": written,
            "questions": len(spec["items"]),
            "networks": {n["id"]: sum(i.get("network_id") == n["id"] for i in spec["items"])
                         for n in spec.get("networks", [])},
            "skipped": spec["skipped"],
            "fingerprint": spec["model"]["fingerprint"],
        }
    )
    return 0


def cmd_import_responses(args: argparse.Namespace) -> int:
    from smanp.survey import load_response

    api = _api(args.path)
    results = []
    failures = 0
    for file in args.responses:
        try:
            response = load_response(file)
            result = api.import_survey_response(
                response,
                source=str(file),
                on_conflict=args.on_conflict,
                force=args.force,
                dry_run=args.dry_run,
                network_id=args.network,
            )
            results.append(result.to_dict())
        except Exception as exc:  # noqa: BLE001 - report per file, keep going
            failures += 1
            results.append({"source": str(file), "error": str(exc)})
    if not args.dry_run and any("error" not in r for r in results):
        api.save()
    _print(results)
    return 1 if failures else 0


def cmd_compare_synthesizers(args: argparse.Namespace) -> int:
    api = _api(args.path)
    ids = args.synthesizer or None
    _print(api.compare_synthesizers(ids, mode=args.mode, top_n=args.top))
    return 0


def _scaffold_plugin(dest: Path) -> dict:
    package_name = dest.name.replace("-", "_")
    if not package_name.isascii() or not package_name.isidentifier() or not package_name[0].isalpha():
        raise ValueError("Start the project name with a letter and use letters, digits, underscores or hyphens")
    dest.mkdir(parents=True, exist_ok=False)
    plugin_id = "local." + dest.name.replace("-", "_")
    (dest / "src" / dest.name.replace("-", "_")).mkdir(parents=True)
    package = dest.name.replace("-", "_")
    (dest / "pyproject.toml").write_text(
        "\n".join(
            [
                "[project]",
                f'name = "{dest.name}"',
                'version = "0.1.0"',
                f'[project.entry-points."smanp.prioritizers"]',
                f'score = "{package}.method:Method"',
                "[tool.smanp]",
                f'id = "{plugin_id}"',
                'api = "1.0"',
                "",
            ]
        ),
        encoding="utf-8",
    )
    (dest / "src" / package / "__init__.py").write_text("", encoding="utf-8")
    (dest / "src" / package / "method.py").write_text(
        '"""Return one raw score per option. SMAnp normalizes the weights."""\n\n'
        "from smanp.plugin import Prioritizer, inputs\n\n\n"
        "class Method(Prioritizer):\n"
        '    name = "New method"\n'
        "    payload = inputs.Numbers(above=0)\n"
        '    editor = "ui:MethodEditor"\n\n'
        "    def prioritize(self, payload, ctx):\n"
        "        return dict(payload)\n",
        encoding="utf-8",
    )
    (dest / "src" / package / "ui.py").write_text(
        """from PySide6.QtWidgets import QFormLayout, QLineEdit, QPushButton

from smanp.plugin.ui import Editor


class MethodEditor(Editor):
    def build(self):
        layout = QFormLayout(self)
        self.fields = {}
        for option in self.ctx.options:
            field = QLineEdit(self)
            field.setPlaceholderText("Positive score")
            self.fields[option.id] = field
            layout.addRow(option.name, field)
        save = QPushButton("Apply scores", self)
        save.clicked.connect(self.save)
        layout.addRow(save)

    def load(self, payload):
        for key, field in self.fields.items():
            field.setText(str((payload or {}).get(key, "")))

    def save(self):
        scores = {}
        for key, field in self.fields.items():
            try:
                scores[key] = float(field.text())
            except ValueError:
                field.setFocus()
                field.selectAll()
                return
        self.commit(scores)
""",
        encoding="utf-8",
    )
    (dest / "README.md").write_text(
        f"# {dest.name}\n\n"
        f"Open `src/{package}/method.py`. `Method.prioritize` returns one raw score per option. "
        "The payload is one number per option ID. SMAnp normalizes the weights.\n\n"
        f"The editor is `src/{package}/ui.py`. A worked input is `cases.json`.\n",
        encoding="utf-8",
    )
    (dest / "cases.json").write_text(
        '{\n  "worked": {"payload": {"a": 1, "b": 2}, "expected": {"a": 0.3333333333333333, "b": 0.6666666666666666}}\n}\n',
        encoding="utf-8",
    )
    return {"project": str(dest), "id": plugin_id}


def _scaffold_analysis(dest: Path, *, ui: bool = False) -> dict:
    package_name = dest.name.replace("-", "_")
    if not package_name.isascii() or not package_name.isidentifier() or not package_name[0].isalpha():
        raise ValueError("Start the project name with a letter and use letters, digits, underscores or hyphens")
    dest.mkdir(parents=True, exist_ok=False)
    plugin_id = "local." + dest.name.replace("-", "_")
    package = dest.name.replace("-", "_")
    (dest / "src" / package).mkdir(parents=True)
    (dest / "pyproject.toml").write_text(
        "\n".join(
            [
                "[project]",
                f'name = "{dest.name}"',
                'version = "0.1.0"',
                '[project.entry-points."smanp.analyses"]',
                f'summary = "{package}.analysis:Summary"',
                "[tool.smanp]",
                f'id = "{plugin_id}"',
                'api = "1.0"',
                "",
            ]
        ),
        encoding="utf-8",
    )
    (dest / "src" / package / "__init__.py").write_text("", encoding="utf-8")
    view_declaration = '    result_view = "ui:SummaryView"\n' if ui else ""
    (dest / "src" / package / "analysis.py").write_text(
        '"""Return the current alternative scores. SMAnp never stores this result."""\n\n'
        "from smanp.plugin import Analysis\n\n\n"
        "class Summary(Analysis):\n"
        '    name = "Score summary"\n'
        f"{view_declaration}"
        "    requires_synthesizer = True\n\n"
        "    def run(self, ctx, options):\n"
        "        return {\"scores\": ctx.synthesize().get(\"scores\") or {}}\n",
        encoding="utf-8",
    )
    if ui:
        (dest / "src" / package / "ui.py").write_text(
            "from PySide6.QtWidgets import QLabel, QVBoxLayout\n\n"
            "from smanp.plugin.ui import ResultView\n\n\n"
            "class SummaryView(ResultView):\n"
            "    def show_result(self, result, expanded):\n"
            "        layout = self.layout() or QVBoxLayout(self)\n"
            "        layout.addWidget(QLabel(str((result or {}).get(\"scores\"))))\n",
            encoding="utf-8",
        )
    (dest / "README.md").write_text(
        f"# {dest.name}\n\nOpen `src/{package}/analysis.py`. `Summary.run` reads the session and returns scores.\n",
        encoding="utf-8",
    )
    return {"project": str(dest), "id": plugin_id}


def _plugin_guide(topic=None) -> dict:
    guides = {
        "prioritizer": [
            "Run smanp plugin new --prioritizer ratings. Edit src/ratings/method.py.",
            "Map every ctx.option_ids entry to a nonnegative raw score with a positive total.",
            "Check cases.json with smanp.plugin.calculate(method, payload, comparison). Test ties and invalid inputs.",
            "Editor.load displays saved data. Call self.commit only after a user action.",
        ],
        "analysis": [
            "Run smanp plugin new --analysis summary. Edit src/summary/analysis.py.",
            "The starter requires a synthesizer. The host supplies a session with ctx.synthesize().",
            "For a local analysis remove requires_synthesizer and use AnalysisContext with a comparison and priority result. Test via smanp.plugin.run_analysis.",
            "Return JSON values. Keep the model unchanged. See the optional Leave-One-Out plugin for scenario isolation.",
        ],
    }
    return {
        "topic": topic or "overview",
        "steps": guides.get(topic, ["Try smanp plugin guide prioritizer or smanp plugin guide analysis."]),
        "verification": ["smanp plugin check --static PROJECT", "smanp plugin build PROJECT", "smanp plugin check --static ARCHIVE"],
        "layout": "src/<package>/method.py or analysis.py, ui.py beside it, README points to the calculation",
        "rules": [
            "Keep Qt out of prioritize() and run().",
            "Use relative imports inside the package.",
            "SMAnp normalizes prioritizer output.",
            "Static check never imports project code.",
            "Copy a shipped example with smanp plugin examples --copy inverse_cost dest.",
        ],
    }


def _example_root() -> Path:
    from smanp.resources import RESOURCES_DIR

    return RESOURCES_DIR / "examples"


def _plugin_examples(name=None, dest=None) -> dict:
    root = _example_root()
    names = sorted(path.name for path in root.iterdir() if (path / "pyproject.toml").is_file())
    if not name:
        return {"examples": names, "optional_plugins": "https://github.com/smmaths/smanp/tree/main/plugins/optional"}
    source = root / name
    if name not in names:
        raise ValueError(f"Unknown bundled example {name}. Find optional projects at https://github.com/smmaths/smanp/tree/main/plugins/optional")
    if dest:
        import shutil

        # Installed examples may live in a read-only application directory.
        # Copy content and let the user's umask set permissions on new files.
        target = Path(dest)
        if target.resolve().is_relative_to(source.resolve()):
            raise ValueError("Copy the example outside its source directory")
        target.mkdir(parents=True, exist_ok=False)
        for path in source.rglob("*"):
            relative = path.relative_to(source)
            if "__pycache__" in relative.parts or path.suffix in (".pyc", ".smanpplugin"):
                continue
            if path.is_file():
                output = target / relative
                output.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(path, output)
        return {"copied": name, "dest": dest}
    return {"example": name, "path": str(source)}


def _operation_data(args):
    def unique(pairs):
        if len(dict(pairs)) != len(pairs):
            raise ValueError("Duplicate JSON keys")
        return dict(pairs)

    if args.file:
        raw = Path(args.file).read_text(encoding="utf-8")
    elif args.stdin or args.payload == "-":
        raw = sys.stdin.read()
    elif args.payload is not None:
        raw = args.payload
    else:
        return None
    value = json.loads(raw, object_pairs_hook=unique)
    if value is None:
        raise ValueError("Omit input for reads, or supply JSON data")
    return value


def _plugin_operation(args):
    from smanp.plugins.operations import dispatch
    from smanp.plugins.upgrade import revision

    params = dict(action=args.action, selector=args.plugin)
    if args.action == "invoke":
        params.update(name=args.operation, comparison=args.comparison, view_point=args.view_point,
                      network=args.network, expected=args.expect_revision, data=_operation_data(args))
    try:
        live = _live_or_file(args.path, "plugin-operation", **params)
    except SystemExit as exc:
        raise GateError("plugin_window_unreachable", str(exc), model=args.path) from exc
    if live is not None:
        return live
    original = revision(args.path)
    api = _api(args.path)
    result = dispatch(api, **params)
    if result.get("updated"):
        def guard():
            if revision(args.path) != original or find_open_window(args.path):
                raise ValueError("Decision changed or opened during the operation. Read again.")
        api.save(before_replace=guard)
        result.update(saved=True, via="file")
    return result


def cmd_plugin(args: argparse.Namespace) -> int:
    from smanp.plugins.store import PluginStore, StoreError
    from smanp.storage.review import PRIVACY, export_review, trust_digest

    store = PluginStore()
    try:
        if args.action in ("invoke", "operations"):
            _print(_plugin_operation(args))
        elif args.action == "review":
            folder = export_review(args.model, args.out)
            print(PRIVACY, file=sys.stderr)
            _print({"folder": str(folder), "prompt": str(folder / "REVIEW.txt")})
        elif args.action == "trust":
            trust_digest(args.model, args.digest)
            _print({"model": args.model, "approved": args.digest})
        elif args.action == "list":
            _print(store.discovery(args.model))
        elif args.action == "inspect":
            _print(store.inspect(args.target))
        elif args.action == "install":
            _print(store.install(args.target, digest=args.digest))
        elif args.action == "export":
            plugin_id, version = (
                args.target.split("@", 1) if "@" in args.target else (args.target, None)
            )
            path = store.export(plugin_id, args.out, version=version)
            _print({"exported": str(path)})
        elif args.action == "disable":
            plugin_id, version = (
                args.target.split("@", 1) if "@" in args.target else (args.target, None)
            )
            _print(store.disable(plugin_id, version=version))
        elif args.action == "enable":
            plugin_id, version = (
                args.target.split("@", 1) if "@" in args.target else (args.target, None)
            )
            _print(store.enable(plugin_id, version=version))
        elif args.action == "remove":
            plugin_id, version = (
                args.target.split("@", 1) if "@" in args.target else (args.target, None)
            )
            store.remove(plugin_id, version=version)
            _print({"removed": args.target})
        elif args.action == "link":
            _print(store.link(args.target, digest=args.digest))
        elif args.action == "reload":
            _print(store.reload(args.target, digest=args.digest))
        elif args.action == "unlink":
            _print(store.unlink(args.target))
        elif args.action == "build":
            from smanp.plugins.build import build_plugin

            archive = build_plugin(args.target, args.out)
            _print(store.inspect(archive))
        elif args.action == "check":
            from smanp.plugins.check import check_target

            _print(check_target(args.target, static=bool(getattr(args, "static", True))))
        elif args.action == "new":
            dest = Path(args.name)
            if getattr(args, "analysis", False):
                _print(_scaffold_analysis(dest, ui=bool(getattr(args, "analysis_ui", False))))
            else:
                _print(_scaffold_plugin(dest))
        elif args.action == "guide":
            _print(_plugin_guide(getattr(args, "topic", None)))
        elif args.action == "examples":
            _print(_plugin_examples(getattr(args, "copy", None), getattr(args, "dest", None)))
        elif args.action == "preview":
            from smanp.plugins.build import build_plugin

            archive = build_plugin(args.target)
            info = store.inspect(archive)
            info["preview"] = "Built a disposable archive. Dynamic editor screenshots need a desktop session."
            _print(info)
        elif args.action == "upgrade":
            from smanp.ipc.client import find_open_window
            from smanp.plugins.upgrade import apply_upgrade, preview_upgrade

            if args.apply and find_open_window(args.path) is not None:
                raise StoreError("Refuse in-place upgrade while a window owns the file")
            if args.apply or args.out:
                _print(
                    apply_upgrade(
                        args.path,
                        args.plugin,
                        args.to,
                        digest=args.digest,
                        out=args.out,
                        expected_revision=args.expect_revision,
                        acknowledge=args.acknowledge_unavailable,
                    )
                )
            else:
                _print(preview_upgrade(args.path, args.plugin, args.to, digest=args.digest))
        else:
            raise StoreError(f"Unknown plugin action: {args.action}")
    except GateError:
        raise
    except (ValueError, OSError, StoreError, RuntimeError, LookupError) as exc:
        raise GateError(
            "plugin_" + args.action + "_failed",
            str(exc),
            model=getattr(args, "model", None) or getattr(args, "path", None),
            plugin=getattr(args, "plugin", None),
            operation=getattr(args, "operation", None),
        ) from exc
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="smanp",
        description=f"{PRODUCT_NAME} — {PRODUCT_TAGLINE} CLI",
    )
    sub = p.add_subparsers(dest="cmd", required=True)

    plugin = sub.add_parser("plugin", help="Discover, install and review plugin releases")
    actions = plugin.add_subparsers(dest="action", required=True)
    for action in ("operations", "invoke"):
        command = actions.add_parser(action, help="List or invoke declared prioritizer operations")
        command.add_argument("path")
        command.add_argument("plugin", help="Package ID or qualified prioritizer ID")
        command.set_defaults(func=cmd_plugin)
        if action == "invoke":
            command.add_argument("operation")
            command.add_argument("--comparison", required=True)
            command.add_argument("--view-point", required=True)
            command.add_argument("--network")
            command.add_argument("--expect-revision")
            source = command.add_mutually_exclusive_group()
            source.add_argument("--json", dest="payload")
            source.add_argument("--file")
            source.add_argument("--stdin", action="store_true")
    review = actions.add_parser("review", help="Export private model data and source without running it")
    review.add_argument("model")
    review.add_argument("--out", required=True, help="New local review directory")
    review.set_defaults(func=cmd_plugin)
    trust = actions.add_parser("trust", help="Approve one exact digest only on explicit user direction after review")
    trust.add_argument("digest")
    trust.add_argument("--model", required=True)
    trust.set_defaults(func=cmd_plugin)
    listing = actions.add_parser("list", help="Show installed releases and optional decision requirements")
    listing.add_argument("--model", help="Inspect this decision without opening it")
    listing.set_defaults(func=cmd_plugin)
    inspect = actions.add_parser("inspect", help="Read archive, project or installed metadata without running code")
    inspect.add_argument("target")
    inspect.set_defaults(func=cmd_plugin)
    install = actions.add_parser("install", help="Install one archive after confirming its exact digest")
    install.add_argument("target")
    install.add_argument("--digest", required=True, help="Exact sha256 digest from inspect")
    install.set_defaults(func=cmd_plugin)
    export = actions.add_parser("export", help="Copy a redistributable installed archive")
    export.add_argument("target")
    export.add_argument("--out", required=True)
    export.set_defaults(func=cmd_plugin)
    disable = actions.add_parser("disable", help="Hide an installed release from new resolution")
    disable.add_argument("target")
    disable.set_defaults(func=cmd_plugin)
    enable = actions.add_parser("enable")
    enable.add_argument("target")
    enable.set_defaults(func=cmd_plugin)
    remove = actions.add_parser("remove", help="Remove an installed release. Embedded copies remain in decisions")
    remove.add_argument("target")
    remove.set_defaults(func=cmd_plugin)
    link = actions.add_parser("link", help="Snapshot a development project after confirming its digest")
    link.add_argument("target")
    link.add_argument("--digest", required=True)
    link.set_defaults(func=cmd_plugin)
    reload = actions.add_parser("reload", help="Replace a development snapshot with a newly inspected digest")
    reload.add_argument("target")
    reload.add_argument("--digest", required=True)
    reload.set_defaults(func=cmd_plugin)
    unlink = actions.add_parser("unlink", help="Keep the current snapshot and stop following the project folder")
    unlink.add_argument("target")
    unlink.set_defaults(func=cmd_plugin)
    build = actions.add_parser("build", help="Build a deterministic archive from a src-layout project")
    build.add_argument("target", nargs="?", default=".")
    build.add_argument("--out")
    build.set_defaults(func=cmd_plugin)
    check = actions.add_parser("check", help="Inspect a project or archive without running plugin code")
    check.add_argument("target", nargs="?", default=".")
    check.add_argument("--static", action="store_true", default=True)
    check.set_defaults(func=cmd_plugin)
    new = actions.add_parser("new", help="Create a starter prioritizer or analysis project")
    new.add_argument("name")
    new.add_argument("--prioritizer", action="store_true", default=True)
    new.add_argument("--analysis", action="store_true")
    new.add_argument("--analysis-ui", action="store_true")
    new.set_defaults(func=cmd_plugin)
    guide = actions.add_parser("guide", help="Show installed plugin authoring guidance")
    guide.add_argument("topic", nargs="?")
    guide.set_defaults(func=cmd_plugin)
    examples = actions.add_parser("examples", help="List or copy shipped example plugins")
    examples.add_argument("--copy")
    examples.add_argument("dest", nargs="?")
    examples.set_defaults(func=cmd_plugin)
    preview = actions.add_parser("preview", help="Build a disposable archive from a source project")
    preview.add_argument("target", nargs="?", default=".")
    preview.set_defaults(func=cmd_plugin)
    upgrade = actions.add_parser("upgrade", help="Preview or apply an explicit plugin upgrade")
    upgrade.add_argument("path")
    upgrade.add_argument("plugin")
    upgrade.add_argument("--to", required=True)
    upgrade.add_argument("--digest")
    upgrade.add_argument("--expect-revision")
    upgrade.add_argument("--acknowledge-unavailable", action="store_true")
    upgrade.add_argument("--apply", action="store_true")
    upgrade.add_argument("--out")
    upgrade.set_defaults(func=cmd_plugin)

    init = sub.add_parser("init", help="Create a new .smanp package")
    init.add_argument("path")
    init.add_argument("--name")
    init.add_argument("--force", action="store_true")
    init.set_defaults(func=cmd_init)

    info = sub.add_parser("info")
    info.add_argument("path")
    info.set_defaults(func=cmd_info)

    isd = sub.add_parser(
        "import-sdmod",
        help="Import a SuperDecisions .sdmod into a new .smanp package",
    )
    isd.add_argument("path", help="Path to .sdmod file")
    isd.add_argument(
        "--out",
        help="Destination .smanp path (default: same stem as the .sdmod)",
    )
    isd.add_argument("--force", action="store_true")
    isd.set_defaults(func=cmd_import_sdmod)

    save_as = sub.add_parser(
        "save-as",
        help="Copy the open package to a new .smanp path (optionally rename)",
    )
    save_as.add_argument("path")
    save_as.add_argument("dest")
    save_as.add_argument("--name", help="Optional new decision name")
    save_as.add_argument("--force", action="store_true")
    save_as.set_defaults(func=cmd_save_as)

    avp = sub.add_parser("add-view-point")
    avp.add_argument("path")
    avp.add_argument("name")
    avp.set_defaults(func=cmd_add_view_point)

    aalt = sub.add_parser("add-alt")
    aalt.add_argument("path")
    aalt.add_argument("name")
    aalt.add_argument("--description", default="")
    aalt.set_defaults(func=cmd_add_alt)

    acl = sub.add_parser("add-cluster")
    acl.add_argument("path")
    acl.add_argument("name")
    acl.add_argument("--network")
    acl.set_defaults(func=cmd_add_cluster)

    an = sub.add_parser("add-node")
    an.add_argument("path")
    an.add_argument("cluster")
    an.add_argument("name")
    an.add_argument("--network")
    an.set_defaults(func=cmd_add_node)

    conn = sub.add_parser("connect")
    conn.add_argument("path")
    conn.add_argument("source")
    conn.add_argument("dest")
    conn.add_argument("--network")
    conn.set_defaults(func=cmd_connect)

    mode = sub.add_parser("set-mode")
    mode.add_argument("path")
    mode.add_argument("mode", choices=["v1", "v2"])
    mode.add_argument("--output", help="Create a converted copy at a new path")
    mode.set_defaults(func=cmd_set_mode)

    sn = sub.add_parser("create-subnet")
    sn.add_argument("path")
    sn.add_argument("--parent-node")
    sn.add_argument("--connection")
    sn.add_argument("--name")
    sn.add_argument("--network")
    sn.set_defaults(func=cmd_create_subnet)

    inv = sub.add_parser("set-subnet-inverted")
    inv.add_argument("path")
    inv.add_argument(
        "inverted",
        choices=["true", "false"],
        help="Whether the host node is inverted (legacy alias for set-node-inverted)",
    )
    inv.add_argument("--parent-node")
    inv.add_argument("--connection")
    inv.set_defaults(func=cmd_set_subnet_inverted)

    ninv = sub.add_parser("set-node-inverted")
    ninv.add_argument("path")
    ninv.add_argument("node", help="Node id")
    ninv.add_argument("inverted", choices=["true", "false"])
    ninv.add_argument("--network")
    ninv.set_defaults(func=cmd_set_node_inverted)

    nint = sub.add_parser("set-node-interpreter")
    nint.add_argument("path")
    nint.add_argument("node", help="Node id")
    nint.add_argument("interpreter", help="Python expression or def interpret(x): block")
    nint.add_argument("--network")
    nint.set_defaults(func=cmd_set_node_interpreter)

    ncomb = sub.add_parser("set-node-combiner")
    ncomb.add_argument("path")
    ncomb.add_argument("node", help="Node id")
    ncomb.add_argument("kind", choices=["trivial", "multiplicative", "custom"])
    ncomb.add_argument("--expr", default="", help="Custom combiner expression or def combine(...)")
    ncomb.add_argument("--binding", choices=["multiply", "power", "raw"])
    ncomb.add_argument("--invert-mode", choices=["normal", "probabilistic"])
    ncomb.add_argument("--network")
    ncomb.set_defaults(func=cmd_set_node_combiner)

    neti = sub.add_parser("set-network-interpreter")
    neti.add_argument("path")
    neti.add_argument("interpreter", help="Python expression or def interpret(x): block")
    neti.add_argument("--network")
    neti.set_defaults(func=cmd_set_network_interpreter)

    sm = sub.add_parser("set-method")
    sm.add_argument("path")
    sm.add_argument("comparison")
    sm.add_argument("method")
    sm.add_argument("--network")
    sm.set_defaults(func=cmd_set_method)

    sj = sub.add_parser("set-judgment")
    sj.add_argument("path")
    sj.add_argument("comparison")
    sj.add_argument("view_point")
    sj.add_argument("payload", nargs="?", help="JSON payload")
    sj.add_argument("--file")
    sj.add_argument("--stdin", action="store_true")
    sj.add_argument("--network")
    sj.add_argument("--expect-option-revision")
    sj.add_argument("--expect-markdown-hash", dest="expect_markdown_hash")
    sj.set_defaults(func=cmd_set_judgment)

    bf = sub.add_parser(
        "backfill-from-supermatrix",
        help="Back-fill pairwise judgments from local priorities in a supermatrix",
    )
    bf.add_argument("path")
    bf.add_argument("--excel", help="Excel workbook with an n×n matrix sheet")
    bf.add_argument("--sheet", default=1, help="Sheet name or 0-based index (default: 1)")
    bf.add_argument("--csv", help="CSV file with an n×n numeric matrix")
    bf.add_argument(
        "--view-points",
        nargs="*",
        dest="view_points",
        help="Restrict to these view point ids/names (default: all)",
    )
    bf.add_argument(
        "--method",
        default="pairwise",
        choices=["pairwise", "direct"],
        help="Store ratio pairwise payloads, or direct local priorities",
    )
    bf.add_argument("--network")
    bf.set_defaults(func=cmd_backfill_from_supermatrix)

    pr = sub.add_parser("priority")
    pr.add_argument("path")
    pr.add_argument("comparison")
    pr.add_argument("--view-point")
    pr.add_argument("--network")
    pr.add_argument(
        "--use-saved-priorities",
        action="store_true",
        help="Reuse matching saved priorities when the plugin cannot run",
    )
    pr.set_defaults(func=cmd_priority)

    lc = sub.add_parser("list-comparisons")
    lc.add_argument("path")
    lc.add_argument("--network")
    lc.set_defaults(func=cmd_list_comparisons)

    sc = sub.add_parser("set-context")
    sc.add_argument("path")
    sc.add_argument("--text")
    sc.add_argument("--file")
    sc.set_defaults(func=cmd_set_context)

    un = sub.add_parser("unpack")
    un.add_argument("path")
    un.add_argument("--document")
    un.add_argument("--attachment")
    un.add_argument("--out")
    un.set_defaults(func=cmd_unpack)

    aa = sub.add_parser("add-attachment")
    aa.add_argument("path")
    aa.add_argument("file")
    aa.add_argument("--title")
    aa.add_argument("--owner", default="model")
    aa.set_defaults(func=cmd_add_attachment)

    ss = sub.add_parser(
        "set-survey",
        help="Override questionnaire wording or inclusion for one comparison",
    )
    ss.add_argument("path")
    ss.add_argument("comparison", help="Comparison key from list-comparisons")
    ss.add_argument(
        "--prompt",
        help="Question text; may use {source}, {dest}, {model}. Empty string clears.",
    )
    ss.add_argument("--instructions", help="How-to text under the question. Empty clears.")
    ss.add_argument("--help-text", dest="help_text", help="Context shown above the question. Empty clears.")
    ss.add_argument(
        "--pair-question",
        dest="pair_question",
        help="Per-pair question for pairwise comparisons. Empty clears.",
    )
    ss.add_argument(
        "--pair-mode",
        dest="pair_mode",
        choices=["full", "spanning_first", "default"],
        help=(
            "Pairwise comparisons: show every pair, or start with a spanning set. "
            "'default' clears the override (spanning_first when there are more than 4 options)"
        ),
    )
    ss.add_argument(
        "--reference",
        help="Default reference option (name or id) for a spanning set. Empty string clears.",
    )
    grp = ss.add_mutually_exclusive_group()
    grp.add_argument("--exclude", action="store_true", help="Leave out of the questionnaire")
    grp.add_argument("--include", action="store_true", help="Put back into the questionnaire")
    ss.add_argument("--network")
    ss.set_defaults(func=cmd_set_survey)

    es = sub.add_parser(
        "export-survey",
        help="Write an offline HTML questionnaire (and/or JSON spec) for participants",
    )
    es.add_argument("path")
    es.add_argument("--html", help="Output .html (default: <model>-questionnaire.html)")
    es.add_argument("--spec", help="Also/instead write the renderer-neutral survey JSON")
    es.add_argument("--title")
    es.add_argument("--intro", help="Intro text shown on the first page")
    es.add_argument("--intro-file", dest="intro_file", help="Read intro text from a file")
    es.add_argument("--network")
    es.set_defaults(func=cmd_export_survey)

    ir = sub.add_parser(
        "import-responses",
        help="Import participant response files as viewpoints",
    )
    ir.add_argument("path")
    ir.add_argument("responses", nargs="+", help="Response .json files from the questionnaire")
    ir.add_argument(
        "--on-conflict",
        dest="on_conflict",
        default="error",
        choices=["error", "rename", "replace"],
        help="When a viewpoint with the participant's name exists (default: error)",
    )
    ir.add_argument(
        "--force",
        action="store_true",
        help="Import even if the model changed since the questionnaire was exported",
    )
    ir.add_argument("--dry-run", dest="dry_run", action="store_true")
    ir.add_argument("--network")
    ir.set_defaults(func=cmd_import_responses)

    methods = sub.add_parser("methods")
    methods.add_argument("path", nargs="?")
    methods.set_defaults(func=cmd_methods)

    describe = sub.add_parser("describe", help="Describe a prioritizer or analysis")
    describe.add_argument("capability")
    describe.add_argument("--model")
    describe.add_argument("--comparison")
    describe.set_defaults(func=cmd_describe)

    gj = sub.add_parser("get-judgment")
    gj.add_argument("path")
    gj.add_argument("comparison")
    gj.add_argument("--view-point", dest="view_point", required=True)
    gj.add_argument("--network")
    gj.set_defaults(func=cmd_get_judgment)

    prompt = sub.add_parser("prioritizer-prompt", help="Write a prioritizer update prompt")
    prompt.add_argument("path")
    prompt.add_argument("--network")
    prompt.add_argument("--plugin", help="Qualified prioritizer ID, defaults to AI Markdown")
    prompt.add_argument("--comparison")
    prompt.add_argument("--view-point", dest="view_point")
    prompt.add_argument("--all-out-of-date", dest="all_stale", action="store_true")
    prompt.set_defaults(func=cmd_prioritizer_prompt)

    try_cmd = sub.add_parser("try", help="Run one prioritizer calculation without a decision")
    try_cmd.add_argument("capability")
    try_cmd.add_argument("--input", required=True)
    try_cmd.set_defaults(func=cmd_try)

    ls = sub.add_parser("list-synthesizers")
    ls.add_argument("path")
    ls.set_defaults(func=cmd_list_synthesizers)

    asyn = sub.add_parser("add-synthesizer")
    asyn.add_argument("path")
    asyn.add_argument("name")
    asyn.add_argument("--view-points", nargs="*", dest="view_points")
    asyn.add_argument(
        "--combine",
        default="average_then_limit",
        choices=["average_then_limit", "limit_then_average"],
    )
    asyn.add_argument(
        "--limit-method",
        default="calculus",
        choices=["calculus", "hierarchy", "limit_sinks", "new_hierarchy"],
    )
    asyn.add_argument(
        "--formula-kind",
        default="none",
        choices=["none", "additive", "multiplicative", "custom"],
    )
    asyn.add_argument("--formula-expr", default="", help="Custom formula using host node names")
    asyn.add_argument(
        "--formula-binding",
        default="multiply",
        choices=["multiply", "power", "raw"],
        help="How host weights bind into custom expressions (additive=multiply, multiplicative=power)",
    )
    asyn.add_argument(
        "--formula-invert-mode",
        default="normal",
        choices=["normal", "probabilistic"],
        help="How inverted host subnets transform scores before weighting",
    )
    asyn.add_argument(
        "--use-structures",
        default="true",
        choices=["true", "false"],
        help="Whether interpreters and combiners affect this synthesizer",
    )
    asyn.set_defaults(func=cmd_add_synthesizer)

    usyn = sub.add_parser("update-synthesizer")
    usyn.add_argument("path")
    usyn.add_argument("synthesizer", help="Synthesizer id or name")
    usyn.add_argument("--name")
    usyn.add_argument("--view-points", nargs="*", dest="view_points")
    usyn.add_argument(
        "--combine",
        choices=["average_then_limit", "limit_then_average"],
    )
    usyn.add_argument(
        "--limit-method",
        choices=["calculus", "hierarchy", "limit_sinks", "new_hierarchy"],
    )
    usyn.add_argument(
        "--formula-kind",
        choices=["none", "additive", "multiplicative", "custom"],
    )
    usyn.add_argument("--formula-expr", help="Custom formula using host node names")
    usyn.add_argument(
        "--formula-binding",
        choices=["multiply", "power", "raw"],
        help="How host weights bind into custom expressions",
    )
    usyn.add_argument(
        "--formula-invert-mode",
        choices=["normal", "probabilistic"],
        help="How inverted host subnets transform scores before weighting",
    )
    usyn.add_argument(
        "--use-structures",
        choices=["true", "false"],
        help="Whether interpreters and combiners affect this synthesizer",
    )
    usyn.set_defaults(func=cmd_update_synthesizer)

    rsyn = sub.add_parser("remove-synthesizer")
    rsyn.add_argument("path")
    rsyn.add_argument("synthesizer", help="Synthesizer id or name")
    rsyn.set_defaults(func=cmd_remove_synthesizer)

    syn = sub.add_parser("synthesize")
    syn.add_argument("path")
    syn.add_argument(
        "--synthesizer",
        help="Synthesizer id or name (default: Standard)",
    )
    syn.add_argument(
        "--use-saved-priorities",
        action="store_true",
        help="Reuse matching saved priorities when a plugin cannot run",
    )
    syn.set_defaults(func=cmd_synthesize)

    cmp_ = sub.add_parser("compare-synthesizers")
    cmp_.add_argument("path")
    cmp_.add_argument(
        "--synthesizer",
        action="append",
        help="Synthesizer id or name (repeatable; default: all)",
    )
    cmp_.add_argument(
        "--mode",
        default="scores",
        choices=["scores", "ranks", "top"],
    )
    cmp_.add_argument("--top", type=int, default=3)
    cmp_.set_defaults(func=cmd_compare_synthesizers)

    lat = sub.add_parser("list-analysis-types")
    lat.add_argument("path", nargs="?")
    lat.set_defaults(func=cmd_list_analysis_types)

    la = sub.add_parser("list-analyses")
    la.add_argument("path")
    la.set_defaults(func=cmd_list_analyses)

    aan = sub.add_parser("add-analysis")
    aan.add_argument("path")
    aan.add_argument("type_id")
    aan.add_argument("--name")
    aan.add_argument("--synthesizer", help="Synthesizer id or name")
    aan.add_argument("--options", help="JSON options object")
    aan.set_defaults(func=cmd_add_analysis)

    ua = sub.add_parser("update-analysis")
    ua.add_argument("path")
    ua.add_argument("analysis", help="Analysis id")
    ua.add_argument("--name")
    ua.add_argument("--synthesizer", help="Synthesizer id or name")
    ua.add_argument("--options", help="JSON options object")
    ua.set_defaults(func=cmd_update_analysis)

    ra = sub.add_parser("remove-analysis")
    ra.add_argument("path")
    ra.add_argument("analysis", help="Analysis id")
    ra.set_defaults(func=cmd_remove_analysis)

    runa = sub.add_parser("run-analysis")
    runa.add_argument("path")
    runa.add_argument("analysis", help="Analysis id")
    runa.set_defaults(func=cmd_run_analysis)

    lr = sub.add_parser("list-reports")
    lr.add_argument("path")
    lr.set_defaults(func=cmd_list_reports)

    ar = sub.add_parser("add-report", help="Create a report (optional template id)")
    ar.add_argument("path")
    ar.add_argument("name")
    ar.add_argument("--template", help="Template id (system:… or user:…)")
    ar.set_defaults(func=cmd_add_report)

    ri = sub.add_parser("report-instructions", help="Print a report's instruction markdown")
    ri.add_argument("path")
    ri.add_argument("--report", required=True, help="Report id or name")
    ri.set_defaults(func=cmd_report_instructions)

    sri = sub.add_parser("set-report-instructions", help="Replace a report's instructions")
    sri.add_argument("path")
    sri.add_argument("--report", required=True, help="Report id or name")
    sri.add_argument("--text", help="Instruction markdown")
    sri.add_argument("--file", help="Read instructions from a file")
    sri.set_defaults(func=cmd_set_report_instructions)

    ara = sub.add_parser(
        "add-report-attachment",
        help="Attach a generated file to a report (stamps generation time)",
    )
    ara.add_argument("path")
    ara.add_argument("--report", required=True, help="Report id or name")
    ara.add_argument("--name", required=True, help="Stable attachment name")
    ara.add_argument("--file", required=True, help="Path to the finished file")
    ara.set_defaults(func=cmd_add_report_attachment)

    vp = sub.add_parser("validate-plan", help="Validate a design plan.yaml against the schema")
    vp.add_argument("plan")
    vp.set_defaults(func=cmd_validate_plan)

    rp = sub.add_parser("render-plan", help="Render a design plan to an HTML review brief")
    rp.add_argument("plan")
    rp.add_argument("-o", "--output", required=True, help="Output .html path")
    rp.set_defaults(func=cmd_render_plan)

    ap = sub.add_parser(
        "apply-plan",
        help="Create a .smanp package from a confirmed design plan (no judgment values)",
    )
    ap.add_argument("plan")
    ap.add_argument("out")
    ap.add_argument("--force", action="store_true")
    ap.set_defaults(func=cmd_apply_plan)

    las = sub.add_parser("list-agent-skills", help="List installable agent skills")
    las.add_argument("--target", help="Filter by target (cursor, claude, chatgpt, generic)")
    las.add_argument("--json", action="store_true")
    las.set_defaults(func=cmd_list_agent_skills)

    sas = sub.add_parser("show-agent-skill", help="Show one installable agent skill")
    sas.add_argument("skill_id")
    sas.set_defaults(func=cmd_show_agent_skill)

    ias = sub.add_parser("install-agent-skill", help="Install an agent skill for a host target")
    ias.add_argument("skill_id")
    ias.add_argument(
        "--target",
        required=True,
        choices=["cursor", "claude", "chatgpt", "generic"],
    )
    ias.add_argument("--user", action="store_true", help="Cursor: install under ~/.cursor/skills")
    ias.add_argument("--project", help="Cursor/Claude: project directory")
    ias.add_argument("--dir", help="Override install directory parent/bundle path")
    ias.add_argument("--force", action="store_true")
    ias.set_defaults(func=cmd_install_agent_skill)

    uas = sub.add_parser("uninstall-agent-skill", help="Remove an installed agent skill")
    uas.add_argument("skill_id")
    uas.add_argument(
        "--target",
        required=True,
        choices=["cursor", "claude", "chatgpt", "generic"],
    )
    uas.add_argument("--user", action="store_true")
    uas.add_argument("--project")
    uas.add_argument("--dir")
    uas.set_defaults(func=cmd_uninstall_agent_skill)

    return p


def main(argv: list[str] | None = None) -> int:
    # Prefer the real process argv so prompts resolve this install's ``smanp``.
    remember_running_binary((argv or sys.argv or [None])[0])
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return int(args.func(args))
    except GateError as exc:
        print(json.dumps(exc.payload), file=sys.stderr)
        return 1
    except Exception as exc:  # noqa: BLE001 - CLI surface
        print(f"error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
