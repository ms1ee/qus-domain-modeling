"""Shared battle loop used by all board games."""

import time

CACHE_INTERVAL = 5
EXIT_COMMANDS = ("exit", "quit", "q", "退出")
UNDO_COMMANDS = ("undo", "u", "悔棋")
RESIGN_COMMANDS = ("resign", "giveup", "认输")
TIP_COMMANDS = ("tip", "hint", "提示")
HELP_COMMANDS = ("help", "h", "帮助")

_SEPARATORS = {"compact": "", "standard": " ", "expanded": "  "}


def get_board_style(config):
    style = None
    if config is not None and hasattr(config, "get_board_style"):
        style = config.get_board_style()
    return style if style in _SEPARATORS else "standard"


def cell_separator(style):
    return _SEPARATORS.get(style, " ")


class BaseGame:
    """Common state, command handling, undo, forfeit, caching and persistence.

    Subclasses implement:
      _try_move(text) -> (notation | None, message)
      _undo_internal()
      _side_to_move_index() -> 0 or 1
      _render() -> str
      _status_line() -> str
      get_tip() -> str
    """

    GAME_TYPE = ""
    GAME_NAME = ""

    def __init__(self, player1, player2, db_manager, config_manager):
        self.player1 = player1
        self.player2 = player2
        self.players = [player1, player2]
        self.db = db_manager
        self.config = config_manager
        self.game_id = None
        self.start_time = None
        self.history = []
        self.finished = False
        self.winner_index = None
        self.result = ""
        self._undo_ready = False
        self._closed = False

    # ------------------------------------------------------------ hooks
    def _try_move(self, text):
        raise NotImplementedError

    def _undo_internal(self):
        raise NotImplementedError

    def _side_to_move_index(self):
        raise NotImplementedError

    def _render(self):
        raise NotImplementedError

    def _status_line(self):
        return ""

    def get_tip(self):
        return "暂无提示。"

    # ------------------------------------------------------- life cycle
    def start(self):
        """Create the battle record in the database and enter the battle loop."""
        self.start_time = int(time.time())
        if self.db is not None:
            self.game_id = self.db.create_game_record(
                self.GAME_TYPE, self.player1.player_id, self.player2.player_id, self.start_time
            )
        self._log("start", f"{self.player1.name} vs {self.player2.name}")
        return self.run()

    def resume(self, game_id, notations=None):
        """Restore an unfinished battle from the move cache and continue it."""
        if self.db is None:
            raise RuntimeError("database is required to resume a battle")
        row = self.db.get_game(game_id)
        if row is None:
            raise ValueError(f"battle {game_id} does not exist")
        self.game_id = game_id
        self.start_time = row["start_time"]
        if notations is None:
            notations = self.db.load_move_cache(game_id)
            if not notations and row["move_sequence"]:
                notations = row["move_sequence"].split()
        restored = 0
        for text in notations:
            notation, _ = self._try_move(text)
            if notation is None:
                print(f"警告：无法恢复走法 {text}，恢复已停止。")
                break
            self.history.append(notation)
            restored += 1
        self._undo_ready = False
        self._log("resume", f"restored {restored} moves")
        if self.finished:
            self._finish()
            return True
        print(f"已恢复对局，共 {restored} 步。")
        return self.run()

    def run(self):
        """Interactive loop. Returns True when the battle ended, False when suspended."""
        print(f"\n===== {self.GAME_NAME}对战 =====  输入“帮助”查看命令")
        while not self.finished and not self._closed:
            print(self._render())
            print(self._status_line())
            try:
                text = input("请输入走法或命令> ").strip()
            except (EOFError, KeyboardInterrupt):
                print()
                self.suspend()
                return False
            if not text:
                continue
            cmd = text.lower()
            if cmd in EXIT_COMMANDS:
                self.suspend()
                return False
            if cmd in UNDO_COMMANDS:
                self.undo()
            elif cmd in RESIGN_COMMANDS:
                self.resign()
            elif cmd in TIP_COMMANDS:
                print(self.get_tip())
            elif cmd in HELP_COMMANDS:
                print(self._help_text())
            else:
                notation, message = self._try_move(text)
                print(message)
                if notation is not None:
                    self._after_move(notation)
        return True

    # ---------------------------------------------------------- actions
    def _after_move(self, notation):
        self.history.append(notation)
        self._undo_ready = True
        self._log("move", notation)
        if self.finished:
            self._finish()
        elif len(self.history) % CACHE_INTERVAL == 0:
            self.flush_cache()

    def undo(self):
        """Undo only the last move."""
        if self.finished or self._closed:
            print("对局已结束，无法悔棋。")
            return False
        if not self.history:
            print("当前没有可以悔棋的步骤。")
            return False
        if not self._undo_ready:
            print("只能悔棋上一步。")
            return False
        last = self.history.pop()
        self._undo_internal()
        self._undo_ready = False
        self._log("undo", last)
        self.flush_cache()
        print(f"已悔棋，撤销走法 {last}。")
        return True

    def resign(self):
        """Current side forfeits the battle."""
        if self.finished or self._closed:
            return False
        self.winner_index = 1 - self._side_to_move_index()
        self.finished = True
        self.result = "forfeit"
        self._log("resign", f"player index {1 - self.winner_index} forfeited")
        self._finish()
        return True

    def suspend(self):
        """Save progress for an unfinished battle (used on exit or interruption)."""
        if self.finished or self._closed:
            return
        self.flush_cache()
        self._log("suspend", f"{len(self.history)} moves saved")
        print("对局已保存，可通过“Continue Battle”继续。")

    def flush_cache(self):
        if self.db is not None and self.game_id is not None:
            self.db.cache_moves(self.game_id, self.history)

    def _finish(self):
        if self._closed:
            return
        self._closed = True
        self.finished = True
        winner_id = None
        winner_name = "无"
        if self.winner_index is not None:
            winner = self.players[self.winner_index]
            winner_id = winner.player_id
            winner_name = winner.name
        if self.db is not None and self.game_id is not None:
            self.db.finish_game(self.game_id, winner_id, int(time.time()),
                                len(self.history), list(self.history))
            self.db.clear_move_cache(self.game_id)
        self._log("finish", f"result={self.result or 'end'}; winner={winner_name}")
        if self.winner_index is None:
            print("对局结束：和棋。")
        else:
            print(f"对局结束：{winner_name} 获胜。")

    def _log(self, action, detail=""):
        if self.db is not None and self.game_id is not None:
            self.db.add_log(self.game_id, action, detail)

    def _help_text(self):
        return ("命令：走法（如 H8 / b9-c7）｜悔棋 undo｜认输 resign｜提示 tip｜"
                "退出 exit（保存并返回主菜单）｜帮助 help")
