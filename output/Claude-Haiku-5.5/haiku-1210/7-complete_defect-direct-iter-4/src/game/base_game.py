"""Shared battle flow (turns, undo, forfeit, persistence) for board games."""
import time
from collections import namedtuple

from utils.console import confirm, read_input

CACHE_INTERVAL = 5

MoveResult = namedtuple("MoveResult", ["ok", "message", "move_text", "outcome"])

COMMON_HELP = (
    "指令：\n"
    "  undo / 悔棋     撤销上一步（仅限一步，且对方尚未落子）\n"
    "  forfeit / 认输  认输\n"
    "  save / 暂停     保存进度并返回主菜单\n"
    "  tip / 提示      获取局面提示（若支持）\n"
    "  help / 帮助     显示本帮助"
)


class BaseBoardGame:
    game_type = None
    game_name = ""
    coordinate_hint = ""

    def __init__(self, player1, player2, db_manager, config_manager):
        self.player1 = player1
        self.player2 = player2
        self.db = db_manager
        self.config = config_manager
        self.game_id = None
        self.start_time = None
        self.move_records = []  # list of (move_text, player_id)
        self.finished = False
        self.winner = None
        self.undo_available = False

    # ----------------------------------------------------------- helpers
    def display_style(self):
        if self.config is None:
            return "standard"
        return self.config.get("display_mode", "standard")

    def current_player(self):
        return self.player1 if len(self.move_records) % 2 == 0 else self.player2

    def opponent_of(self, player):
        return self.player2 if player.player_id == self.player1.player_id else self.player1

    def _ensure_record(self):
        if self.game_id is None:
            self.start_time = int(time.time())
            self.game_id = self.db.create_game_record(
                self.game_type,
                self.player1.player_id,
                self.player2.player_id,
                self.start_time,
            )
            self.db.log_operation(self.game_id, "start", f"{self.player1.name} vs {self.player2.name}")

    def _persist(self):
        if self.game_id is not None:
            self.db.cache_moves(self.game_id, self.move_records)

    # ------------------------------------------------------ to override
    def _reset_board(self):
        raise NotImplementedError

    def _replay_move(self, text):
        raise NotImplementedError

    def _try_move(self, text):
        raise NotImplementedError

    def render(self):
        raise NotImplementedError

    def show_tip(self):
        print("本游戏不提供提示功能。")

    # -------------------------------------------------------- lifecycle
    def start(self):
        self._ensure_record()
        self._reset_board()
        self.move_records = []
        self.undo_available = False
        return self._loop()

    def resume(self, game_id, move_records):
        record = self.db.get_game(game_id)
        if record is None:
            raise ValueError("对局不存在")
        self.game_id = game_id
        self.start_time = record["start_time"]
        self._reset_board()
        self.move_records = []
        for text, pid in move_records:
            if not self._replay_move(text):
                raise ValueError(f"对局着法记录损坏：{text}")
            self.move_records.append((text, pid))
        self.undo_available = False
        self.db.log_operation(game_id, "resume", f"手数 {len(self.move_records)}")
        return self._loop()

    def _loop(self):
        try:
            while not self.finished:
                self.render()
                player = self.current_player()
                text = read_input(f"[{player.name}] 请输入坐标或指令（help 查看帮助）: ")
                action = self._handle_command(text)
                if action == "suspend":
                    self.db.log_operation(self.game_id, "suspend", f"手数 {len(self.move_records)}")
                    print("对局进度已保存。")
                    break
        except (KeyboardInterrupt, EOFError):
            if self.game_id is not None and not self.finished:
                self.db.log_operation(self.game_id, "interrupt", "异常退出，已尝试保存进度")
            raise
        finally:
            if not self.finished:
                self._persist()
        return "finished" if self.finished else "suspended"

    def _handle_command(self, text):
        cmd = text.strip().lower()
        if not cmd:
            print("输入为空，请输入坐标或指令。")
            return None
        if cmd in ("help", "帮助", "?"):
            print(self.help_text())
            return None
        if cmd in ("undo", "悔棋"):
            self.undo()
            return None
        if cmd in ("forfeit", "认输", "resign"):
            self.forfeit()
            return None
        if cmd in ("save", "暂停", "quit", "退出"):
            return "suspend"
        if cmd in ("tip", "提示"):
            self.show_tip()
            return None
        self.handle_move(text.strip())
        return None

    def help_text(self):
        return f"{self.coordinate_hint}\n{COMMON_HELP}"

    # ------------------------------------------------------------ moves
    def handle_move(self, text):
        if self.finished:
            return
        mover = self.current_player()
        result = self._try_move(text)
        if not result.ok:
            print(result.message)
            return
        self.move_records.append((result.move_text, mover.player_id))
        self.undo_available = True
        if result.outcome == "win":
            print(result.message)
            self._finish(mover, "win")
        elif result.outcome == "draw":
            print(result.message)
            self._finish(None, "draw")
        else:
            print(result.message)
            if len(self.move_records) % CACHE_INTERVAL == 0:
                self._persist()

    def undo(self):
        if not self.move_records:
            print("当前没有可以悔棋的步骤。")
            return
        if not self.undo_available:
            print("只能悔棋一步，且只能在对方落子前进行。")
            return
        text, _ = self.move_records.pop()
        self._reset_board()
        for move_text, _ in self.move_records:
            self._replay_move(move_text)
        self.undo_available = False
        self.db.log_operation(self.game_id, "undo", text)
        self._persist()
        print(f"已悔棋：撤销 {text}。")

    def forfeit(self):
        loser = self.current_player()
        if not confirm(f"{loser.name} 确认认输吗？(y/n): "):
            print("已取消认输。")
            return
        self._finish(self.opponent_of(loser), "forfeit")

    def _finish(self, winner, reason):
        if self.finished:
            return
        self.finished = True
        self.winner = winner
        records = list(self.move_records)
        winner_id = winner.player_id if winner is not None else None
        end_time = int(time.time())
        self.db.cache_moves(self.game_id, records)
        self.db.finish_game(
            self.game_id,
            winner_id,
            end_time,
            len(records),
            ";".join(text for text, _ in records),
        )
        self.db.log_operation(self.game_id, "finish", reason)
        self.render()
        if winner is not None:
            print(f"对局结束，胜者：{winner.name}。")
        else:
            print("对局结束，平局。")
