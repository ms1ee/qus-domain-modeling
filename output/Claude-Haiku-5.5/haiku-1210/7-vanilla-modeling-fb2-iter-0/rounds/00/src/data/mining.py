"""Sequential pattern mining over move sequences (SPMF-style support counting)."""
from collections import Counter


def mine_frequent_patterns(sequences, max_length=3, min_support=2):
    """Find frequent contiguous subsequences.

    sequences: iterable of lists of tokens (one list per battle).
    Each pattern is counted at most once per sequence (sequence-level support).
    Returns a list of (tuple_pattern, support) sorted by support desc, length desc.
    """
    support = Counter()
    for seq in sequences:
        n = len(seq)
        seen = set()
        for length in range(1, min(max_length, n) + 1):
            for start in range(0, n - length + 1):
                seen.add(tuple(seq[start:start + length]))
        support.update(seen)
    results = [(pattern, count) for pattern, count in support.items() if count >= min_support]
    results.sort(key=lambda item: (-item[1], -len(item[0]), item[0]))
    return results
