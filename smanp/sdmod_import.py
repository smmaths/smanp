"""Whitelist interpreter for SuperDecisions ``.sdmod`` (Tcl-ish) scripts."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from smanp.library import DecisionAPI
from smanp.model.decision import (
    BINDING_MULTIPLY,
    BINDING_POWER,
    FORMULA_ADDITIVE,
    FORMULA_CUSTOM,
    FORMULA_MULTIPLICATIVE,
    INVERT_NORMAL,
    Decision,
)
from smanp.model.network import ALTERNATIVES_CLUSTER, Network

# Host mentions in Ideal / BOCR Tcl formulas
_HOST_REF_RE = re.compile(
    r"(?:\$?(?:NormalNet|SmartAlt|NormalRat))\s*\(\s*([^)]+?)\s*\)"
    r"|(?:NormalRat)\s*\(\s*([^)]+?)\s*\)",
    re.IGNORECASE,
)
_INVERT_SMART_RE = re.compile(
    r"(?:\(\s*-\s*\$?SmartAlt\s*\(\s*([^)]+?)\s*\)\s*\)"
    r"|\[\s*invert\s+\$?SmartAlt\s*\(\s*([^)]+?)\s*\)\s*\])",
    re.IGNORECASE,
)
_DIVIDE_HOST_RE = re.compile(
    r"/\s*\$?(?:SmartAlt|NormalNet|NormalRat)\s*\(\s*([^)]+?)\s*\)",
    re.IGNORECASE,
)


@dataclass
class SdmodImportResult:
    decision: Decision
    warnings: list[str] = field(default_factory=list)
    formula_tcl: str = ""


def import_sdmod_file(path: str | Path) -> SdmodImportResult:
    text = Path(path).read_text(encoding="utf-8", errors="replace")
    name = Path(path).stem
    return import_sdmod_text(text, decision_name=name)


def import_sdmod_text(text: str, *, decision_name: str = "Imported") -> SdmodImportResult:
    api = DecisionAPI()
    api.new(decision_name)
    api.set_subnetwork_mode("v1")
    importer = _SdmodImporter(api)
    importer.run(text)
    return SdmodImportResult(
        decision=api.decision,
        warnings=list(importer.warnings),
        formula_tcl=importer.formula_tcl,
    )


class _SdmodImporter:
    """Minimal Tcl-ish whitelist runner for SuperDecisions model scripts."""

    def __init__(self, api: DecisionAPI) -> None:
        self.api = api
        self.warnings: list[str] = []
        self.formula_tcl = ""
        self._pending_formula: str = ""
        # Synthetic net handles → Network.id (root starts as handle "0")
        self._nets: dict[str, str] = {"0": api.decision.root.id}
        self._next_handle = 1
        # Per-network aliases: SD cluster name → cluster id (Alternatives remapping)
        self._cluster_aliases: dict[str, dict[str, str]] = {}
        self.env: dict[str, Any] = {
            "net": "0",
            "bkupnet": [],
            "top_net": "0",
        }
        self._unknown_cmds: set[str] = set()

    # --- public ---

    def run(self, text: str) -> None:
        for words in _iter_commands(text):
            if not words:
                continue
            try:
                self._exec(words)
            except Exception as exc:  # noqa: BLE001 - keep importing
                cmd = words[0] if words else "?"
                self.warnings.append(f"{cmd}: {exc}")
        self._apply_formula_mapping()

    # --- eval ---

    def _exec(self, words: list[str]) -> Any:
        cmd = words[0]
        if cmd in ("lindex", "lreplace", "lappend"):
            return self._exec_list_cmd(cmd, words[1:])
        args = [self._subst_word(w) for w in words[1:]]
        handler = getattr(self, f"_cmd_{cmd.replace('-', '_')}", None)
        if handler is None:
            if cmd not in self._unknown_cmds and cmd not in _SILENT_UNKNOWN:
                self._unknown_cmds.add(cmd)
                self.warnings.append(f"Ignoring unknown command: {cmd}")
            return ""
        return handler(args)

    def _resolve_list_arg(self, word: str) -> list[Any]:
        """Resolve ``$var`` / braced / joined list text to a Python list."""
        raw = word
        if raw.startswith("$"):
            name, _ = _read_var_name(raw, 1)
            val = self.env.get(name, [])
            if isinstance(val, list):
                return list(val)
            if val in (None, ""):
                return []
            return [val]
        text = self._subst_word(raw)
        if isinstance(self.env.get("_"), list):
            pass
        if text == "":
            return []
        return text.split()

    def _exec_list_cmd(self, cmd: str, words: list[str]) -> Any:
        if cmd == "lappend":
            name = words[0] if words else ""
            cur = self.env.get(name)
            if not isinstance(cur, list):
                cur = [] if cur in (None, "") else [cur]
            for w in words[1:]:
                cur.append(self._subst_word(w))
            self.env[name] = cur
            return cur
        items = self._resolve_list_arg(words[0]) if words else []
        if cmd == "lindex":
            idx_tok = self._subst_word(words[1]) if len(words) > 1 else "0"
            if idx_tok == "end":
                return items[-1] if items else ""
            return items[int(idx_tok)]
        # lreplace list first last ?elements…?
        first = self._subst_word(words[1]) if len(words) > 1 else "0"
        last = self._subst_word(words[2]) if len(words) > 2 else first
        fi = len(items) - 1 if first == "end" else int(first)
        li = len(items) - 1 if last == "end" else int(last)
        replacement = [self._subst_word(w) for w in words[3:]]
        out = list(items)
        out[fi : li + 1] = replacement
        return out

    def _eval_script(self, script: str) -> Any:
        result: Any = ""
        for words in _iter_commands(script):
            if words:
                result = self._exec(words)
        return result

    def _subst_word(self, word: str) -> Any:
        if word.startswith("{") and word.endswith("}") and _braces_balanced(word):
            return word[1:-1]
        # Pure command substitution — preserve list/object results (e.g. lreplace).
        if word.startswith("[") and word.endswith("]") and word.count("[") == 1:
            return self._eval_bracket(word[1:-1])
        if word.startswith('"') and word.endswith('"'):
            return self._subst_string(word[1:-1])
        return self._subst_string(word)

    def _subst_string(self, s: str) -> str:
        out: list[str] = []
        i = 0
        while i < len(s):
            ch = s[i]
            if ch == "\\" and i + 1 < len(s):
                out.append(s[i + 1])
                i += 2
                continue
            if ch == "$":
                name, nxt = _read_var_name(s, i + 1)
                out.append(self._str_val(self.env.get(name, "")))
                i = nxt
                continue
            if ch == "[":
                depth = 1
                j = i + 1
                while j < len(s) and depth:
                    if s[j] == "[":
                        depth += 1
                    elif s[j] == "]":
                        depth -= 1
                    j += 1
                inner = s[i + 1 : j - 1]
                out.append(self._str_val(self._eval_bracket(inner)))
                i = j
                continue
            out.append(ch)
            i += 1
        return "".join(out)

    def _eval_bracket(self, inner: str) -> Any:
        words = _split_words(inner.strip())
        if not words:
            return ""
        return self._exec(words)

    def _str_val(self, value: Any) -> str:
        if value is None:
            return ""
        if isinstance(value, list):
            return " ".join(self._str_val(v) for v in value)
        return str(value)

    def _net_id(self, handle: str | None = None) -> str:
        h = handle if handle is not None else self._str_val(self.env.get("net", "0"))
        if h in self._nets:
            return self._nets[h]
        # Already a real network id?
        if h in self.api.decision.networks:
            return h
        raise KeyError(f"Unknown network handle: {h}")

    def _net(self, handle: str | None = None) -> Network:
        return self.api.decision.network(self._net_id(handle))

    def _register_net(self, network_id: str) -> str:
        handle = str(self._next_handle)
        self._next_handle += 1
        self._nets[handle] = network_id
        return handle

    def _is_alts_name(self, name: str) -> bool:
        compact = name.replace(" ", "").lower()
        return compact == "alternatives" or compact.endswith("alternatives")

    def _resolve_cluster(self, net: Network, name: str):
        aliases = self._cluster_aliases.setdefault(net.id, {})
        if name in aliases:
            return net.cluster(aliases[name])
        if self._is_alts_name(name):
            try:
                cluster = net.alternatives_cluster()
            except KeyError:
                cluster = self.api.add_cluster(
                    ALTERNATIVES_CLUSTER, network_id=net.id
                )
            aliases[name] = cluster.id
            aliases[ALTERNATIVES_CLUSTER] = cluster.id
            return cluster
        found = net.cluster_by_name(name)
        if found is None:
            raise KeyError(f"Unknown cluster: {name}")
        return found

    def _find_node_by_name(self, net: Network, name: str):
        for cluster in net.clusters:
            node = cluster.node_by_name(name)
            if node is not None:
                return cluster, node
        raise KeyError(f"Unknown node: {name}")

    def _vp_id(self) -> str:
        return self.api.decision.view_points[0].id

    # --- commands ---

    def _cmd_set(self, args: list[Any]) -> Any:
        if len(args) < 1:
            return ""
        name = str(args[0])
        value: Any = args[1] if len(args) > 1 else ""
        self.env[name] = value
        return value

    def _cmd_getTopNet(self, args: list[str]) -> str:
        handle = args[0] if args else self._str_val(self.env.get("net", "0"))
        # Root of the model for this import
        root_handle = "0"
        self.env["top_net"] = root_handle
        return root_handle

    def _cmd_netName(self, args: list[str]) -> str:
        handle = args[0] if args else ""
        try:
            return self._net(handle).name
        except Exception:
            return handle

    def _cmd_makeCluster(self, args: list[str]) -> str:
        # makeCluster $net $x $y $name $desc
        net_h, x, y, name, desc = (args + [""] * 5)[:5]
        net = self._net(net_h)
        if self._is_alts_name(name):
            cluster = self._resolve_cluster(net, name)
            cluster.x = float(x or 0)
            cluster.y = float(y or 0)
            if desc:
                # Cluster has no description field in SMAnp; ignore
                pass
            return cluster.id
        existing = net.cluster_by_name(name)
        if existing is not None:
            self._cluster_aliases.setdefault(net.id, {})[name] = existing.id
            existing.x = float(x or 0)
            existing.y = float(y or 0)
            return existing.id
        cluster = self.api.add_cluster(
            name, x=float(x or 0), y=float(y or 0), network_id=net.id
        )
        self._cluster_aliases.setdefault(net.id, {})[name] = cluster.id
        return cluster.id

    def _cmd_makeNode(self, args: list[str]) -> str:
        # makeNode $net $clusterName $name $desc $x $y
        net_h, cluster_name, name, desc = (args + [""] * 4)[:4]
        net = self._net(net_h)
        cluster = self._resolve_cluster(net, cluster_name)
        # Reuse existing node with same name (seeded leaf alts)
        for c in net.clusters:
            node = c.node_by_name(name)
            if node is not None:
                if desc:
                    node.description = desc
                return node.id
        if cluster.name == ALTERNATIVES_CLUSTER:
            node = self.api.add_alternative(name, description=desc or "", network_id=net.id)
            return node.id
        node = self.api.add_node(cluster.id, name, description=desc or "", network_id=net.id)
        return node.id

    def _cmd_makeNodeHaveSub(self, args: list[str]) -> str:
        # makeNodeHaveSub $net $name hideIt
        net_h = args[0]
        node_name = args[1]
        net = self._net(net_h)
        _, node = self._find_node_by_name(net, node_name)
        child = self.api.create_subnetwork(parent_node_id=node.id, network_id=net.id)
        return self._register_net(child.id)

    def _cmd_connectClusters(self, args: list[str]) -> str:
        # connectClusters $net $init $final
        net_h, src_name, dst_name = (args + [""] * 3)[:3]
        net = self._net(net_h)
        src = self._resolve_cluster(net, src_name)
        dst = self._resolve_cluster(net, dst_name)
        for sn in src.nodes:
            for dn in dst.nodes:
                self.api.connect(sn.id, dn.id, network_id=net.id)
        return ""

    def _cmd_c_network(self, args: list[str]) -> str:
        # c-network readAllCompares -network $net -source {…}
        if not args:
            return ""
        sub = args[0]
        if sub == "readAllCompares":
            return self._read_all_compares(args[1:])
        self.warnings.append(f"Ignoring c-network {sub}")
        return ""

    def _read_all_compares(self, args: list[str]) -> str:
        net_h = "0"
        source = ""
        i = 0
        while i < len(args):
            tok = args[i]
            if tok in ("-network", "-net") and i + 1 < len(args):
                net_h = args[i + 1]
                i += 2
                continue
            if tok in ("-source", "-src") and i + 1 < len(args):
                source = args[i + 1]
                i += 2
                continue
            i += 1
        if not source.strip():
            return ""
        try:
            self._parse_compares_blob(self._net(net_h), source)
        except Exception as exc:  # noqa: BLE001
            self.warnings.append(f"readAllCompares: {exc}")
        return ""

    def _parse_compares_blob(self, net: Network, blob: str) -> None:
        lines = [ln.strip() for ln in blob.replace("\r\n", "\n").split("\n")]
        # Drop trailing empties for scanning but keep index fidelity
        idx = 0

        def next_nonempty() -> str | None:
            nonlocal idx
            while idx < len(lines):
                line = lines[idx]
                idx += 1
                if line != "":
                    return line
            return None

        first = next_nonempty()
        if first is None:
            return
        n_clusters = int(first.split()[0])
        clusters_meta: list[tuple[str, list[str]]] = []
        for _ in range(n_clusters):
            cname = next_nonempty()
            if cname is None:
                raise ValueError("truncated cluster list")
            nline = next_nonempty()
            if nline is None:
                raise ValueError("truncated node count")
            n_nodes = int(nline.split()[0])
            nodes: list[str] = []
            for _ in range(n_nodes):
                nname = next_nonempty()
                if nname is None:
                    raise ValueError("truncated node name")
                nodes.append(nname)
            clusters_meta.append((cname, nodes))

        # Skip until node pairwise blocks: lines matching i,j,k
        triple_re = re.compile(r"^(\d+)\s*,\s*(\d+)\s*,\s*(\d+)\s*$")
        while idx < len(lines):
            line = lines[idx]
            idx += 1
            if not line:
                continue
            m = triple_re.match(line)
            if not m:
                continue
            ci, ni, di = int(m.group(1)), int(m.group(2)), int(m.group(3))
            header = next_nonempty()
            if header is None:
                break
            parts = header.split()
            n_opts = int(parts[0])
            # Collect upper-triangle floats
            need = n_opts * (n_opts - 1) // 2
            vals: list[float] = []
            while len(vals) < need and idx <= len(lines):
                # May need current header leftovers — none; read lines
                if idx >= len(lines) and len(vals) < need:
                    break
                if idx >= len(lines):
                    break
                # peek: if next is another triple, stop
                peek = lines[idx].strip() if idx < len(lines) else ""
                if triple_re.match(peek):
                    break
                line = lines[idx]
                idx += 1
                if not line.strip():
                    continue
                if triple_re.match(line.strip()):
                    idx -= 1
                    break
                for tok in line.split():
                    try:
                        vals.append(float(tok))
                    except ValueError:
                        continue
                    if len(vals) >= need:
                        break

            if ci >= len(clusters_meta) or di >= len(clusters_meta):
                self.warnings.append(f"compare indices out of range: {ci},{ni},{di}")
                continue
            src_cluster_name, src_nodes = clusters_meta[ci]
            dest_cluster_name, dest_nodes = clusters_meta[di]
            if ni >= len(src_nodes):
                self.warnings.append(f"compare node index out of range: {ci},{ni},{di}")
                continue
            if len(dest_nodes) != n_opts:
                # Still try by order
                pass
            try:
                src_cluster = self._resolve_cluster(net, src_cluster_name)
                dest_cluster = self._resolve_cluster(net, dest_cluster_name)
                _, src_node = self._find_node_by_name(net, src_nodes[ni])
            except KeyError as exc:
                self.warnings.append(f"compare lookup failed: {exc}")
                continue

            option_nodes = []
            for name in dest_nodes[:n_opts]:
                try:
                    _, node = self._find_node_by_name(net, name)
                    option_nodes.append(node)
                except KeyError:
                    self.warnings.append(f"missing compared node: {name}")
                    option_nodes = []
                    break
            if len(option_nodes) < 2 or len(vals) < need:
                continue

            payload: dict[str, float] = {}
            k = 0
            for a in range(n_opts):
                for b in range(a + 1, n_opts):
                    if k >= len(vals):
                        break
                    va = option_nodes[a].id
                    vb = option_nodes[b].id
                    payload[f"{va}|{vb}"] = float(vals[k])
                    k += 1

            key = net.comparison_key_node_cluster(src_node.id, dest_cluster.id)
            self.api.set_comparison_method(key, "pairwise", network_id=net.id)
            try:
                self.api.set_judgment(key, self._vp_id(), payload, network_id=net.id)
            except Exception as exc:  # noqa: BLE001
                self.warnings.append(f"set_judgment {key}: {exc}")

            # Cluster comparison among destination clusters wrt src is separate;
            # node pairwise is the primary import target.
            _ = src_cluster  # silence lint when unused

    def _cmd_ratings(self, args: list[str]) -> str:
        # ratings new -network $net -src {…}
        if not args or args[0] != "new":
            return ""
        net_h = self._str_val(self.env.get("net", "0"))
        source = ""
        i = 1
        while i < len(args):
            if args[i] in ("-network", "-net") and i + 1 < len(args):
                net_h = args[i + 1]
                i += 2
                continue
            if args[i] in ("-src", "-source") and i + 1 < len(args):
                source = args[i + 1]
                i += 2
                continue
            i += 1
        self.api.add_document(
            title="Imported SuperDecisions ratings",
            body=source,
            role="setup",
            owner="model",
        )
        try:
            self._parse_ratings_blob(self._net(net_h), source)
        except Exception as exc:  # noqa: BLE001
            self.warnings.append(f"ratings: {exc}")
        return ""

    def _parse_ratings_blob(self, net: Network, blob: str) -> None:
        """Best-effort: extract criterion/alt names and category scales; apply numeric ratings."""
        lines = [ln.rstrip() for ln in blob.replace("\r\n", "\n").split("\n")]
        idx = 0

        def take() -> str | None:
            nonlocal idx
            while idx < len(lines):
                line = lines[idx]
                idx += 1
                if line.strip() != "":
                    return line.strip()
            return None

        first = take()
        if first is None:
            return
        n_crit = int(first.split()[0])
        criteria: list[str] = []
        for _ in range(n_crit):
            name = take()
            if name is None:
                return
            criteria.append(name)
        # optional 0
        maybe = take()
        if maybe is None:
            return
        if maybe == "0":
            n_alt_line = take()
        else:
            n_alt_line = maybe
        if n_alt_line is None:
            return
        n_alts = int(n_alt_line.split()[0])
        alts: list[str] = []
        for _ in range(n_alts):
            name = take()
            if name is None:
                return
            alts.append(name)

        dim = take()
        if dim is None:
            return
        # Expect "n_alts n_crit"
        dims = dim.split()
        if len(dims) >= 2:
            rows, cols = int(dims[0]), int(dims[1])
        else:
            rows, cols = n_alts, n_crit
        matrix: list[list[float]] = []
        while len(matrix) < rows and idx < len(lines):
            line = lines[idx]
            idx += 1
            if not line.strip():
                continue
            nums = [float(t) for t in line.split() if _is_float(t)]
            if not nums:
                # rewind — may have hit scale section early
                idx -= 1
                break
            matrix.append(nums)
            while len(matrix[-1]) < cols and idx < len(lines):
                more = [float(t) for t in lines[idx].split() if _is_float(t)]
                idx += 1
                if not more:
                    break
                matrix[-1].extend(more)

        # Apply numeric ratings when criteria and alternatives live on this network.
        try:
            dest = net.alternatives_cluster()
        except KeyError:
            self.warnings.append("ratings: no Alternatives cluster on target network")
            return
        if not dest.nodes:
            self.warnings.append(
                "ratings: Alternatives empty on this network (raw blob stored as document)"
            )
            return

        for c_i, cname in enumerate(criteria):
            try:
                _, crit_node = self._find_node_by_name(net, cname)
            except KeyError:
                continue
            payload: dict[str, float] = {}
            for a_i, aname in enumerate(alts):
                try:
                    _, alt = self._find_node_by_name(net, aname)
                except KeyError:
                    continue
                if a_i < len(matrix) and c_i < len(matrix[a_i]):
                    payload[alt.id] = float(matrix[a_i][c_i])
                try:
                    self.api.connect(crit_node.id, alt.id, network_id=net.id)
                except Exception:
                    pass
            if not payload:
                continue
            key = net.comparison_key_node_cluster(crit_node.id, dest.id)
            self.api.set_comparison_method(key, "ratings", network_id=net.id)
            try:
                self.api.set_judgment(key, self._vp_id(), payload, network_id=net.id)
            except Exception as exc:  # noqa: BLE001
                self.warnings.append(f"ratings judgment: {exc}")

        # Parse category word scales (optional) for rating_scales registry
        # Blocks start with !DEFAULT_GROUPING!…
        while idx < len(lines):
            line = lines[idx]
            idx += 1
            if "DEFAULT_GROUPING" not in line:
                continue
            nline = take()
            if nline is None:
                break
            try:
                n_words = int(nline.split()[0])
            except ValueError:
                continue
            words: list[str] = []
            for _ in range(n_words):
                w = take()
                if w is None:
                    break
                words.append(w)
            # Next float often ideal; then pairwise among words — map ranks to descending scores
            if words:
                scale_words = {
                    w.lower(): float(len(words) - i) / float(len(words))
                    for i, w in enumerate(words)
                }
                try:
                    self.api.add_rating_scale(
                        name=f"Imported {words[0]}…",
                        words=scale_words,
                    )
                except Exception:
                    pass

    def _cmd_makeNetFormulaic(self, args: list[str]) -> str:
        return ""

    def _cmd_setNetFormula(self, args: list[str]) -> str:
        # setNetFormula $net {{Ideal…} {set …}}
        if len(args) < 2:
            return ""
        payload = args[1]
        self.formula_tcl = payload
        self._pending_formula = payload
        self.api.add_document(
            title="Imported SuperDecisions Ideal formula",
            body=payload,
            role="setup",
            owner="model",
        )
        return ""

    def _cmd_catch(self, args: list[str]) -> str:
        if not args:
            return ""
        try:
            self._eval_script(args[0])
        except Exception:
            return "1"
        return "0"

    def _cmd_invert(self, args: list[str]) -> str:
        # Used inside Ideal Tcl as [invert $SmartAlt(Costs)] — not executed for structure
        return args[0] if args else ""

    # no-op UI / cosmetic commands
    def _cmd_setDefaultCompareMode(self, args: list[str]) -> str:
        return ""

    def _cmd_networkBusy(self, args: list[str]) -> str:
        return ""

    def _cmd_networkNotBusy(self, args: list[str]) -> str:
        return ""

    def _cmd_hideSub(self, args: list[str]) -> str:
        return ""

    def _cmd_recreateNetInsideFrameOnly(self, args: list[str]) -> str:
        return ""

    def _cmd_setFormulaType(self, args: list[str]) -> str:
        return ""

    def _cmd_nodeCompareFinished(self, args: list[str]) -> str:
        return ""

    def _cmd_setNodeCompareWord(self, args: list[str]) -> str:
        return ""

    def _cmd_setNodeCompareDirectMult(self, args: list[str]) -> str:
        return ""

    def _cmd_setNetCompareWord(self, args: list[str]) -> str:
        return ""

    def _cmd_setOptimization(self, args: list[str]) -> str:
        return ""

    # --- formula mapping ---

    def _apply_formula_mapping(self) -> None:
        raw = self._pending_formula.strip()
        if not raw:
            return
        ideal = _extract_ideal_expr(raw)
        if not ideal:
            self.warnings.append("setNetFormula: could not extract Ideal expression")
            return
        hosts = _host_names_from_formula(ideal)
        inverted = _inverted_hosts_from_formula(ideal)
        root = self.api.decision.root
        host_nodes = []
        for hname in hosts:
            try:
                _, node = self._find_node_by_name(root, hname)
                host_nodes.append(node)
            except KeyError:
                self.warnings.append(f"Formula host not found on root: {hname}")

        for hname in inverted:
            try:
                _, node = self._find_node_by_name(root, hname)
                if node.id in self.api.decision.v1_subnetworks:
                    self.api.set_subnetwork_inverted(
                        inverted=True, parent_node_id=node.id
                    )
                else:
                    self.warnings.append(
                        f"Formula marks {hname!r} inverted but no subnetwork yet"
                    )
            except KeyError:
                continue

        kind, binding, expr = _map_ideal_to_synthesizer(ideal, hosts, inverted)
        try:
            self.api.add_synthesizer(
                "Imported Ideal",
                formula_kind=kind,
                formula_expr=expr,
                formula_binding=binding,
                formula_invert_mode=INVERT_NORMAL,
            )
        except Exception as exc:  # noqa: BLE001
            self.warnings.append(f"add_synthesizer: {exc}")


_SILENT_UNKNOWN = {
    "clusterChangeColor",
    "setClusterIconUU",
    "setClusterIconFont",
    "setClusterTitleFont",
    "setClusterWinSize",
    "setClusterCompareWord",
    "deIconizeCluster",
    "setNodeIconUU",
    "setNodeColor",
    "setNodeFont",
    "setNetClusterColor",
    "setNetNodeColor",
    "setNetClusterWinFont",
    "setNetClusterIconFont",
    "setNetNodeFont",
    "limitPowerOptions",
    "setNetWindowGeom",
    "proc",
    "if",
    "for",
    "foreach",
    "while",
    "return",
    "puts",
    "expr",
}


def _is_float(tok: str) -> bool:
    try:
        float(tok)
        return True
    except ValueError:
        return False


def _braces_balanced(s: str) -> bool:
    depth = 0
    for ch in s:
        if ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth < 0:
                return False
    return depth == 0


def _read_var_name(s: str, start: int) -> tuple[str, int]:
    if start >= len(s):
        return "", start
    if s[start] == "{":
        end = s.find("}", start + 1)
        if end < 0:
            return s[start + 1 :], len(s)
        return s[start + 1 : end], end + 1
    j = start
    while j < len(s) and (s[j].isalnum() or s[j] == "_"):
        j += 1
    return s[start:j], j


def _iter_commands(text: str):
    """Yield word lists for each top-level command (brace/quote aware)."""
    i = 0
    n = len(text)
    while i < n:
        while i < n and text[i] in " \t\r\n;":
            i += 1
        if i >= n:
            break
        if text[i] == "#":
            while i < n and text[i] not in "\n":
                i += 1
            continue
        cmd_words: list[str] = []
        while i < n and text[i] not in "\n;":
            if text[i] in " \t":
                i += 1
                continue
            if text[i] == "\r":
                i += 1
                continue
            word, i = _read_word(text, i)
            cmd_words.append(word)
        if cmd_words:
            yield cmd_words
        while i < n and text[i] in "\r\n;":
            i += 1


def _read_word(text: str, i: int) -> tuple[str, int]:
    n = len(text)
    if i >= n:
        return "", i
    if text[i] == "{":
        depth = 1
        j = i + 1
        while j < n and depth:
            if text[j] == "{":
                depth += 1
            elif text[j] == "}":
                depth -= 1
            j += 1
        return text[i:j], j
    if text[i] == '"':
        j = i + 1
        out = ['"']
        while j < n:
            if text[j] == "\\" and j + 1 < n:
                out.append(text[j : j + 2])
                j += 2
                continue
            out.append(text[j])
            if text[j] == '"':
                j += 1
                break
            j += 1
        return "".join(out), j
    if text[i] == "[":
        depth = 1
        j = i + 1
        while j < n and depth:
            if text[j] == "[":
                depth += 1
            elif text[j] == "]":
                depth -= 1
            j += 1
        return text[i:j], j
    j = i
    while j < n and text[j] not in " \t\r\n;":
        j += 1
    return text[i:j], j


def _split_words(s: str) -> list[str]:
    words: list[str] = []
    i = 0
    while i < len(s):
        if s[i] in " \t\r\n":
            i += 1
            continue
        w, i = _read_word(s, i)
        words.append(w)
    return words


def _extract_ideal_expr(payload: str) -> str:
    """
    ``setNetFormula`` payload is typically ``{Ideal…} {set …}`` (one brace level
    already stripped by word parsing) or ``{{Ideal…} {set …}}``.
    """
    text = payload.strip()
    parts = _split_braced_list(text)
    # If the entire payload is a single outer brace wrapping a 2-element list, unwrap once.
    if len(parts) == 1 and parts[0].startswith("{") and parts[0].endswith("}"):
        inner_parts = _split_braced_list(parts[0][1:-1].strip())
        if len(inner_parts) >= 2:
            parts = inner_parts
    if parts:
        cand = parts[0].strip()
        if cand.startswith("{") and cand.endswith("}") and _braces_balanced(cand):
            cand = cand[1:-1]
        return cand.strip()
    return text


def _split_braced_list(s: str) -> list[str]:
    parts: list[str] = []
    i = 0
    n = len(s)
    while i < n:
        while i < n and s[i] in " \t\r\n":
            i += 1
        if i >= n:
            break
        if s[i] == "{":
            depth = 1
            j = i + 1
            while j < n and depth:
                if s[j] == "{":
                    depth += 1
                elif s[j] == "}":
                    depth -= 1
                j += 1
            parts.append(s[i:j])
            i = j
        else:
            j = i
            while j < n and s[j] not in " \t\r\n":
                j += 1
            parts.append(s[i:j])
            i = j
    return parts


def _host_names_from_formula(ideal: str) -> list[str]:
    found: list[str] = []
    seen: set[str] = set()
    for m in _HOST_REF_RE.finditer(ideal):
        name = (m.group(1) or m.group(2) or "").strip()
        if name and name not in seen:
            seen.add(name)
            found.append(name)
    return found


def _inverted_hosts_from_formula(ideal: str) -> set[str]:
    out: set[str] = set()
    for m in _INVERT_SMART_RE.finditer(ideal):
        name = (m.group(1) or m.group(2) or "").strip()
        if name:
            out.add(name)
    for m in _DIVIDE_HOST_RE.finditer(ideal):
        name = m.group(1).strip()
        if name:
            out.add(name)
    # Also: ... - $SmartAlt(X) without paren-wrap
    for m in re.finditer(
        r"-\s*\$?SmartAlt\s*\(\s*([^)]+?)\s*\)", ideal, flags=re.IGNORECASE
    ):
        out.add(m.group(1).strip())
    return out


def _map_ideal_to_synthesizer(
    ideal: str, hosts: list[str], inverted: set[str]
) -> tuple[str, str, str]:
    """
    Return (formula_kind, formula_binding, formula_expr).

    Rule A: non-negative host expression; polarity on is_inverted.
    """
    if not hosts:
        return FORMULA_CUSTOM, BINDING_MULTIPLY, ideal

    # Detect multiplicative Ideal (product / quotient of hosts) vs weighted sum
    compact = re.sub(r"\s+", "", ideal)
    looks_mult = bool(
        re.search(r"SmartAlt\([^)]+\)\s*/\s*", ideal, re.I)
        or re.search(r"\)\s*\*\s*\$?SmartAlt", ideal, re.I)
        and "+" not in compact
    )
    # Typical BOCR Ideal is weighted sum with NormalNet*SmartAlt terms → additive + multiply
    if "+" in ideal or "-" in ideal:
        looks_mult = False

    expr = " + ".join(hosts)
    if looks_mult:
        return FORMULA_MULTIPLICATIVE, BINDING_POWER, expr
    # Prefer additive when Ideal is signed/weighted sum of hosts
    if len(hosts) >= 1 and (
        "NormalNet" in ideal or "NormalRat" in ideal or "SmartAlt" in ideal
    ):
        return FORMULA_ADDITIVE, BINDING_MULTIPLY, expr
    return FORMULA_CUSTOM, BINDING_MULTIPLY, expr
