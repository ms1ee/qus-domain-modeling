"""Shared battle-session behaviour: lifecycle, persistence, snapshots and operation logs."""
import json
import time

CACHE_INTERVAL = 5


class BaseGame:
    """Common logic for Gomoku and Xiangqi battles.

    Constructing a game never starts it and never reads input.
    """

    GAME_TYPE = ""

    def __init__(self, player1, player2, db_manager, config_manager):
        self.player1 = player1
        self.player2 = player2
        self.db_manager = db_manager
        self.config_manager = config_manager
        self.game_id = None
        self.start_time = None
        self.end_time = None
        self.finished = False
        self.winner = None
        self.operation_log = []

    # ---------------- lifecycle ----------------
    def start(self):
        if self.game_id is None:
            self.start_time = time.time()
            self.game_id = self.db_manager.create_game_record(
                self.GAME_TYPE, self.player1.player_id, self.player2.player_id,
                self.start_time,
            )
            self.log_operation("START", "对局开始")
        return self.game_id

    def resume(self, game_id, snapshot=None):
        """Restore an unfinished battle from its latest snapshot (replaying its moves)."""
        self.game_id = game_id
        record = self.db_manager.get_game(game_id)
        if record is not None:
            self.start_time = record["start_time"]
        if snapshot is not None:
            self._restore_state(json.loads(snapshot["serialized_state"]))
        self.log_operation("RESUME", f"恢复对局，当前共 {self.move_count()} 步")

    def finish(self, winner):
        """Finish the battle. winner is a Player or None for a draw."""
        if self.finished:
            return
        self.start()
        self.finished = True
        self.winner = winner
        self.end_time = time.time()
        winner_id = winner.player_id if winner is not None else None
        self.db_manager.finish_game(
            self.game_id, winner_id, self.end_time, self.move_count(),
            " ".join(self.move_tokens()),
        )
        if winner is not None:
            self.log_operation("FINISH", f"胜者：{winner.name}")
        else:
            self.log_operation("FINISH", "和棋")

    def forfeit(self):
        mover = self.current_player()
        winner = self.opponent_of(mover)
        self.log_operation("FORFEIT", f"{mover.name} 认输")
        self.finish(winner)

    def suspend(self):
        """Save the battle state so it can be continued later."""
        self.start()
        self.save_snapshot()
        self.log_operation("SUSPEND", f"保存并退出，当前 {self.move_count()} 步")

    # ---------------- persistence ----------------
    def log_operation(self, operation_type, description):
        timestamp = time.time()
        self.operation_log.append((operation_type, timestamp, description))
        if self.game_id is not None:
            self.db_manager.add_operation_log(
                self.game_id, operation_type, description, timestamp)

    def save_snapshot(self):
        if self.game_id is None:
            return None
        state = json.dumps({"moves": self._serialize_moves()}, ensure_ascii=False)
        return self.db_manager.save_snapshot(self.game_id, self.move_count(), state)

    def _cache_if_needed(self):
        count = self.move_count()
        if count > 0 and count % CACHE_INTERVAL == 0:
            self.save_snapshot()
            self.log_operation("CACHE", f"已缓存第 {count} 步快照")

    # ---------------- helpers ----------------
    def opponent_of(self, player):
        if player.player_id == self.player1.player_id:
            return self.player2
        return self.player1

    def _display_style(self):
        if self.config_manager is None:
            return "standard"
        return self.config_manager.get_display_style()

    def show_board(self):
        print(self.render_board(self._display_style()))

    # ---------------- hooks for subclasses ----------------
    def move_count(self):
        return len(self.moves)

    def move_tokens(self):
        raise NotImplementedError

    def current_player(self):
        raise NotImplementedError

    def render_board(self, style):
        raise NotImplementedError

    def play(self):
        raise NotImplementedError

    def _serialize_moves(self):
        raise NotImplementedError

    def _restore_state(self, state):
        raise NotImplementedError
