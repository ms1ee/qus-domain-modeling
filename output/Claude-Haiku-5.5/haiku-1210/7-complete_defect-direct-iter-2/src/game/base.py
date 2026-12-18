"""Shared battle-session logic: recording, caching, undo, forfeit and the input loop."""

import time

from utils.config import STYLE_EXTRA_SPACING

FLUSH_INTERVAL = 5

HELP_TEXT = (
    "可用指令：\n"
    "  <走法>        落子 / 走棋（格式见上方提示）\n"
    "  undo / 悔棋    悔上一步棋（仅限最近一步）\n"
    "  forfeit / 认输 认输并结束对局\n"
    "  hint / 提示    获取走法提示（仅中国象棋）\n"
    "  board / 棋盘   重新显示棋盘\n"
    "  exit / 退出    保存并返回主菜单（对局可稍后继续）"
)


class MoveRecord:
    """One move in the battle history."""

    __slots__ = ("text", "token", "player_index")

    def __init__(self, text, token, player_index):
        self.text = text
        self.token = token
        self.player_index = player_index


class BattleSession:
    """Base class for two-player board game battles.

    Subclasses implement the rule-specific hooks:
      render(), _normalize(text), _execute(canonical), _undo_execute(token),
      _check_outcome(mover_index, token), and optionally show_hint().
    """

    GAME_TYPE = ""
    PLAYER_SYMBOLS = ("", "")
    MOVE_FORMAT_HELP = ""

    def __init__(self, player1, player2, db_manager, config_manager):
        self.player1 = player1
        self.player2 = player2
        self.players = (player1, player2)
        self.db_manager = db_manager
        self.config_manager = config_manager
        self.game_id = None
        self.start_time = None
        self.end_time = None
        self.history = []
        self.current_index = 0          # 0 = player1 to move, 1 = player2 to move
        self.finished = False
        self.winner_index = None
        self.result_type = None
        self.can_undo = False
        self._flushed = 0               # number of history entries already cached in DB

    # ---------------------------------------------------------- hooks
    def render(self):
        raise NotImplementedError

    def _normalize(self, text):
        """Return (canonical_text, error_message)."""
        raise NotImplementedError

    def _execute(self, canonical):
        """Apply a canonical move for the side to move.

        Returns (ok, message, token). Must not toggle the side to move.
        """
        raise NotImplementedError

    def _undo_execute(self, token):
        raise NotImplementedError

    def _check_outcome(self, mover_index, token):
        """Return ('win', winner_index), ('draw', None) or None."""
        raise NotImplementedError

    def show_hint(self):
        return False, "当前对局暂不提供提示功能。"

    # --------------------------------------------------------- helpers
    def extra_spacing(self):
        style = "standard"
        if self.config_manager is not None:
            style = self.config_manager.get_board_style()
        return STYLE_EXTRA_SPACING.get(style, 1)

    def current_player(self):
        return self.players[self.current_index]

    def status_line(self):
        player = self.current_player()
        symbol = self.PLAYER_SYMBOLS[self.current_index]
        return f"当前轮到：{player.name}（{symbol}）"

    def result_message(self):
        if self.result_type == "draw" or self.winner_index is None:
            return "对局结束：和棋。"
        winner = self.players[self.winner_index]
        if self.result_type == "forfeit":
            return f"对局结束：对方认输，{winner.name} 获胜。"
        return f"对局结束：{winner.name} 获胜！"

    def _sequence_text(self):
        return " ".join(record.text for record in self.history)

    def _log(self, operation, detail=""):
        if self.game_id is not None and self.db_manager is not None:
            self.db_manager.log_operation(self.game_id, operation, detail)

    # ------------------------------------------------------- lifecycle
    def start(self):
        """Create the battle record in the database (does not read input)."""
        if self.game_id is not None:
            return self.game_id
        self.start_time = int(time.time())
        self.game_id = self.db_manager.create_game_record(
            self.GAME_TYPE,
            self.player1.player_id,
            self.player2.player_id,
            self.start_time,
        )
        self._log("start", f"{self.player1.name} vs {self.player2.name}")
        return self.game_id

    def resume(self, game_id):
        """Restore an unfinished battle from the cached move records (recovery)."""
        row = self.db_manager.get_game(game_id)
        if row is None:
            raise ValueError("对局不存在")
        if row["status"] != "ongoing":
            raise ValueError("该对局已经结束，无法恢复")
        self.game_id = game_id
        self.start_time = row["start_time"]
        texts = self.db_manager.get_moves(game_id)
        self.history = []
        self.current_index = 0
        for text in texts:
            canonical, error = self._normalize(text)
            if canonical is None:
                raise ValueError(f"缓存走法无效：{error}")
            mover = self.current_index
            ok, message, token = self._execute(canonical)
            if not ok:
                raise ValueError(f"恢复失败：{message}")
            self.history.append(MoveRecord(canonical, token, mover))
            self.current_index = 1 - mover
        self._flushed = len(self.history)
        self.can_undo = False
        self._log("recover", f"restored {len(self.history)} moves")
        return game_id

    def make_move(self, text):
        """Process a move typed by the side to move. Returns (ok, message)."""
        if self.finished:
            return False, "对局已经结束。"
        if self.game_id is None:
            self.start()
        canonical, error = self._normalize(text)
        if canonical is None:
            return False, error
        mover = self.current_index
        ok, message, token = self._execute(canonical)
        if not ok:
            return False, message
        self.history.append(MoveRecord(canonical, token, mover))
        self.current_index = 1 - mover
        self.can_undo = True
        self._maybe_flush()
        outcome = self._check_outcome(mover, token)
        if outcome is not None:
            kind, winner = outcome
            if kind == "win":
                self._finish(winner, "win")
            else:
                self._finish(None, "draw")
        return True, message

    def undo(self):
        """Undo only the most recent move."""
        if self.finished:
            return False, "对局已经结束，无法悔棋。"
        if not self.history:
            return False, "当前没有可以悔的棋。"
        if not self.can_undo:
            return False, "只能悔上一步棋。"
        record = self.history.pop()
        self._undo_execute(record.token)
        self.current_index = record.player_index
        self.can_undo = False
        if self._flushed > len(self.history):
            self._flushed = len(self.history)
            if self.game_id is not None:
                self.db_manager.delete_moves_from(self.game_id, self._flushed)
        self._log("undo", record.text)
        self._flush()
        return True, f"已悔棋：撤销 {record.text}"

    def forfeit(self):
        """Current side resigns; the opponent wins."""
        if self.finished:
            return False, "对局已经结束。"
        loser = self.current_index
        winner = 1 - loser
        self._finish(winner, "forfeit")
        return True, f"{self.players[loser].name} 认输。"

    def save_progress(self):
        """Persist the cached moves and progress (called when exiting mid-battle)."""
        if self.game_id is not None and not self.finished:
            self._flush()
            self._log("save", f"{len(self.history)} moves")

    # --------------------------------------------------- persistence
    def _flush(self):
        if self.game_id is None:
            return
        pending = self.history[self._flushed:]
        if pending:
            self.db_manager.save_moves(
                self.game_id,
                [(self._flushed + i, record.text) for i, record in enumerate(pending)],
            )
        self._flushed = len(self.history)
        self.db_manager.update_progress(self.game_id, len(self.history), self._sequence_text())

    def _maybe_flush(self):
        if len(self.history) % FLUSH_INTERVAL == 0:
            self._flush()

    def _finish(self, winner_index, result_type):
        if self.game_id is None:
            self.start()
        self.finished = True
        self.winner_index = winner_index
        self.result_type = "draw" if winner_index is None else result_type
        self.end_time = int(time.time())
        winner_id = self.players[winner_index].player_id if winner_index is not None else None
        self._flush()
        self.db_manager.finish_game(
            self.game_id,
            winner_id,
            self.end_time,
            len(self.history),
            self._sequence_text(),
        )
        if result_type == "forfeit":
            self.db_manager.set_result_type(self.game_id, "forfeit")
        self._log("finish", self.result_type)

    # ---------------------------------------------------- input loop
    def handle_command(self, line):
        """Process one line of user input. Returns 'continue' or 'exit'."""
        command = line.strip()
        lowered = command.lower()
        if not command:
            return "continue"
        if lowered in ("exit", "quit", "退出", "保存退出"):
            return "exit"
        if lowered in ("help", "帮助", "?"):
            print(HELP_TEXT)
            return "continue"
        if lowered in ("board", "棋盘"):
            print(self.render())
            return "continue"
        if lowered in ("undo", "悔棋"):
            ok, message = self.undo()
        elif lowered in ("forfeit", "surrender", "认输"):
            ok, message = self.forfeit()
        elif lowered in ("hint", "提示"):
            ok, message = self.show_hint()
        else:
            ok, message = self.make_move(command)
        if message:
            print(message)
        if ok and self.finished:
            print(self.render())
            print(self.result_message())
        elif ok and lowered not in ("help", "帮助", "?", "board", "棋盘"):
            # Refresh the board after a successful state change
            if lowered not in ("hint", "提示"):
                print(self.render())
        return "continue"

    def run(self):
        """Interactive loop. Returns 'finished' when the battle ends, 'exit' otherwise."""
        if self.game_id is None:
            self.start()
        print(f"\n对局开始：{self.player1.name} vs {self.player2.name}")
        print(self.MOVE_FORMAT_HELP)
        print("输入 help 查看指令。")
        print(self.render())
        while not self.finished:
            print(self.status_line())
            try:
                line = input("请输入指令> ")
            except EOFError:
                line = "exit"
            except KeyboardInterrupt:
                print()
                line = "exit"
            if self.handle_command(line) == "exit":
                self.save_progress()
                print("对局已保存，可在“继续对局”中恢复。")
                return "exit"
        print(self.result_message())
        return "finished"
