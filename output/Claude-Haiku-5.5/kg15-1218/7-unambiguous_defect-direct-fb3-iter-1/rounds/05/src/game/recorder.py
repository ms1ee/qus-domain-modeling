"""Battle data recording: cached move logging, operation log and recovery state."""

import time

from utils.config import CACHE_INTERVAL

ACTIVE_GAME_KEY = "active_game_id"


class BattleRecorder:
    """Persists a battle. Moves are flushed to the database every `cache_interval` moves,
    so an abnormal exit loses at most cache_interval - 1 moves."""

    def __init__(self, db_manager, game_type, player1_id, player2_id,
                 cache_interval=CACHE_INTERVAL):
        self.db = db_manager
        self.game_type = game_type
        self.player1_id = player1_id
        self.player2_id = player2_id
        self.cache_interval = cache_interval
        self.game_id = None
        self.moves = []
        self.flushed_count = 0
        self.finished = False

    def start(self, start_time=None):
        ts = int(start_time if start_time is not None else time.time())
        self.game_id = self.db.create_game_record(
            self.game_type, self.player1_id, self.player2_id, ts)
        self.db.set_state(ACTIVE_GAME_KEY, str(self.game_id))
        self.log("开始对局", self.game_type)
        return self.game_id

    def attach(self, game_id, moves):
        self.game_id = game_id
        self.moves = list(moves)
        self.flushed_count = len(self.moves)
        self.db.set_state(ACTIVE_GAME_KEY, str(game_id))
        self.log("恢复对局", f"从第{len(self.moves)}步恢复")

    def record_move(self, move_text):
        self.moves.append(move_text)
        if len(self.moves) - self.flushed_count >= self.cache_interval:
            self.flush()

    def remove_last_move(self):
        if not self.moves:
            return None
        text = self.moves.pop()
        self.flush()
        return text

    def flush(self):
        if self.game_id is None or self.finished:
            return
        self.db.update_game_moves(self.game_id, len(self.moves), ",".join(self.moves))
        self.flushed_count = len(self.moves)

    def log(self, operation, detail=""):
        if self.game_id is None:
            return
        self.db.log_operation(self.game_id, operation, detail, int(time.time()))

    def suspend(self):
        """Save pending moves and keep the battle resumable."""
        if self.finished:
            return
        self.flush()
        self.log("暂存退出", f"共{len(self.moves)}步")

    def finish(self, winner_id, result_type):
        if self.game_id is None or self.finished:
            return
        self.log("对局结束", str(result_type))
        self.db.finish_game(self.game_id, winner_id, int(time.time()),
                            len(self.moves), ",".join(self.moves), result_type)
        self.finished = True
        self.flushed_count = len(self.moves)
        self.db.delete_state(ACTIVE_GAME_KEY)
