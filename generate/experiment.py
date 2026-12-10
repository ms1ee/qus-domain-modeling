"""Shared validation of experiment conditions before any model work."""

DEFAULT_SEED_BASE = 42
DEFAULT_FEEDBACK_LEVEL = 1
SUPPORTED_FEEDBACK_LEVELS = (0, 1, 2, 4)
# llama.cpp reserves UINT32_MAX for a fresh random seed, not a fixed seed.
MAX_SEED = 2**32 - 2


def validate_feedback_level(level):
    if type(level) is int and level == 3:
        raise ValueError('feedback_level 3 is reserved for Level 2 + KG and is not implemented yet; '
                         'use 4 for detailed failures')
    if type(level) is not int or level not in SUPPORTED_FEEDBACK_LEVELS:
        raise ValueError('feedback_level must be 0, 1, 2, or 4 (3 is reserved for Level 2 + KG)')
    return level


def effective_max_repairs(max_repairs, feedback_level):
    """Level 0 allows output retries, but never test-directed code repair."""
    validate_feedback_level(feedback_level)
    if not 0 <= max_repairs <= 30:
        raise ValueError('max_repairs must be between 0 and 30')
    return 0 if feedback_level == 0 else max_repairs


def iteration_seed(base, index):
    if (type(base) is not int or type(index) is not int or index < 0
            or not 0 <= base <= MAX_SEED or base + index > MAX_SEED):
        raise ValueError('seed base and every repetition seed must be integers between 0 and 4294967294; '
                         '4294967295 is reserved for random seeding')
    return base + index


def seed_schedule(base, count):
    if type(count) is not int or count < 1:
        raise ValueError('seed schedule requires a positive iteration count')
    iteration_seed(base, count - 1)
    return list(range(base, base + count))
