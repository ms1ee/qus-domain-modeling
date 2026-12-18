"""Shared battle flow for all board games: command loop, recording, recovery."""
import time
from datetime import datetime

EXIT_COMMANDS = ("exit", "menu", "退出", "返回")
HELP_COMMANDS = ("help", "帮助", "?")
UNDO_COMMANDS = ("undo", "悔棋")
FORFEIT_COMMANDS = ("forfeit", "认输", "resign")
LOG_COMMANDS = ("log", "日志")


class BaseGame:
    """Base class for battles. Subclasses implement the rule-specific hooks.

    Hooks:
      current_player() -> Player
      _render()
      _parse(text) -> (token, error_message)
      _validate(token) -> (bool, error_message)
      _apply(token) -> notation string (mutates board and turn)
      _undo() -> bool (reverts the last applied token)
      _after_move(mover, token)  (win/draw checks, warnings)
      _help_text() -> str
      _extra_command(cmd) -> bool
    """

    GAME_TYPE = ""
    GAME_NAME = ""
    SYNC_INTERVAL = 5

    def __init__(self, player1, player2, db_manager, config_manager):
        self.player1 = player1
        self.player2 = player2
        self.db = db_manager
        self.config = config_manager
        self.game_id = None
        self.moves = []
        self.operation_log = []
        self.start_time = None
        self.finished = False
        self.winner = None

    # ---- hooks (overridden by subclasses)
    def current_player(self):
        raise NotImplementedError

    def _render(self):
        raise NotImplementedError

    def _parse(self, text):
        raise NotImplementedError

    def _validate(self, token):
        raise NotImplementedError

    def _apply(self, token):
        raise NotImplementedError

    def _undo(self):
        raise NotImplementedError

    def _after_move(self, mover, token):
        return None

    def _help_text(self):
        return ""

    def _extra_command(self, cmd):
        return False

    # ---- common helpers
    def other_player(self, player):
        if player.player_id == self.player1.player_id:
            return self.player2
        return self.player1

    def _log(self, message):
        stamp = datetime.now().strftime("%H:%M:%S")
        self.operation_log.append("[%s] %s" % (stamp, message))

    def _move_string(self):
        return " ".join(self.moves)

    def _save_state(self):
        if self.game_id is None:
            return
        self.config.save_unfinished_game(
            {
                "game_type": self.GAME_TYPE,
                "game_id": self.game_id,
                "player1_id": self.player1.player_id,
                "player2_id": self.player2.player_id,
                "start_time": self.start_time,
                "moves": list(self.moves),
            }
        )

    def _sync(self):
        """Cache progress to the database and the recovery state file."""
        if self.game_id is None:
            return
        self.db.update_game_progress(self.game_id, len(self.moves), self._move_string())
        self._save_state()

    def resume(self, game_id, moves):
        """Restore an unfinished battle by replaying its recorded moves."""
        self._replay(moves)
        self.game_id = int(game_id)
        self.moves = list(moves)
        self.start_time = int(time.time())
        self._log("恢复对局，已重放 %d 手" % len(self.moves))

    def _replay(self, moves):
        for text in moves:
            token, _ = self._parse(text)
            if token is None:
                raise ValueError("无效走法记录: %s" % text)
            ok, reason = self._validate(token)
            if not ok:
                raise ValueError("走法记录不合法: %s (%s)" % (text, reason))
            self._apply(token)

    def _try_move(self, text):
        token, error = self._parse(text)
        if token is None:
            return False, error
        ok, error = self._validate(token)
        if not ok:
            return False, error
        mover = self.current_player()
        notation = self._apply(token)
        self._commit_move(notation, mover)
        self._after_move(mover, token)
        return True, ""

    def _commit_move(self, notation, mover):
        self.moves.append(notation)
        self._log("%s 走 %s" % (mover.name, notation))
        if len(self.moves) % self.SYNC_INTERVAL == 0:
            self._sync()

    def _undo_command(self):
        if self.finished:
            return
        if not self.moves:
            print("当前没有可以悔的棋步。")
            return
        if not self._undo():
            print("无法悔棋。")
            return
        removed = self.moves.pop()
        self._log("悔棋：撤销 %s" % removed)
        self._sync()
        print("已撤销最后一步：%s" % removed)

    def _print_log(self):
        for line in self.operation_log[-20:]:
            print(line)

    def _finish(self, winner, reason=""):
        """End the battle, record the result and clear the recovery state."""
        if self.finished:
            return
        self.finished = True
        self.winner = winner
        end_time = int(time.time())
        if self.game_id is not None:
            self.db.finish_game(
                self.game_id,
                winner.player_id if winner is not None else None,
                end_time,
                len(self.moves),
                self._move_string(),
            )
        self.config.clear_unfinished_game()
        if winner is not None:
            self._log("对局结束：%s，胜者 %s" % (reason, winner.name))
            print("对局结束！%s，胜者：%s" % (reason, winner.name))
        else:
            self._log("对局结束：%s" % (reason or "和棋"))
            print("对局结束：%s" % (reason or "和棋"))

    def suspend(self):
        """Save the battle so it can be resumed later."""
        self._sync()
        self._log("对局暂存并退出")
        print("对局已暂存，返回主菜单。可通过“继续对局”恢复。")
        return "suspended"

    def start(self):
        """Run the battle loop. Returns 'finished' or 'suspended'."""
        if self.finished:
            return "finished"
        if self.game_id is None:
            self.start_time = int(time.time())
            self.game_id = self.db.create_game_record(
                self.GAME_TYPE,
                self.player1.player_id,
                self.player2.player_id,
                self.start_time,
            )
            self._log("开始对局：%s vs %s" % (self.player1.name, self.player2.name))
        elif self.start_time is None:
            self.start_time = int(time.time())
        self._save_state()

        print("\n=== %s：%s vs %s ===" % (self.GAME_NAME, self.player1.name, self.player2.name))
        print(self._help_text())
        while not self.finished:
            self._render()
            player = self.current_player()
            try:
                raw = input("[%s] 请输入走法或命令: " % player.name)
            except (EOFError, KeyboardInterrupt):
                print()
                return self.suspend()
            text = raw.strip()
            if not text:
                continue
            cmd = text.lower()
            if cmd in EXIT_COMMANDS:
                return self.suspend()
            if cmd in HELP_COMMANDS:
                print(self._help_text())
                continue
            if cmd in UNDO_COMMANDS:
                self._undo_command()
                continue
            if cmd in FORFEIT_COMMANDS:
                self._finish(self.other_player(player), "%s 认输" % player.name)
                break
            if cmd in LOG_COMMANDS:
                self._print_log()
                continue
            if self._extra_command(cmd):
                continue
            ok, message = self._try_move(text)
            if not ok:
                print("走法无效：%s" % message)
        return "finished"
