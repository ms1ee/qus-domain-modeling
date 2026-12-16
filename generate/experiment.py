"""Shared validation of experiment conditions before any model work."""

DEFAULT_SEED_BASE = 42
DEFAULT_FEEDBACK_LEVEL = 1
TEST_TIMEZONE = 'UTC'  # Only the isolated pytest subprocess gets this TZ.
SUPPORTED_FEEDBACK_LEVELS = (0, 1, 2, 3, 4)
KG_POLICY = 'pg-3665973-code-repair-v8'
DIAGNOSTIC_POLICY = 'public-code-and-edit-history-v1'
SHARED_POLICY = 'neutral-initial-v2'
FEEDBACK_HELP = ('0: initial evaluation only, keeping output retries; 1: score (default); '
                 '2: score and item outcomes; 3: level 2 plus provenance for code repair; '
                 '4: detailed failures. Levels 1-3 share code diagnostics. Levels 1-4 include filtered repair history.')
# llama.cpp reserves UINT32_MAX for a fresh random seed, not a fixed seed.
MAX_SEED = 2**32 - 2


def validate_feedback_level(level):
    if type(level) is not int or level not in SUPPORTED_FEEDBACK_LEVELS:
        raise ValueError('feedback_level must be 0, 1, 2, 3, or 4')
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
