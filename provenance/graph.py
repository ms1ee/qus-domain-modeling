"""Per-run provenance graph: PRD items -> terms -> code symbols -> unit tests.

For one generation run the graph answers: how strongly does test metric m
reach PRD item s?  r(m, s) in [0, 1].

  test node --calls--> entry symbols --calls (<= depth)--> reached symbols
  reached symbol --shares terms--> PRD item       (weighted by item-term idf)
  path B only: code class --same name--> domain-model class --terms--> item

r(m, s) = max over reached symbols x of  sim(s, x) * decay ** dist(x)
sim(s, x) = sum(idf(w) for w in terms(s) & vocab(x)) / sum(idf(w) for w in terms(s))

No LLM is used and the defect log is never read here.
"""
import json
import os
from collections import Counter, deque

from .code_index import index_src
from .text import terms
import builtins

# names that resolve to many unrelated symbols; calls to them are not followed
NOISE_NAMES = set(dir(builtins)) | {
    "append", "extend", "insert", "pop", "remove", "clear", "copy", "get", "items", "keys", "values",
    "update", "add", "discard", "setdefault", "split", "strip", "lstrip", "rstrip", "join", "format",
    "lower", "upper", "replace", "startswith", "endswith", "read", "write", "close", "open", "readlines",
    "sort", "reverse", "count", "index", "find", "encode", "decode", "dumps", "loads", "dump", "load",
    "exists", "makedirs", "isfile", "isdir", "listdir", "now", "time", "sleep", "deepcopy",
}

DEFAULTS = {"depth": 2, "decay": 0.6, "min_sim": 0.15, "ctx_weight": 0.5}


def _domain_vocab(run_dir):
    path = os.path.join(run_dir, "modeling.json")
    if not os.path.exists(path):
        return {}
    try:
        m = json.load(open(path, encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return {}
    out = {}
    for c in m.get("classes", []):
        v = Counter(terms(c.get("name", "")))
        for a in c.get("attributes", []):
            v.update(terms(a.get("name", "")))
        out[c.get("name", "").lower()] = v
    for a in m.get("associations", []) or []:
        for end in ("source", "target", "from", "to"):
            name = str(a.get(end, "")).lower()
            if name in out:
                out[name].update(terms(str(a.get("name", "")) + " " + str(a.get("label", ""))))
    return out


class RunGraph:
    def __init__(self, run_dir, items, item_idf, test_nodes, params=None, modeling_dir=None):
        self.p = dict(DEFAULTS, **(params or {}))
        self._run_dir = run_dir
        self.items, self.idf = items, item_idf
        self.symbols, self.by_name = index_src(os.path.join(run_dir, "src"))
        self.test_nodes = test_nodes
        self.domain = _domain_vocab(modeling_dir or run_dir)
        # domain-model vocabulary is attached to the code class with the same name
        for sid, sym in self.symbols.items():
            if sym.kind == "class" and sym.name.lower() in self.domain:
                sym.vocab = sym.vocab + self.domain[sym.name.lower()]
        self._sim_cache = {}
        self._reach_cache = {}

    # --- code side -------------------------------------------------------
    def _resolve(self, name):
        if name in NOISE_NAMES:
            return []
        sids = list(self.by_name.get(name, []))
        out = []
        for sid in sids:
            out.append(sid)
            sym = self.symbols[sid]
            if sym.kind == "class":     # a class reaches its own methods
                prefix = sid + "."
                out.extend(s for s in self.symbols if s.startswith(prefix))
        return out

    def use_coverage(self, cov_file):
        """Replace the static call guess by executed symbols recorded by coverage_run."""
        rec = json.load(open(cov_file, encoding="utf-8"))
        self._coverage = {n: v for n, v in rec["nodes"].items()}

    def reached(self, node):
        """{sid: distance} reached from a test node within the depth limit."""
        if node in self._reach_cache:
            return self._reach_cache[node]
        cov = getattr(self, "_coverage", None)
        if cov is not None:
            v = cov.get(node, {})
            # nodes the shared coverage process did not report (crash, timeout) fall back to the static guess
            if v.get("status_here") not in (None, "missing") and v.get("functions"):
                dist = {sid: 0 for sid in v.get("functions", []) + v.get("classes", []) + v.get("consts", [])
                        if sid in self.symbols}
                self._reach_cache[node] = dist
                self.coverage_used = getattr(self, "coverage_used", 0) + 1
                return dist
            self.static_fallback = getattr(self, "static_fallback", 0) + 1
        dist = {}
        q = deque()
        for name in self.test_nodes.get(node, ()):
            for sid in self._resolve(name):
                if sid not in dist:
                    dist[sid] = 0
                    q.append(sid)
        while q:
            sid = q.popleft()
            if dist[sid] >= self.p["depth"]:
                continue
            for name in self.symbols[sid].calls:
                for nxt in self._resolve(name):
                    if nxt not in dist:
                        dist[nxt] = dist[sid] + 1
                        q.append(nxt)
        # a reached class/function also sees its module's constants and comments
        for sid, d in list(dist.items()):
            mod = sid.split("::")[0] + "::<module>"
            if mod in self.symbols and (mod not in dist or dist[mod] > d + 1):
                dist[mod] = d + 1
        self._reach_cache[node] = dist
        return dist

    # --- PRD side ----------------------------------------------------------
    def use_lines(self, cov_file):
        """Statement-level linking: units are executed statements and constant elements."""
        from .line_units import index_units
        rec = json.load(open(cov_file, encoding="utf-8"))
        self._line_cov = rec["nodes"]
        self._units = index_units(os.path.join(self._run_dir, "src"))
        self._unit_vocab = {}
        for fu in self._units.values():
            self._unit_vocab.update(fu.units)

    def reached_units(self, node):
        v = self._line_cov.get(node)
        if not v or v.get("status_here") in (None, "missing") or "lines" not in v:
            return None                      # caller falls back to function level
        uids = set()
        for f, lines in v["lines"].items():
            fu = self._units.get(f)
            if fu is None:
                continue
            for ln in lines:
                u = fu.line_unit.get(ln)
                if u:
                    uids.add(u)
        for csid in v.get("consts", []):
            f, name = csid.split("::", 1)
            fu = self._units.get(f)
            if fu:
                uids.update(fu.const_units.get(name, []))
        return uids

    def _vsim(self, item, key, voc):
        if (item.idx, key) not in self._sim_cache:
            own = set(item.terms)
            ctx = set(item.ctx_terms) - own
            cw = self.p["ctx_weight"]
            den = sum(self.idf.get(w, 0.0) for w in own) + cw * sum(self.idf.get(w, 0.0) for w in ctx)
            num = (sum(self.idf.get(w, 0.0) for w in own if w in voc)
                   + cw * sum(self.idf.get(w, 0.0) for w in ctx if w in voc))
            s = num / den if den > 0 else 0.0
            self._sim_cache[(item.idx, key)] = s if s >= self.p["min_sim"] else 0.0
        return self._sim_cache[(item.idx, key)]

    def sim(self, item, sid):
        key = (item.idx, sid)
        if key not in self._sim_cache:
            own = set(item.terms)
            ctx = set(item.ctx_terms) - own
            cw = self.p["ctx_weight"]
            voc = self.symbols[sid].vocab
            den = sum(self.idf.get(w, 0.0) for w in own) + cw * sum(self.idf.get(w, 0.0) for w in ctx)
            num = (sum(self.idf.get(w, 0.0) for w in own if w in voc)
                   + cw * sum(self.idf.get(w, 0.0) for w in ctx if w in voc))
            s = num / den if den > 0 else 0.0
            self._sim_cache[key] = s if s >= self.p["min_sim"] else 0.0
        return self._sim_cache[key]

    def reach(self, nodes):
        """{item_idx: r} for a metric made of one or more pytest nodes."""
        r = {}
        for node in nodes:
            if getattr(self, "_line_cov", None) is not None:
                uids = self.reached_units(node)
                if uids is not None:
                    for u in uids:
                        voc = self._unit_vocab[u]
                        for it in self.items:
                            v = self._vsim(it, "u:" + u, voc)
                            if v > r.get(it.idx, 0.0):
                                r[it.idx] = v
                    continue
            for sid, d in self.reached(node).items():
                w = self.p["decay"] ** d
                for it in self.items:
                    v = self.sim(it, sid) * w
                    if v > r.get(it.idx, 0.0):
                        r[it.idx] = v
        return r

    def explain(self, nodes, item_idx, top=3):
        """Best symbol paths from a metric to one item, for inspection."""
        it = next(i for i in self.items if i.idx == item_idx)
        rows = []
        for node in nodes:
            for sid, d in self.reached(node).items():
                v = self.sim(it, sid) * self.p["decay"] ** d
                if v > 0:
                    shared = sorted((set(it.terms) | set(it.ctx_terms)) & set(self.symbols[sid].vocab),
                                    key=lambda w: -self.idf.get(w, 0))
                    rows.append((round(v, 3), node, sid, d, shared[:6]))
        rows.sort(reverse=True)
        return rows[:top]
