"""Sequential pattern mining (PrefixSpan-style projection) for move sequences."""


def prefixspan(sequences, min_support, max_length=None):
    """Mine frequent sequential patterns.

    sequences: list of sequences (lists or tuples of hashable items).
    min_support: minimum number of sequences that must contain a pattern.
    max_length: optional maximum pattern length.
    Returns a list of (pattern_tuple, support_count).
    """
    if min_support < 1:
        min_support = 1
    results = []

    def _mine(prefix, projected):
        counts = {}
        for idx, pos in projected:
            for item in set(sequences[idx][pos:]):
                counts[item] = counts.get(item, 0) + 1
        for item in sorted(counts, key=str):
            support = counts[item]
            if support < min_support:
                continue
            pattern = prefix + (item,)
            results.append((pattern, support))
            if max_length is not None and len(pattern) >= max_length:
                continue
            new_projected = []
            for idx, pos in projected:
                seq = sequences[idx]
                for j in range(pos, len(seq)):
                    if seq[j] == item:
                        new_projected.append((idx, j + 1))
                        break
            _mine(pattern, new_projected)

    _mine((), [(index, 0) for index in range(len(sequences))])
    return results
