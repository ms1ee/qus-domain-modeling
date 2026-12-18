"""Frequent sequential pattern mining (PrefixSpan, SPMF-style projected databases)."""


def prefixspan(sequences, min_support, max_len=None):
    """Mine frequent sequential patterns.

    sequences: iterable of sequences of hashable items (e.g. move tokens).
    min_support: minimum number of sequences that must contain a pattern.
    max_len: optional maximum pattern length.
    Returns a list of (pattern_tuple, support) tuples.
    """
    if min_support < 1:
        raise ValueError("min_support must be at least 1")
    seqs = [list(seq) for seq in sequences]
    results = []

    def _grow(prefix, projected):
        candidates = {}
        for idx, pos in projected:
            seq = seqs[idx]
            first_seen = {}
            for j in range(pos, len(seq)):
                first_seen.setdefault(seq[j], j)
            for item, j in first_seen.items():
                candidates.setdefault(item, []).append((idx, j + 1))
        for item in sorted(candidates, key=str):
            proj = candidates[item]
            support = len({idx for idx, _ in proj})
            if support < min_support:
                continue
            pattern = prefix + (item,)
            results.append((pattern, support))
            if max_len is None or len(pattern) < max_len:
                _grow(pattern, proj)

    _grow((), [(i, 0) for i in range(len(seqs))])
    return results
