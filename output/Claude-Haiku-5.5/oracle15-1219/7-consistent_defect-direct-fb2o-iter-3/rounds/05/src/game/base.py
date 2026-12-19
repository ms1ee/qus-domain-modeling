"""Shared battle flow for all board games: commands, persistence, undo and forfeit."""
import time

FLUSH_INTERVAL = 5

COMMAND_HELP = (
    "命令说明：\n"
    "  <走法>  落子/走棋（五子棋如 H8，象棋如 b2b4）\n"
    "  u      撤销上一步（仅限最后一步）\n"
    "  t      提示（极小化极大搜索）\n"
    "  f      认输（当前行动方认输）\n"
    "  q      保存并返回主菜单（对局保持未完成状态）\n"
    "  h      显示帮助"
)


class BaseGame:
    GAME_TYPE = ""
    DISPLAY_NAME = ""
    INPUT_HINT = "输入格式错误。"

    def __init__(self, player1, player2, db_manager, config_manager):
        self.player1 = player1
        self.player2 = player2
        self.db_manager = db_manager
        self.config_manager = config_manager
        self.board = self.create_board()
        self.moves = []
        self.turn = 0  # 0 -> player1 to move, 1 -> player2 to move
        self.game_id = None
        self.start_time = None
        self.finished = False
        self.winner = None
        self.result_reason = ""
        self.operation_log = []
        self.undo_available = False
        self._undo_state = None
        self._last_mover = None

    # ----- hooks for subclasses ----------------------------------------------
    def create_board(self):
        raise NotImplementedError

    def _normalize_input(self, text):
        raise NotImplementedError

    def _apply_move(self, token):
        """Validate and apply a normalized move. Returns (ok, message).
        Must set self._last_mover (index of mover) and self._undo_state."""
        raise NotImplementedError

    def _check_result(self):
        """Return None to continue, or (winner_index_or_None, reason)."""
        raise NotImplementedError

    def _undo_board(self):
        raise NotImplementedError

    def _render_board(self):
        raise NotImplementedError

    def _side_label(self, index):
        raise NotImplementedError

    def _tip(self):
        return "该游戏暂不提供提示。"

    # ----- common helpers ----------------------------------------------------
    @property
    def players(self):
        return (self.player1, self.player2)

    def current_player(self):
        return self.players[self.turn]

    def _board_style(self):
        if self.config_manager is None:
            return "standard"
        return self.config_manager.get_board_style()

    def _config_update(self, values):
        if self.config_manager is not None:
            self.config_manager.update(values)

    def _log(self, message):
        entry = f"{time.strftime('%Y-%m-%d %H:%M:%S')} {message}"
        self.operation_log.append(entry)
        if self.config_manager is not None:
            self.config_manager.append_operation_log(f"game={self.game_id} {message}")

    def _status_text(self):
        if self.finished:
            if self.winner is None:
                return f"对局结束：{self.result_reason}，平局。"
            return f"对局结束：{self.result_reason}，胜者：{self.winner.name}。"
        return (f"当前行动方：{self.current_player().name} ({self._side_label(self.turn)})  "
                f"已走 {len(self.moves)} 步")

    # ----- lifecycle ---------------------------------------------------------
    def start(self, start_time=None):
        if self.game_id is not None:
            raise RuntimeError("The battle has already been started.")
        self.start_time = int(time.time() if start_time is None else start_time)
        self.game_id = self.db_manager.create_game_record(
            self.GAME_TYPE, self.player1.player_id, self.player2.player_id, self.start_time
        )
        self._log(f"battle started: {self.player1.name} vs {self.player2.name}")
        self._config_update({"active_game_id": self.game_id, "last_exit_clean": False})

    def resume(self, game_id, start_time, move_tokens):
        """Restore an unfinished battle by replaying its cached moves."""
        if self.game_id is not None:
            raise RuntimeError("The battle has already been started.")
        self.game_id = game_id
        self.start_time = int(start_time)
        self._undo_state = None
        for raw in move_tokens:
            token = self._normalize_input(raw)
            if token is None:
                raise ValueError(f"corrupted move record: {raw}")
            ok, message = self._apply_move(token)
            if not ok:
                raise ValueError(f"illegal cached move {raw}: {message}")
            self.moves.append(token)
        self.undo_available = bool(self.moves) and self._undo_state is not None
        self._log("battle resumed from cached record")
        self._config_update({"active_game_id": self.game_id, "last_exit_clean": False})

    def execute_move(self, text):
        if self.game_id is None:
            raise RuntimeError("The battle has not been started.")
        if self.finished:
            return False, "对局已经结束。"
        token = self._normalize_input(text)
        if token is None:
            return False, self.INPUT_HINT
        ok, message = self._apply_move(token)
        if not ok:
            return False, message
        self.moves.append(token)
        self.undo_available = True
        self._log(f"move {len(self.moves)}: {token}")
        result = self._check_result()
        if result is not None:
            winner_index, reason = result
            self._finish(winner_index, reason)
        elif len(self.moves) % FLUSH_INTERVAL == 0:
            self.flush()
        return True, message

    def undo(self):
        if self.finished:
            return False, "对局已经结束，无法撤销。"
        if not self.undo_available or not self.moves:
            return False, "只能撤销最后一步，且每步只能撤销一次。"
        token = self.moves.pop()
        self._undo_board()
        self.undo_available = False
        self.flush()
        self._log(f"undo: {token}")
        return True, f"已撤销 {token}。"

    def forfeit(self):
        if self.finished:
            return False, "对局已经结束。"
        loser = self.current_player()
        self._log(f"{loser.name} forfeits")
        self._finish(1 - self.turn, "认输")
        return True, f"{loser.name} 认输。"

    def suspend(self):
        if self.game_id is None or self.finished:
            return
        self.flush()
        self._config_update({"active_game_id": self.game_id})
        self._log("battle suspended")

    def flush(self):
        """Cache the current move sequence to the database."""
        if self.game_id is None or self.finished:
            return
        self.db_manager.update_game_progress(self.game_id, len(self.moves), " ".join(self.moves))

    def _finish(self, winner_index, reason):
        winner = None if winner_index is None else self.players[winner_index]
        self.winner = winner
        self.result_reason = reason
        self.finished = True
        self.db_manager.finish_game(
            self.game_id,
            winner.player_id if winner is not None else None,
            int(time.time()),
            len(self.moves),
            " ".join(self.moves),
        )
        self._log(f"battle finished: {reason}, winner={winner.name if winner else 'draw'}")
        self._config_update({"active_game_id": None})

    # ----- interactive loop --------------------------------------------------
    def run(self, input_func=input, output=print):
        """Run the interactive loop. Returns 'finished' or 'suspended'."""
        if self.game_id is None:
            raise RuntimeError("The battle has not been started.")
        output(COMMAND_HELP)
        try:
            while True:
                output(self._render_board())
                output(self._status_text())
                if self.finished:
                    return "finished"
                try:
                    line = input_func("> ")
                except EOFError:
                    line = "q"
                command = (line or "").strip().lower()
                if command == "":
                    continue
                if command == "q":
                    self.suspend()
                    output("对局已保存为未完成状态。")
                    return "suspended"
                if command == "h":
                    output(COMMAND_HELP)
                    continue
                if command == "u":
                    ok, message = self.undo()
                elif command == "t":
                    ok, message = True, self._tip()
                elif command == "f":
                    ok, message = self.forfeit()
                else:
                    ok, message = self.execute_move(line.strip())
                output(message)
        except KeyboardInterrupt:
            self.suspend()
            raise
