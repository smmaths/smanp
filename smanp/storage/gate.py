"""Whole-decision approval before migration or use of live model code."""

from smanp.storage.inspection import CodeBlock, code_digest


class GateError(PermissionError):
    def __init__(self, code, message, **details):
        super().__init__(message)
        self.payload = dict(code=code, message=message, **details)


def live_code(decision):
    yield "helper", (), decision.helper_code
    for net in decision.networks.values():
        yield "network interpreter", (net.id,), net.interpreter
        for cluster in net.clusters:
            for node in cluster.nodes:
                yield "node interpreter", (net.id, node.id), node.interpreter
                yield "combiner", (net.id, node.id), node.combiner_expr


def blocks(decision, edits=None):
    for role, location, source in live_code(decision):
        text = (edits or {}).get((role, location), source)
        if text.strip():
            yield CodeBlock(role, location, text, code_digest(role, text))


def enforce(store, path, code, plugins=(), *, review=None, session=None):
    missing = []
    code = tuple(code)
    subjects = list(code)
    for plugin in plugins:
        lock = plugin.lock
        if lock.get("source") == "official":
            key = lock["id"], lock["version"]
            if plugin.status == "conflict" or store.catalog.get(key) != lock["digest"]:
                missing.append(
                    {
                        k: lock[k]
                        for k in ("id", "version", "digest", "min_smanp")
                        if k in lock
                    }
                )
        if plugin.artifact:
            subjects.append(plugin.artifact)
    if missing:
        names = [
            f"{p['id']} {p['version']}"
            + (
                f" (requires SMAnp {p['min_smanp']} or later)"
                if "min_smanp" in p
                else ""
            )
            for p in missing
        ]
        raise GateError(
            "smanp_update_required",
            "Missing official plugins. Update SMAnp to use this model.\n"
            + "\n".join(names),
            missing=missing,
        )
    for plugin in plugins:
        if plugin.lock.get("source") == "official":
            try:
                store.check_revocations(path, {plugin.lock["digest"]})
            except PermissionError as exc:
                raise GateError(
                    "plugin_untrusted",
                    str(exc),
                    items=[
                        {
                            "id": plugin.lock["id"],
                            "version": plugin.lock["version"],
                            "digest": plugin.lock["digest"],
                            "status": "revoked",
                            "uses": plugin.uses,
                        }
                    ],
                ) from exc

    pending = []
    reasons = []
    for item in subjects:
        state = store.status(item, decision=path)
        if state == "unapproved" and session is not None and item.digest in session:
            continue
        if state in ("unapproved", "revoked"):
            pending.append(item)
            info = (
                dict(role=item.role, location=item.location)
                if isinstance(item, CodeBlock)
                else dict(
                    id=item.manifest["id"],
                    version=item.manifest["version"],
                    uses=item.uses,
                    browser_modules=item.browser_modules,
                    claimed_author=item.manifest.get("author"),
                )
            )
            reasons.append(dict(**info, digest=item.digest, status=state))
    if not pending:
        return
    if review is None:
        raise GateError(
            "plugin_untrusted",
            "Code is unapproved or revoked. Review it in the SMAnp desktop before use.",
            items=reasons,
        )
    if review(tuple(pending)) is not True:
        raise GateError("approval_cancelled", "Code review cancelled.")
    for item in pending:
        if path is None:
            session.add(item.digest)
        else:
            store.approve(item, digest=item.digest, decision=path)
    enforce(store, path, code, plugins, session=session)
