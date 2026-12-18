"""Shared battle flow: move recording, caching, undo, forfeit, and interactive loop."""
import time
from datetime import datetime

FLUSH_INTERVAL = 5
OPERATION_LOG_FILE = "battle_operations.log"
REASON_TEXT = {
    "five_in_row": "五连",
    "forfeit": "认输",
    "checkmate": "将死",
    "draw": "和棋",
}


class BaseGame:
    """Common behaviour for two-player board games. Constructing a game does not start it."""

    GAME_TYPE = ""
    DISPLAY_NAME = ""

    def __init__(self, player1, player2, db_manager, config_manager):
        self.player1 = player1
        self.player2 = player2
        self.db_manager = db_manager
        self.config_manager = config_manager
        self.board = self._create_board()
        self.move_history = []
        self.game_id = None
        self.start_time = None
        self.finished = False
        self.winner = None
        self.result_reason = None
        self.operation_log = []
        self.log_path = OPERATION_LOG_FILE
        self._last_undo = None
        self._replaying = False
        self._finalized = False
        self._flushed_count = 0

    # ------------------------------------------------------------------ hooks
    def _create_board(self):
        raise NotImplementedError

    def _try_move(self, text):
        """Validate and apply a move. Returns (ok, message)."""
        raise NotImplementedError

    def _undo_last_move(self, undo_info):
        raise NotImplementedError

    def render(self):
        raise NotImplementedError

    def _current_side_text(self):
        raise NotImplementedError

    def _extra_command(self, command):
        return False

    # ------------------------------------------------------------------ state
    @property
    def current_player(self):
        return self.player1 if len(self.move_history) % 2 == 0 else self.player2

    def opponent_of(self, player):
        if player.player_id == self.player1.player_id:
            return self.player2
        return self.player1

    def _board_style(self):
        if self.config_manager is None:
            return "standard"
        return self.config_manager.get_board_style()

    def _commit_move(self, token, undo_info):
        self.move_history.append(token)
        self._last_undo = undo_info
        if not self._replaying:
            self._log(f"第{len(self.move_history)}步 {token}")

    def _finish(self, winner, reason):
        self.finished = True
        self.winner = winner
        self.result_reason = reason
        winner_name = winner.name if winner else "无"
        self._log(f"对局结束 原因={reason} 胜者={winner_name}")

    # ------------------------------------------------------------------ persistence
    def start_new(self):
        self.start_time = int(time.time())
        self.game_id = self.db_manager.create_game_record(
            self.GAME_TYPE, self.player1.player_id, self.player2.player_id, self.start_time
        )
        self._log(f"新对局 #{self.game_id} {self.DISPLAY_NAME}: {self.player1.name} vs {self.player2.name}")

    def resume(self, game_id, start_time, moves):
        """Restore an unfinished game by replaying its recorded moves."""
        self.game_id = game_id
        self.start_time = start_time
        self._replaying = True
        try:
            for index, token in enumerate(moves, start=1):
                ok, message = self._try_move(token)
                if not ok or self.finished:
                    raise ValueError(f"第{index}步 '{token}' 无法恢复: {message}")
        finally:
            self._replaying = False
        self._flushed_count = len(self.move_history)
        self._log(f"恢复对局 #{game_id}，已重放 {len(self.move_history)} 步")

    def _flush(self):
        if self.game_id is None or self.finished:
            return
        self.db_manager.update_move_cache(self.game_id, len(self.move_history), list(self.move_history))
        self._flushed_count = len(self.move_history)

    def _finalize(self):
        if self.game_id is None or self._finalized:
            return
        winner_id = self.winner.player_id if self.winner else None
        self.db_manager.finish_game(
            self.game_id,
            winner_id,
            int(time.time()),
            len(self.move_history),
            list(self.move_history),
            self.result_reason,
        )
        self._finalized = True
        self._flushed_count = len(self.move_history)

    def _after_move(self):
        if self._replaying:
            return
        if self.finished:
            self._finalize()
            return
        if self.move_history and len(self.move_history) % FLUSH_INTERVAL == 0:
            self._flush()

    # ------------------------------------------------------------------ actions
    def make_move(self, text):
        if self.finished:
            return False, "对局已经结束"
        ok, message = self._try_move(text)
        if ok:
            self._after_move()
        return ok, message

    def undo(self):
        if self.finished:
            return False, "对局已经结束，无法悔棋"
        if not self.move_history or self._last_undo is None:
            return False, "只能悔棋上一步，当前没有可悔棋的步骤"
        token = self.move_history.pop()
        self._undo_last_move(self._last_undo)
        self._last_undo = None
        self._log(f"悔棋: 撤销 {token}")
        self._flush()
        return True, f"已悔棋，撤销 {token}"

    def forfeit(self, player=None):
        if self.finished:
            return False
        loser = player or self.current_player
        winner = self.opponent_of(loser)
        self._finish(winner, "forfeit")
        self._finalize()
        return True

    # ------------------------------------------------------------------ logging
    def _log(self, text):
        entry = f"[{datetime.now():%Y-%m-%d %H:%M:%S}] {text}"
        self.operation_log.append(entry)
        try:
            with open(self.log_path, "a", encoding="utf-8") as handle:
                handle.write(entry + "\n")
        except OSError:
            pass

    # ------------------------------------------------------------------ interaction
    def _print_help(self):
        print("命令: u 悔棋(仅上一步)  f 认输  q 保存并退出  l 查看操作日志  ? 帮助")

    def _print_status(self):
        print(f"当前轮到: {self.current_player.name}（{self._current_side_text()}）")

    def _result_text(self):
        if self.winner is None:
            return "对局结束：和棋"
        reason = REASON_TEXT.get(self.result_reason, self.result_reason)
        return f"对局结束！胜者：{self.winner.name}（{reason}）"

    def _handle_input(self, text):
        command = text.lower()
        if command == "":
            return None
        if command in ("q", "quit", "exit"):
            return "quit"
        if command == "l":
            print("\n".join(self.operation_log[-10:]) or "暂无日志")
            return None
        if command in ("?", "help"):
            self._print_help()
            return None
        if command == "f":
            answer = input("确认认输? (y/n): ").strip().lower()
            if answer in ("y", "yes", "是"):
                self.forfeit(self.current_player)
                print("已认输。")
            else:
                print("已取消认输。")
            return None
        if command == "u":
            _, message = self.undo()
        elif self._extra_command(command):
            return None
        else:
            _, message = self.make_move(text)
        print(message)
        return None

    def run(self):
        """Interactive loop. Returns the winner Player, or None if unfinished or draw."""
        if self.game_id is None and not self.finished:
            self.start_new()
        try:
            while not self.finished:
                self.render()
                self._print_status()
                text = input("请输入走法或命令(u悔棋 f认输 q退出 l日志 ?帮助): ").strip()
                if self._handle_input(text) == "quit":
                    self._flush()
                    print("对局已保存，可通过“继续对局”恢复。")
                    return None
        except (EOFError, KeyboardInterrupt):
            print()
            self._flush()
            print("对局已保存，可通过“继续对局”恢复。")
            return None
        self.render()
        print(self._result_text())
        return self.winner
