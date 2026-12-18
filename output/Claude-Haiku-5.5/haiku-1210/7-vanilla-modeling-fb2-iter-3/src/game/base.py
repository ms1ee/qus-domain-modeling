"""Shared battle-session logic: persistence, move cache, undo bookkeeping and recovery."""

import time

DEFAULT_CACHE_INTERVAL = 5


class BaseBattle:
    """Common behaviour for both board games.

    Subclasses implement: _is_valid_move, _place, _revert, token_of, _replay_token,
    _play and _show_status.
    The first player (player1) always moves first.
    """

    GAME_TYPE = ""
    TITLE = ""

    def __init__(self, player1, player2, db_manager, config_manager):
        self.player1 = player1
        self.player2 = player2
        self.db_manager = db_manager
        self.config_manager = config_manager
        self.game_id = None
        self.start_time = None
        self.history = []
        self.finished = False
        self.result = None
        self.winner = None
        self.undo_available = False
        self.pending_moves = 0
        interval = self._config_value("cache_interval", DEFAULT_CACHE_INTERVAL)
        try:
            self.cache_interval = max(1, int(interval))
        except (TypeError, ValueError):
            self.cache_interval = DEFAULT_CACHE_INTERVAL

    # ----------------------------------------------------------- basics
    def _config_value(self, key, default):
        if self.config_manager is None:
            return default
        return self.config_manager.get(key, default)

    def display_style(self):
        style = self._config_value("display_style", "standard")
        return style if style in ("compact", "standard", "expanded") else "standard"

    def current_player(self):
        return self.player1 if len(self.history) % 2 == 0 else self.player2

    def opponent_of(self, player):
        if player.player_id == self.player1.player_id:
            return self.player2
        return self.player1

    def move_string(self):
        return " ".join(self.token_of(rec) for rec in self.history)

    # ------------------------------------------------------- persistence
    def _begin(self):
        self.start_time = int(time.time())
        self.game_id = self.db_manager.create_game_record(
            self.GAME_TYPE,
            self.player1.player_id,
            self.player2.player_id,
            self.start_time,
        )
        self._log("START", f"{self.player1.name} vs {self.player2.name}")

    def _attach(self, record):
        self.game_id = int(record["game_id"])
        self.start_time = record.get("start_time")

    def _log(self, operation, detail=""):
        if self.game_id is not None and self.db_manager is not None:
            self.db_manager.add_operation_log(self.game_id, operation, detail)

    def _flush(self, force=False):
        """Write the move cache to the database (every `cache_interval` moves or when forced)."""
        if self.game_id is None or self.finished:
            return
        if not force and self.pending_moves < self.cache_interval:
            return
        self.db_manager.update_game_progress(
            self.game_id, len(self.history), self.move_string(), int(time.time())
        )
        self.pending_moves = 0

    def _note_move(self):
        self.pending_moves += 1
        self._flush()

    def _finish(self, winner, result):
        self.finished = True
        self.winner = winner
        self.result = result
        winner_id = winner.player_id if winner is not None else None
        self.db_manager.finish_game(
            self.game_id, winner_id, int(time.time()), len(self.history), self.move_string()
        )
        self.db_manager.set_victory_result(self.game_id, result)
        self.pending_moves = 0
        winner_name = winner.name if winner is not None else "无"
        self._log("FINISH", f"result={result} winner={winner_name}")
        return result

    def _suspend(self):
        self._flush(force=True)
        self._log("SUSPEND", "玩家暂存退出")
        print("对局已暂存，可在主菜单中选择“继续对局”恢复。")
        return "suspended"

    def _guarded(self, loop):
        """Run the game loop; on any abnormal exit flush the move cache first."""
        try:
            return loop()
        except BaseException:
            if not self.finished:
                try:
                    self._flush(force=True)
                    self._log("INTERRUPT", "异常退出，已写入缓存的走法数据")
                except Exception:
                    pass
            raise

    # ------------------------------------------------------------ undo
    def _undo(self):
        if not self.history:
            print("当前没有可以悔的棋。")
            return
        if not self.undo_available:
            print("只能悔棋一步（撤销最后一手），且不能连续悔棋。")
            return
        record = self.history.pop()
        self._revert(record)
        self.undo_available = False
        self._log("UNDO", f"撤销 {self.token_of(record)}")
        self._flush(force=True)
        print("已悔棋，请重新走子。")

    # ------------------------------------------------------- lifecycle
    def start(self):
        """Start a brand-new battle and run it until it ends or is suspended."""
        self._begin()
        return self._guarded(self._play)

    def resume(self, record):
        """Restore an unfinished battle from its database record and continue it."""
        self._attach(record)
        for token in (record.get("move_sequence") or "").split():
            self._replay_token(token)
        self.undo_available = False
        self.pending_moves = 0
        self._log("RESUME", f"恢复对局，已有 {len(self.history)} 步")
        print(f"已恢复对局 #{self.game_id}，当前共 {len(self.history)} 步。")
        return self._guarded(self._play)

    # --------------------------------------------- subclass hooks (abstract)
    def _revert(self, record):
        raise NotImplementedError

    def token_of(self, record):
        raise NotImplementedError

    def _replay_token(self, token):
        raise NotImplementedError

    def _play(self):
        raise NotImplementedError
