"""Real-time battle logging: batched persistence every 5 moves plus recovery checkpoints."""
from __future__ import annotations

import json
import time


class BattleRecorder:
    """Keeps the in-memory move list in sync with the database."""

    FLUSH_INTERVAL = 5

    def __init__(self, db_manager):
        self.db = db_manager
        self.game_id = None
        self.entries = []   # list of (token, color)
        self.flushed = 0    # number of entries already persisted

    def create(self, game_type, player1_id, player2_id):
        self.game_id = self.db.create_game_record(game_type, player1_id, player2_id, time.time())
        self.entries = []
        self.flushed = 0
        self.log_operation("start", f"{game_type} battle started")
        self.checkpoint()
        return self.game_id

    def load(self, game_id):
        """Recover entries from the latest checkpoint (or move log as fallback)."""
        entries = None
        checkpoint = self.db.get_latest_checkpoint(game_id)
        if checkpoint is not None:
            try:
                entries = [(str(t), str(c)) for t, c in json.loads(checkpoint["snapshot"])]
            except (ValueError, TypeError):
                entries = None
        if entries is None:
            entries = [(row["coordinate"], row["player_color"])
                       for row in self.db.get_active_moves(game_id)]
        self.game_id = game_id
        self.entries = list(entries)
        self.flushed = len(self.entries)
        self.db.discard_moves_after(game_id, len(self.entries))
        self.log_operation("recover", f"recovered {len(self.entries)} moves")
        return list(self.entries)

    def record(self, token, color):
        self.entries.append((token, color))
        if len(self.entries) % self.FLUSH_INTERVAL == 0:
            self.flush()

    def retract(self):
        if not self.entries:
            return None
        count = len(self.entries)
        last = self.entries.pop()
        if self.flushed >= count:
            self.db.mark_move_undone(self.game_id, count)
            self.flushed = count - 1
        self.checkpoint()
        return last

    def flush(self):
        if self.game_id is None:
            return
        for index in range(self.flushed, len(self.entries)):
            token, color = self.entries[index]
            self.db.add_move(self.game_id, index + 1, token, color, time.time())
        self.flushed = len(self.entries)
        self.checkpoint()

    def checkpoint(self):
        if self.game_id is None:
            return
        snapshot = json.dumps([[t, c] for t, c in self.entries], ensure_ascii=False)
        self.db.save_checkpoint(self.game_id, len(self.entries), snapshot)

    def log_operation(self, operation_type, description):
        if self.game_id is None:
            return
        self.db.add_operation_log(self.game_id, operation_type, description, time.time())

    def suspend(self):
        if self.game_id is None:
            return
        self.log_operation("suspend", "battle saved and suspended")
        self.flush()

    def finish(self, winner_id, label):
        if self.game_id is None:
            return
        self.flush()
        sequence = ";".join(token for token, _ in self.entries)
        self.db.finish_game(self.game_id, winner_id, time.time(), len(self.entries), sequence)
        self.db.set_result_label(self.game_id, label)
        self.log_operation("finish", label)
