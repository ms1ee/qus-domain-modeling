"""Shared battle engine: input loop, move caching, undo, forfeit and persistence."""

import time

from utils.logger import log_operation

CACHE_INTERVAL = 5
CMD_UNDO = ("undo", "悔棋")
CMD_FORFEIT = ("forfeit", "resign", "认输")
CMD_SAVE = ("save", "exit", "quit", "保存退出", "退出")
CMD_HELP = ("help", "帮助", "?")


class BaseBattle:
    """Common behaviour for a two-player battle.

    Subclasses implement: render_board, side_label, process_input,
    _apply_text (replay one stored move, no output), _restore_last_state.
    Moves are stored as text; index 0 is the first mover (player1).
    """

    GAME_TYPE = ""
    TITLE = ""
    HELP_TEXT = ""

    def __init__(self, player1, player2, db_manager, config_manager):
        self.player1 = player1
        self.player2 = player2
        self.db_manager = db_manager
        self.config_manager = config_manager
        self.game_id = None
        self.start_time = None
        self.moves = []
        self.saved_count = 0
        self.operation_log = []
        self.finished = False
        self.winner = None
        self.result_reason = ""
        self._undo_available = False

    # ----- turn and player helpers -----
    def current_player_index(self):
        return len(self.moves) % 2

    def current_player(self):
        return self.player1 if self.current_player_index() == 0 else self.player2

    def opponent_of(self, player):
        return self.player2 if player.player_id == self.player1.player_id else self.player1

    def _persistent(self):
        return self.db_manager is not None and self.game_id is not None

    def _set_active(self, game_id):
        if self.config_manager is not None:
            self.config_manager.set_active_game_id(game_id)

    def _resolve_style(self, style):
        if style:
            return style
        if self.config_manager is not None:
            return self.config_manager.get_board_style()
        return "standard"

    def _log(self, message):
        self.operation_log.append(f"[{time.strftime('%H:%M:%S')}] {message}")
        log_operation(f"game={self.game_id} {message}")

    # ----- persistence -----
    def start_record(self):
        """Create the database record for this battle."""
        self.start_time = int(time.time())
        if self.db_manager is not None:
            self.game_id = self.db_manager.create_game_record(
                self.GAME_TYPE, self.player1.player_id, self.player2.player_id,
                self.start_time)
        self._set_active(self.game_id)
        self._log(f"开始对局 {self.TITLE}: {self.player1.name} vs {self.player2.name}")

    def resume(self, game_id):
        """Restore an unfinished battle from the database by replaying its moves."""
        if self.db_manager is None:
            return False
        record = self.db_manager.get_game(game_id)
        if (record is None or record["status"] != "unfinished"
                or record["game_type"] != self.GAME_TYPE):
            return False
        texts = self.db_manager.load_moves(game_id)
        self.game_id = game_id
        self.start_time = record["start_time"]
        self.moves = []
        self._undo_available = False
        for text in texts:
            if not self._apply_text(text):
                break
            self.moves.append(text)
        if len(self.moves) != len(texts):
            self.db_manager.clear_move_cache(game_id)
            self.saved_count = 0
            self.flush_cache()
        else:
            self.saved_count = len(self.moves)
        self._undo_available = bool(self.moves)
        self._set_active(game_id)
        self._log("恢复对局")
        return True

    def flush_cache(self):
        """Persist moves that have not yet been written to the move cache."""
        if self._persistent() and self.saved_count < len(self.moves):
            self.db_manager.save_moves(self.game_id, self.saved_count,
                                       self.moves[self.saved_count:])
            self.saved_count = len(self.moves)

    def suspend(self):
        """Save the current battle state so it can be continued later."""
        self.flush_cache()
        self._set_active(self.game_id)
        self._log("对局保存并暂停")

    def _commit_move(self, text):
        mover = self.current_player().name
        self.moves.append(text)
        self._undo_available = True
        self._log(f"第{len(self.moves)}手 {mover} {text}")
        if self._persistent() and len(self.moves) - self.saved_count >= CACHE_INTERVAL:
            self.flush_cache()

    def _finish(self, winner, reason):
        self.finished = True
        self.winner = winner
        self.result_reason = reason
        if self._persistent():
            self.db_manager.finish_game(
                self.game_id,
                winner.player_id if winner is not None else None,
                int(time.time()),
                len(self.moves),
                list(self.moves),
                reason,
            )
            self.db_manager.clear_move_cache(self.game_id)
            self.saved_count = len(self.moves)
        self._set_active(None)
        self._log(f"对局结束: {reason}")

    # ----- commands -----
    def undo(self):
        """Undo only the last move. Returns an error message or None."""
        if self.finished:
            return "对局已结束，无法悔棋"
        if not self._undo_available or not self.moves:
            return "只能撤销最后一步棋"
        self._restore_last_state()
        self.moves.pop()
        self._undo_available = False
        if self._persistent() and self.saved_count > len(self.moves):
            self.db_manager.delete_move(self.game_id, len(self.moves))
            self.saved_count = len(self.moves)
        self._log("悔棋（撤销最后一步）")
        return None

    def forfeit(self):
        """Current player concedes. Returns an error message or None."""
        if self.finished:
            return "对局已结束"
        loser = self.current_player()
        winner = self.opponent_of(loser)
        self._finish(winner, f"{loser.name} 认输，{winner.name} 获胜")
        return None

    # ----- display and input loop -----
    def show(self):
        print(self.render_board())
        print(f"第 {len(self.moves) + 1} 手 | 轮到: {self.current_player().name}"
              f"（{self.side_label()}）")

    def _print_result(self):
        print(f"对局结束: {self.result_reason}")
        if self.winner is not None:
            print(f"胜者: {self.winner.name}")
        else:
            print("结果: 和棋")

    def run(self):
        """Interactive loop. Returns 'finished' or 'suspended'."""
        if self.finished:
            self._print_result()
            return "finished"
        if self.game_id is None:
            self.start_record()
        print(f"\n=== {self.TITLE}: {self.player1.name}（先手） vs {self.player2.name} ===")
        print(self.HELP_TEXT)
        while not self.finished:
            self.show()
            try:
                text = input(f"{self.current_player().name} 请输入> ").strip()
            except (EOFError, KeyboardInterrupt):
                print()
                text = "save"
            if not text:
                continue
            low = text.lower()
            if low in CMD_SAVE:
                self.suspend()
                print("对局已保存，可通过“继续对局”恢复。")
                return "suspended"
            if low in CMD_UNDO:
                error = self.undo()
            elif low in CMD_FORFEIT:
                error = self.forfeit()
            elif low in CMD_HELP:
                print(self.HELP_TEXT)
                continue
            else:
                error = self.process_input(text)
            if error:
                print(f"【错误】{error}")
        self.show()
        self._print_result()
        return "finished"

    # ----- subclass hooks -----
    def render_board(self, style=None):
        raise NotImplementedError

    def side_label(self):
        raise NotImplementedError

    def process_input(self, text):
        raise NotImplementedError

    def _apply_text(self, text):
        raise NotImplementedError

    def _restore_last_state(self):
        raise NotImplementedError
