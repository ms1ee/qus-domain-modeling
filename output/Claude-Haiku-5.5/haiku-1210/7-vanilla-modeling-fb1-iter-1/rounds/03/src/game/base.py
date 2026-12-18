"""Shared battle flow: record keeping, move caching, undo, forfeit and the input loop."""

import copy
import time

from utils.config import MOVE_CACHE_BATCH_SIZE
from utils.console import prompt_yes_no


class BattleBase:
    GAME_TYPE = ""
    GAME_NAME = ""
    HELP_TEXT = ""

    def __init__(self, player1, player2, db_manager, config_manager):
        self.player1 = player1
        self.player2 = player2
        self.db_manager = db_manager
        self.config_manager = config_manager
        self.game_id = None
        self.start_time = None
        self.end_time = None
        self.move_history = []
        self.undo_board = None
        self.finished = False
        self.suspended = False
        self.winner = None
        self.result = None
        self.operation_logs = []
        self.batch_size = MOVE_CACHE_BATCH_SIZE
        self.last_flushed_count = 0
        self.board = self.create_board()

    # ---------- hooks for subclasses ----------
    def create_board(self):
        raise NotImplementedError

    def render_board(self):
        raise NotImplementedError

    def side_label(self, index):
        raise NotImplementedError

    def place_coordinate(self, coord):
        """Apply a stored move token to the board. Returns True if applied."""
        raise NotImplementedError

    def handle_move_input(self, text):
        raise NotImplementedError

    def handle_extra_command(self, lower):
        return False

    # ---------- common helpers ----------
    def get_display_style(self):
        if self.config_manager is None:
            return "standard"
        return self.config_manager.get_display_style()

    def snapshot_board(self):
        return copy.deepcopy(self.board)

    def current_index(self):
        return len(self.move_history) % 2

    def current_player(self):
        return self.player1 if self.current_index() == 0 else self.player2

    def opponent_of(self, player):
        return self.player2 if player.player_id == self.player1.player_id else self.player1

    def sequence_text(self):
        return " ".join(self.move_history)

    # ---------- persistence ----------
    def start_new_record(self):
        self.start_time = time.time()
        self.game_id = self.db_manager.create_game_record(
            self.GAME_TYPE, self.player1.player_id, self.player2.player_id, self.start_time
        )
        self.add_log("START", f"{self.GAME_NAME}对局开始：{self.player1.name} vs {self.player2.name}")

    def resume_from_record(self, record):
        """Rebuild the board from a stored unfinished battle."""
        self.game_id = record["game_id"]
        self.start_time = record["start_time"]
        for token in (record.get("key_move_sequence") or "").split():
            if not self.place_coordinate(token):
                raise ValueError(f"无法还原走法 {token}")
            self.move_history.append(token)
        self.last_flushed_count = len(self.move_history)
        self.add_log("RESUME", f"从第 {len(self.move_history)} 手后恢复对局")

    def commit_move(self, coord, snapshot):
        """Record a move in memory; flush to the database every batch_size moves."""
        self.undo_board = snapshot
        self.move_history.append(coord)
        if len(self.move_history) - self.last_flushed_count >= self.batch_size:
            self.flush_moves()

    def flush_moves(self):
        if self.game_id is None:
            return
        self.db_manager.update_moves(self.game_id, self.sequence_text(), len(self.move_history))
        self.last_flushed_count = len(self.move_history)

    def add_log(self, operation_type, description):
        self.operation_logs.append((operation_type, description))
        if self.game_id is not None:
            self.db_manager.add_operation_log(self.game_id, operation_type, description, time.time())

    def finish(self, winner, result=None):
        if self.finished:
            return
        self.finished = True
        self.winner = winner
        self.end_time = time.time()
        if result is None:
            result = "win" if winner is not None else "draw"
        self.result = result
        if self.game_id is not None:
            self.db_manager.finish_game(
                self.game_id,
                winner.player_id if winner is not None else None,
                self.end_time,
                len(self.move_history),
                self.sequence_text(),
                result=result,
            )
            self.add_log("FINISH", f"结果={result}，胜者={winner.name if winner else '无'}")

    # ---------- commands ----------
    def undo_last_move(self):
        if not self.move_history:
            print("当前没有可以悔棋的步骤。")
            return False
        if self.undo_board is None:
            print("只能撤销最后一步棋，且每步只能撤销一次。")
            return False
        coord = self.move_history.pop()
        self.board = self.undo_board
        self.undo_board = None
        self.flush_moves()
        self.add_log("UNDO", f"撤销第 {len(self.move_history) + 1} 手 {coord}")
        print(f"已撤销 {coord}。")
        return True

    def forfeit(self):
        player = self.current_player()
        if not prompt_yes_no(f"{player.name} 确认认输吗?"):
            return
        self.add_log("FORFEIT", f"{player.name} 认输")
        self.finish(self.opponent_of(player), "forfeit")

    def handle_input(self, text):
        lower = text.lower()
        if lower in ("q", "quit", "exit"):
            self.suspended = True
            print("对局已保存并暂停，返回主菜单。")
            return
        if lower in ("h", "help"):
            print(self.HELP_TEXT)
            return
        if lower in ("u", "undo"):
            self.undo_last_move()
            return
        if lower in ("g", "giveup", "forfeit"):
            self.forfeit()
            return
        if self.handle_extra_command(lower):
            return
        self.handle_move_input(text)

    def describe_result(self):
        if self.winner is not None:
            return f"对局结束！胜者：{self.winner.name}（{self.result}）"
        return "对局结束：和棋。"

    # ---------- main loop ----------
    def run(self):
        if self.game_id is None:
            self.start_new_record()
        print(f"\n===== {self.GAME_NAME}：{self.player1.name}（先手） vs {self.player2.name} =====")
        print(self.HELP_TEXT)
        try:
            while not self.finished and not self.suspended:
                print(self.render_board())
                index = self.current_index()
                player = self.current_player()
                print(f"第 {len(self.move_history) + 1} 手 | 轮到 {player.name}（{self.side_label(index)}）")
                text = input("请输入坐标或指令> ").strip()
                if text:
                    self.handle_input(text)
            if self.finished:
                print(self.render_board())
                print(self.describe_result())
        except (EOFError, KeyboardInterrupt):
            print("\n检测到程序中断，当前对局已保存，可在主菜单选择“继续对局”恢复。")
            self.suspended = True
        finally:
            if not self.finished:
                self.suspended = True
                self.flush_moves()
                self.add_log("SUSPEND", "对局暂停，进度已保存")
        return self.finished
