"""Real-time battle logging: caches moves and flushes them to the database."""

import time

CACHE_SIZE = 5


class BattleRecorder:
    """Keeps the move list of one battle and flushes it every CACHE_SIZE moves."""

    def __init__(self, db_manager, game_id, cache_size=CACHE_SIZE):
        self.db_manager = db_manager
        self.game_id = game_id
        self.cache_size = max(1, int(cache_size))
        self.tokens = []
        self.pending = 0
        self.last_flush_time = None

    def record(self, token):
        """Append one move; flush when the cache holds cache_size moves."""
        self.tokens.append(token)
        self.pending += 1
        if self.pending >= self.cache_size:
            self.flush()

    def sync(self, tokens):
        """Replace the stored move list (used after undo) and flush immediately."""
        self.tokens = list(tokens)
        self.flush()

    def flush(self):
        self.db_manager.update_game_progress(self.game_id, len(self.tokens), " ".join(self.tokens))
        self.pending = 0
        self.last_flush_time = time.time()

    def finish(self, winner_id, end_time=None):
        self.pending = 0
        self.db_manager.finish_game(
            self.game_id,
            winner_id,
            end_time if end_time is not None else time.time(),
            len(self.tokens),
            " ".join(self.tokens),
        )
        self.last_flush_time = time.time()
