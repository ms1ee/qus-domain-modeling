"""Shared battle flow: state, persistence, 5-move caching, undo, forfeit and the run loop."""
import os
import time

from utils.config import DATA_DIR

FLUSH_INTERVAL = 5
LOG_PATH = os.path.join(DATA_DIR, "operations.log")
HELP_TEXT = ("命令说明: 直接输入走子坐标落子 | u 悔棋(仅最近一步) | h 提示 | "
             "q 认输 | s 暂停并保存退出 | help 帮助")


class BaseBattle:
    """Common behaviour of all two-player board games.

    Subclasses implement: render_board, side_name, get_warning, get_tip,
    _normalize, _apply, _snapshot, _restore.
    """

    game_type = None
    format_hint = "输入格式错误，请重新输入"

    def __init__(self, player1, player2, db_manager, config_manager):
        self.player1 = player1
        self.player2 = player2
        self.db = db_manager
        self.config = config_manager
        self.turn = 0                 # index of player to move: 0 -> player1, 1 -> player2
        self.history = []             # entries: {"move", "mover", "snapshot"}
        self.game_id = None
        self.start_time = None
        self.finished = False
        self.winner = None
        self.result_message = ""
        self.operation_log = []
        self._can_undo = False

    # ---- basic accessors ----
    @property
    def current_player(self):
        return self.player_by_index(self.turn)

    def player_by_index(self, index):
        return self.player1 if index == 0 else self.player2

    def move_sequence(self):
        return " ".join(entry["move"] for entry in self.history)

    # ---- hooks ----
    def render_board(self, style="standard"):
        raise NotImplementedError

    def side_name(self, index):
        raise NotImplementedError

    def get_warning(self):
        return ""

    def get_tip(self):
        return "该游戏暂不提供提示"

    def _normalize(self, text):
        raise NotImplementedError

    def _apply(self, canon, mover):
        """Validates and applies a canonical move. Returns (ok, message, outcome).

        outcome is None (game continues), "win" (mover wins) or "draw".
        Must not change state when ok is False.
        """
        raise NotImplementedError

    def _snapshot(self):
        raise NotImplementedError

    def _restore(self, snapshot):
        raise NotImplementedError

    # ---- logging & persistence ----
    def _log(self, message):
        line = f"{time.strftime('%Y-%m-%d %H:%M:%S')} [{self.game_type}] game={self.game_id} {message}"
        self.operation_log.append(line)
        try:
            os.makedirs(DATA_DIR, exist_ok=True)
            with open(LOG_PATH, "a", encoding="utf-8") as fh:
                fh.write(line + "\n")
        except OSError:
            pass

    def _save_unfinished(self):
        self.config.set_unfinished_game({
            "game_id": self.game_id,
            "game_type": self.game_type,
            "player1_id": self.player1.player_id,
            "player2_id": self.player2.player_id,
        })

    def _flush(self):
        if self.game_id is None or self.finished:
            return
        self.db.update_game_moves(self.game_id, len(self.history), self.move_sequence())
        self._save_unfinished()

    def _ensure_started(self):
        if self.game_id is None:
            self.start_game()

    def start_game(self):
        if self.game_id is not None:
            return self.game_id
        self.start_time = int(time.time())
        self.game_id = self.db.create_game_record(
            self.game_type, self.player1.player_id, self.player2.player_id, self.start_time)
        self._save_unfinished()
        self._log("开始对局")
        return self.game_id

    def resume_game(self, game_id):
        """Restores an ongoing battle from the database by replaying its recorded moves."""
        record = self.db.get_game(game_id)
        if record is None:
            raise ValueError(f"对局 {game_id} 不存在")
        if record["status"] != "ongoing":
            raise ValueError("该对局已经结束")
        if record["game_type"] != self.game_type:
            raise ValueError("对局类型不匹配")
        self.game_id = game_id
        self.start_time = record["start_time"]
        moves = record["move_sequence"].split() if record["move_sequence"] else []
        for index, move in enumerate(moves, start=1):
            ok, msg = self._make_move(move, replay=True)
            if not ok:
                raise ValueError(f"第{index}手({move})无法恢复: {msg}")
        self._save_unfinished()
        self._log("从数据库恢复对局")
        return len(self.history)

    # ---- moves ----
    def _make_move(self, text, replay=False):
        if self.finished:
            return False, "对局已经结束"
        canon = self._normalize(text)
        if canon is None:
            return False, self.format_hint
        if not replay:
            self._ensure_started()
        mover = self.turn
        snapshot = self._snapshot()
        ok, msg, outcome = self._apply(canon, mover)
        if not ok:
            self._restore(snapshot)
            return False, msg
        self.history.append({"move": canon, "mover": mover, "snapshot": snapshot})
        self._can_undo = True
        self.turn = 1 - mover
        self._log(f"第{len(self.history)}手 {self.player_by_index(mover).name} 走 {canon}")
        if outcome == "win":
            self._finish(mover, msg)
        elif outcome == "draw":
            self._finish(None, msg)
        elif not replay and len(self.history) % FLUSH_INTERVAL == 0:
            self._flush()
        return True, msg

    def undo(self):
        """Undoes only the most recent move."""
        if self.finished:
            return False, "对局已经结束，无法悔棋"
        if not self.history:
            return False, "没有可以悔棋的步骤"
        if not self._can_undo:
            return False, "只能悔棋最近一步"
        last = self.history.pop()
        self._restore(last["snapshot"])
        self.turn = last["mover"]
        self._can_undo = False
        self._log(f"悔棋 撤销 {last['move']}")
        return True, f"已悔棋，撤销 {last['move']}"

    def forfeit(self, index=None):
        if self.finished:
            return False, "对局已经结束"
        self._ensure_started()
        loser = self.turn if index is None else index
        winner = 1 - loser
        reason = f"{self.player_by_index(loser).name} 认输，{self.player_by_index(winner).name} 获胜"
        self._finish(winner, reason)
        return True, self.result_message

    def suspend(self):
        """Saves progress so the battle can be continued later."""
        if self.finished or self.game_id is None:
            return
        self._flush()
        self._log("暂停对局，进度已保存")

    def _finish(self, winner_index, reason):
        self.finished = True
        self.winner = None if winner_index is None else self.player_by_index(winner_index)
        winner_id = self.winner.player_id if self.winner else None
        self.db.finish_game(self.game_id, winner_id, int(time.time()),
                            len(self.history), self.move_sequence())
        self.config.clear_unfinished_game()
        self.result_message = reason if reason else "对局结束"
        self._log(f"对局结束: {self.result_message}")

    # ---- interaction ----
    def show(self):
        print(self.render_board(self.config.get_board_style()))
        if not self.finished:
            print(f"已走 {len(self.history)} 手 | 当前回合: {self.current_player.name}"
                  f"（{self.side_name(self.turn)}）")
            if self.history:
                print(f"上一手: {self.history[-1]['move']}")
            warning = self.get_warning()
            if warning:
                print(warning)

    @staticmethod
    def _confirm(prompt):
        return input(prompt).strip().lower() in ("y", "yes", "是")

    def run(self):
        """Interactive loop. Returns the result message, or "suspended" when the battle is saved."""
        self._ensure_started()
        print(HELP_TEXT)
        try:
            while not self.finished:
                self.show()
                try:
                    text = input(f"[{self.current_player.name}] 请输入指令: ").strip()
                except EOFError:
                    text = "s"
                if not text:
                    continue
                command = text.lower()
                if command in ("q", "认输", "forfeit"):
                    if self._confirm("确认认输吗？(y/n): "):
                        self.forfeit()
                        print(self.result_message)
                    continue
                if command in ("u", "悔棋", "undo"):
                    _, msg = self.undo()
                    print(msg)
                    continue
                if command in ("h", "提示", "tip"):
                    print(self.get_tip())
                    continue
                if command in ("s", "暂停", "save", "exit"):
                    self.suspend()
                    print("对局已保存，可在【继续对局】中恢复。")
                    return "suspended"
                if command in ("help", "?", "帮助"):
                    print(HELP_TEXT)
                    continue
                ok, msg = self._make_move(text)
                print(msg if ok else f"错误: {msg}")
        except KeyboardInterrupt:
            self.suspend()
            print("\n检测到中断，对局已保存。")
            return "suspended"
        self.show()
        print(self.result_message)
        return self.result_message
