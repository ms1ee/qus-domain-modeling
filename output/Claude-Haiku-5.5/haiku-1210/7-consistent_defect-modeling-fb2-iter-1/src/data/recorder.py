"""Battle recorder: links a running game with the database and the log cache."""
import time

from data.cache import BattleLogCache


class BattleRecorder:
    """Creates, resumes, updates and finishes a battle record."""

    def __init__(self, db_manager, batch_size=5):
        self.db_manager = db_manager
        self.batch_size = batch_size
        self.game_id = None
        self.cache = None
        self.moves = []  # list of (seq, move_text) for active (non-undone) moves
        self.next_seq = 1

    def _attach_cache(self):
        self.cache = BattleLogCache(self.db_manager, self.game_id, self.batch_size)

    def start(self, game_type, player1_id, player2_id, start_time=None):
        if start_time is None:
            start_time = time.time()
        self.game_id = self.db_manager.create_game_record(
            game_type, player1_id, player2_id, start_time
        )
        self.moves = []
        self.next_seq = 1
        self._attach_cache()
        return self.game_id

    def resume(self, game_id):
        """Load an unfinished battle. Returns the active move texts in order."""
        rows = self.db_manager.get_moves(game_id, include_undone=True)
        self.game_id = game_id
        self.moves = []
        self.next_seq = 1
        for row in rows:
            self.next_seq = max(self.next_seq, row["seq"] + 1)
            if not row["is_undone"]:
                self.moves.append((row["seq"], row["move_text"]))
        self._attach_cache()
        self.cache.last_flushed_move_number = rows[-1]["seq"] if rows else 0
        return [text for _, text in self.moves]

    def append(self, move_text):
        seq = self.next_seq
        self.next_seq += 1
        self.moves.append((seq, move_text))
        self.cache.add(seq, move_text, time.time())
        return seq

    def undo_last(self):
        if not self.moves:
            return None
        seq, text = self.moves.pop()
        if not self.cache.discard(seq):
            self.db_manager.mark_move_undone(self.game_id, seq)
        self.log("undo", f"撤销第{seq}步 {text}")
        return text

    def move_texts(self):
        return [text for _, text in self.moves]

    def total_moves(self):
        return len(self.moves)

    def log(self, operation_type, detail=""):
        self.db_manager.add_operation_log(self.game_id, operation_type, time.time(), detail)

    def flush(self):
        self.cache.flush()

    def finish(self, winner_id, end_time=None):
        self.cache.flush()
        if end_time is None:
            end_time = time.time()
        self.db_manager.finish_game(
            self.game_id, winner_id, end_time, len(self.moves), self.move_texts()
        )
        self.log("finish", f"对局结束, 胜者ID: {winner_id or '平局'}")

    def suspend(self):
        self.cache.flush()
        self.log("suspend", "保存未完成对局")
