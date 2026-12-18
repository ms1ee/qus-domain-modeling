"""Shared battle-session logic: move history, recovery cache, undo, forfeit and the game loop."""

import time

DEFAULT_FLUSH_INTERVAL = 5


class BaseBattle:
    """Common behaviour for all board game battles.

    Subclasses implement: render, _try_move, _restore, invalid_input_message,
    side_label and optionally _after_move, _pre_checks, _extra_command, help_text.
    """

    def __init__(self, player1, player2, db_manager, config_manager, game_type):
        if player1 is None or player2 is None:
            raise ValueError("two players are required")
        if player1.player_id == player2.player_id:
            raise ValueError("the two players must be different")
        self.player1 = player1
        self.player2 = player2
        self.db = db_manager
        self.config = config_manager
        self.game_type = game_type
        self.board = None
        self.game_id = None
        self.status = "created"
        self.start_time = None
        self.end_time = None
        self.current_index = 0          # 0 = player1 moves first
        self.moves = []                 # normalized notations, in order
        self.history = []               # (notation, undo_info) pairs
        self.winner_index = None
        self.victory_result = None
        self.game_over = False
        self._can_undo = False
        self._flushed_count = 0
        self.flush_interval = self._config_value("flush_interval", DEFAULT_FLUSH_INTERVAL)

    # ----------------------------------------------------------- helpers
    def _config_value(self, name, default):
        if self.config is None:
            return default
        return getattr(self.config, name, default)

    def _style(self):
        return self._config_value("display_style", "standard")

    def player_at(self, index):
        return self.player1 if index == 0 else self.player2

    @property
    def current_player(self):
        return self.player_at(self.current_index)

    def _log(self, action, details=""):
        if self.game_id is not None:
            self.db.add_operation_log(self.game_id, action, details)

    # ------------------------------------------------------- lifecycle
    def start(self):
        """Create the battle record in the database. Idempotent."""
        if self.game_id is not None:
            return self.game_id
        self.start_time = time.time()
        self.game_id = self.db.create_game_record(
            self.game_type, self.player1.player_id, self.player2.player_id, self.start_time
        )
        self.status = "ongoing"
        self._log("start", f"{self.player1.player_id} vs {self.player2.player_id}")
        self.flush_cache()
        return self.game_id

    def resume(self, game_id, notations):
        """Rebuild the position from cached notations and attach to an existing battle."""
        battle = self.db.get_battle(game_id)
        if battle is None:
            raise ValueError(f"battle {game_id} does not exist")
        self.start_time = battle["start_time"]
        for notation in notations:
            if not self.apply_move(notation):
                raise ValueError(f"cached move {notation!r} cannot be replayed")
        self.game_id = game_id
        self._flushed_count = len(self.moves)
        self.status = "ongoing"
        self._log("resume", f"{len(self.moves)} moves restored from cache")
        return self

    def suspend(self):
        """Persist all pending moves so the battle can be continued later."""
        self.flush_cache()
        if self.status != "finished":
            self.status = "ongoing"
        self._log("suspend", f"{len(self.moves)} moves cached")

    def flush_cache(self):
        """Write moves not yet persisted to the recovery cache."""
        if self.game_id is None:
            return
        pending = [(i + 1, self.moves[i]) for i in range(self._flushed_count, len(self.moves))]
        if pending:
            self.db.save_move_batch(self.game_id, pending)
            self._flushed_count = len(self.moves)

    def finish(self, winner_index, victory_result=None):
        """Finish the battle, store its result and key move sequence."""
        if self.status == "finished":
            return
        self.winner_index = winner_index
        self.victory_result = victory_result or ("draw" if winner_index is None else "win")
        self.game_over = True
        if self.game_id is None:
            self.start()
        self.end_time = time.time()
        winner_id = None if winner_index is None else self.player_at(winner_index).player_id
        self._log("finish", self.victory_result)
        self.db.finish_game(
            self.game_id, winner_id, self.end_time, len(self.moves),
            ";".join(self.moves), self.victory_result,
        )
        self.status = "finished"

    def forfeit(self, player_index):
        """The given player gives up; the opponent wins."""
        self._log("forfeit", f"player index {player_index}")
        self.finish(1 - player_index, "forfeit")

    # ---------------------------------------------------------- moves
    def apply_move(self, notation):
        """Validate and play a move. Returns True when the move was accepted."""
        mover = self.current_index
        result = self._try_move(notation)
        if result is None:
            return False
        normalized, info = result
        self.history.append((normalized, info))
        self.moves.append(normalized)
        self.current_index ^= 1
        self._can_undo = True
        self._after_move(mover, info)
        if self.game_id is not None and len(self.moves) % self.flush_interval == 0:
            self.flush_cache()
        return True

    def _pop_last(self):
        notation, info = self.history.pop()
        self.moves.pop()
        self.current_index ^= 1
        self._restore(info)
        return notation, info

    def undo(self):
        """Undo only the most recent move. Returns True on success."""
        if not self._can_undo or not self.history:
            return False
        notation, _ = self._pop_last()
        self._can_undo = False
        self.game_over = False
        self.winner_index = None
        self.victory_result = None
        if self.game_id is not None and self._flushed_count > len(self.moves):
            self._flushed_count = len(self.moves)
            self.db.truncate_moves(self.game_id, len(self.moves))
        self._log("undo", notation)
        return True

    # ----------------------------------------------------- game loop
    def result_message(self):
        if self.winner_index is None:
            return f"对局结束：平局（{self.victory_result}）"
        winner = self.player_at(self.winner_index)
        return f"对局结束：{winner.name} 获胜（{self.victory_result}）"

    def run(self, input_func=input, output_func=print):
        """Interactive loop. Returns 'finished' or 'suspended'."""
        if self.game_id is None:
            self.start()
        if self.status != "finished":
            self.status = "ongoing"
        while True:
            if self.game_over:
                self.finish(self.winner_index, self.victory_result)
                output_func(self.render())
                output_func(self.result_message())
                return "finished"
            output_func(self.render())
            for message in self._pre_checks():
                output_func(message)
            output_func(f"当前回合：{self.current_player.name}（{self.side_label(self.current_index)}）")
            try:
                raw = input_func("请输入指令（help 查看帮助）> ")
            except EOFError:
                self.suspend()
                return "suspended"
            command = (raw or "").strip()
            lower = command.lower()
            if not command:
                continue
            if lower in ("exit", "e", "save"):
                self.suspend()
                output_func("对局已暂存，可在 Continue Battle 中继续。")
                return "suspended"
            if lower in ("undo", "u"):
                output_func("已悔棋一步。" if self.undo() else "当前无法悔棋（只能撤销最近一步）。")
                continue
            if lower in ("forfeit", "giveup", "q"):
                self.forfeit(self.current_index)
                output_func(self.result_message())
                return "finished"
            if lower in ("help", "h"):
                output_func(self.help_text())
                continue
            if self._extra_command(lower, output_func):
                continue
            if not self.apply_move(command):
                output_func(self.invalid_input_message(command))

    # ----------------------------------------------- subclass hooks
    def render(self):
        raise NotImplementedError

    def _try_move(self, notation):
        """Return (normalized_notation, undo_info) if legal and applied to board, else None."""
        raise NotImplementedError

    def _restore(self, info):
        raise NotImplementedError

    def _after_move(self, mover, info):
        return None

    def _pre_checks(self):
        return []

    def _extra_command(self, lower, output_func):
        return False

    def invalid_input_message(self, command):
        return "输入无效，请重新输入。"

    def side_label(self, index):
        return ""

    def help_text(self):
        return "输入走法，undo 悔棋一步，forfeit 认输，exit 暂存并返回菜单。"
