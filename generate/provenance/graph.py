"""Per-run provenance graph: PRD items -> terms -> code symbols -> unit tests.

For one generation run the graph answers: how strongly does test metric m
reach PRD item s?  r(m, s) in [0, 1].

  test node --calls--> entry symbols --calls (<= depth)--> reached symbols
  reached symbol --shares terms--> PRD item       (weighted by item-term idf)
  path B only: code class --same name--> domain-model class --terms--> item

The static fallback weights term overlap by IDF and call depth. Observed
functions also use statement matches, possible data dependencies and Ochiai
coverage. The strongest path per item determines its position.

No LLM is used and the defect log is never read here.
"""
import builtins
import os
import re
from collections import Counter, deque

from .code_index import index_src
from .text import terms
from .locations import local_strength
from .spectrum import slices

# names that resolve to many unrelated symbols; calls to them are not followed
NOISE_NAMES = set(dir(builtins)) | {
    "append", "extend", "insert", "pop", "remove", "clear", "copy", "get", "items", "keys", "values",
    "update", "add", "discard", "setdefault", "split", "strip", "lstrip", "rstrip", "join", "format",
    "lower", "upper", "replace", "startswith", "endswith", "read", "write", "close", "open", "readlines",
    "sort", "reverse", "count", "index", "find", "encode", "decode", "dumps", "loads", "dump", "load",
    "exists", "makedirs", "isfile", "isdir", "listdir", "now", "time", "sleep", "deepcopy",
}

DEFAULTS = {"depth": 2, "decay": 0.6, "min_sim": 0.15, "ctx_weight": 0.5}


def _domain_vocab(m):
    """A malformed/partial domain response cannot add evidence."""
    out = {}
    if not isinstance(m, dict):
        return out

    def rows(data, key):
        values = data.get(key)
        return values if isinstance(values, list) else []

    for c in rows(m, "classes"):
        if not isinstance(c, dict) or not isinstance(c.get("name"), str):
            continue
        v = Counter(terms(c["name"]))
        for a in rows(c, "attributes"):
            if isinstance(a, dict) and isinstance(a.get("name"), str):
                v.update(terms(a["name"]))
        out[c["name"].lower()] = v
    for a in rows(m, "associations"):
        if not isinstance(a, dict):
            continue
        for end in ("source", "target", "from", "to"):
            name = str(a.get(end, "")).lower()
            if name in out:
                out[name].update(terms(str(a.get("name", "")) + " " + str(a.get("label", ""))))
    return out


class RunGraph:
    def __init__(self, run_dir, items, item_idf, test_nodes, params=None, *, domain=None, opposed=None):
        self.p = dict(DEFAULTS, **(params or {}))
        self.items, self.idf = items, item_idf
        self.symbols, self.by_name = index_src(os.path.join(run_dir, "src"))
        self.test_nodes = test_nodes
        self.domain = _domain_vocab(domain)
        # domain-model vocabulary is attached to the code class with the same name
        for sid, sym in self.symbols.items():
            if sym.kind == "class" and sym.name.lower() in self.domain:
                sym.vocab = sym.vocab + self.domain[sym.name.lower()]
        self._sim_cache = {}
        self._reach_cache = {}
        self.observed = {}
        self.spectrum = {}
        self.flows = {}
        self.executed = {}
        self.opposed = opposed or {}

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

    def use_coverage(self, node, files):
        """Mark functions whose bodies ran in this test context. Include their
        classes and referenced module constants, as in the team's coverage_run.
        The latter two are associations, not observations of every statement.
        """
        reached = set()
        for sid, sym in self.symbols.items():
            if sym.kind != "function" or not sym.lines:
                continue
            lo, hi = sym.lines
            if not any(lo <= line <= hi for line in files.get(sym.file, ())):
                continue
            self.executed[node, sid] = sorted(line for line in files[sym.file] if lo <= line <= hi)
            self.flows[node, sid] = slices(sym.dependencies, set(self.executed[node, sid]))
            reached.add(sid)
            parent = sid.rsplit(".", 1)[0]
            if parent in self.symbols and self.symbols[parent].kind == "class":
                reached.add(parent)
            for name in sym.loads:
                const = f"{sym.file}::{name}"
                if const in self.symbols and self.symbols[const].kind == "const":
                    reached.add(const)
        if reached:
            self.observed[node] = sorted(reached)
            self._reach_cache[node] = dict.fromkeys(self.observed[node], 0)

    def reached(self, node):
        """Observed symbols, falling back to bounded static reach for this test only."""
        if node in self._reach_cache:
            return self._reach_cache[node]
        dist = {}
        q = deque()
        for name in sorted(self.test_nodes.get(node, ())):
            for sid in self._resolve(name):
                if sid not in dist:
                    dist[sid] = 0
                    q.append(sid)
        while q:
            sid = q.popleft()
            if dist[sid] >= self.p["depth"]:
                continue
            for name in sorted(self.symbols[sid].calls):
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
    def sim(self, item, sid):
        key = (item.idx, sid)
        if key not in self._sim_cache:
            own = sorted(set(item.terms))
            ctx = sorted(set(item.ctx_terms).difference(own))
            cw = self.p["ctx_weight"]
            voc = self.symbols[sid].vocab
            den = sum(self.idf.get(w, 0.0) for w in own) + cw * sum(self.idf.get(w, 0.0) for w in ctx)
            num = (sum(self.idf.get(w, 0.0) for w in own if w in voc)
                   + cw * sum(self.idf.get(w, 0.0) for w in ctx if w in voc))
            s = num / den if den > 0 else 0.0
            self._sim_cache[key] = s if s >= self.p["min_sim"] else 0.0
        return self._sim_cache[key]

    def score(self, item, node, sid, distance):
        symbol = self.symbols[sid]
        local = local_strength(item, self.executed.get((node, sid)), symbol.statements)
        base = self.sim(item, sid)
        score = base
        if (node, sid) in self.executed:
            score = .55 * base + .45 * local
            if (symbol.name == '__init__' and '.' in sid.partition('::')[2]
                    and re.search(r'\b(initial|default|starting)\b', item.text, re.I)):
                owner = sid.rsplit('.', 1)[0].partition('::')[2].split('.')[-1]
                subject = set(terms(owner))
                if subject and subject <= set(item.terms) and re.search(r'\battributes?\b', item.text, re.I):
                    score = max(score, .72)
            paths = self.flows[node, sid]
            if paths:
                flow = max(local_strength(item, lines, symbol.statements) for lines in paths)
                score += .12 * (1 - score) * flow
            # A passing path can still be relevant. Limit the penalty for shared helpers.
            if spec := self.spectrum.get(sid):
                line_score = max((spec['lines'].get(n, {}).get('ochiai', 0)
                                  for n in self.executed[node, sid]), default=0)
                score *= .75 + .15 * spec['ochiai'] + .10 * line_score
        elif node in self.observed:
            # A reached class/constant is an association; prefer statements
            # actually executed to incidental comments elsewhere in a class.
            score *= self.p['decay']
            subject = set(terms(symbol.name))
            if symbol.kind == 'class' and subject and subject <= self.opposed.get(item.idx, set()):
                score = max(score, self.p['decay'])
        return score * self.p['decay'] ** distance

    def reach(self, nodes):
        """{item_idx: r} for a metric made of one or more pytest nodes."""
        r = {}
        for node in nodes:
            for sid, d in self.reached(node).items():
                for it in self.items:
                    v = self.score(it, node, sid, d)
                    if v > r.get(it.idx, 0.0):
                        r[it.idx] = v
        return r

    def explain(self, nodes, item_idx, top=3):
        """Best symbol paths from a metric to one item, for inspection."""
        it = next(i for i in self.items if i.idx == item_idx)
        rows = []
        for node in nodes:
            for sid, d in self.reached(node).items():
                v = self.score(it, node, sid, d)
                if v > 0:
                    shared = sorted((set(it.terms) | set(it.ctx_terms)) & set(self.symbols[sid].vocab),
                                    key=lambda w: (-self.idf.get(w, 0), w))
                    rows.append((round(v, 3), node, sid, d, shared[:6]))
        rows.sort(reverse=True)
        return rows[:top]
