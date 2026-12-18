"""Shared battle flow used by every board game: lifecycle, commands, undo, logging."""
import time

AUTO_SAVE_INTERVAL = 5
TIP_MIN_MOVES = 10
UNDO_COMMANDS = ("u", "undo", "悔棋")
FORFEIT_COMMANDS = ("q", "quit", "认输")
TIP_COMMANDS = ("h", "hint", "提示")
SAVE_COMMANDS = ("s", "save", "暂停")
STATUS_ONGOING = "ongoing"


class BaseGame:
    """Template for a two-player board game.

    Subclasses implement the rule hooks: parse_move, validate_and_apply,
    revert_move, format_move, is_win, render and optionally is_draw,
    after_move, suggest_move, side_label.
    """

    GAME_TYPE = ""
    TITLE = ""

    def __init__(self, player1, player2, db_manager, config_manager):
        self.player1 = player1
        self.player2 = player2
        self.db = db_manager
        self.config = config_manager
        self.board = None
        self.game_id = None
        self.start_time = None
        self.end_time = None
        self.move_texts = []
        self._records = []
        self._pending = []
        self.can_undo = False
        self.finished = False
        self.paused = False
        self.winner = None

    # ------------------------------------------------------ rule hooks
    def parse_move(self, text):
        raise NotImplementedError

    def validate_and_apply(self, move):
        raise NotImplementedError

    def revert_move(self, record):
        raise NotImplementedError

    def format_move(self, record):
        raise NotImplementedError

    def is_win(self, record):
        raise NotImplementedError

    def is_draw(self):
        return False

    def render(self):
        raise NotImplementedError

    def side_label(self, player):
        return "先手" if self._is_player1(player) else "后手"

    def after_move(self, record):
        return None

    def suggest_move(self):
        return None

    # ---------------------------------------------------------- helpers
    def _is_player1_turn(self):
        return len(self._records) % 2 == 0

    def _is_player1(self, player):
        return player.player_id == self.player1.player_id

    def current_player(self):
        return self.player1 if self._is_player1_turn() else self.player2

    def opponent_of(self, player):
        return self.player2 if self._is_player1(player) else self.player1

    def _style(self):
        if self.config is None:
            return "standard"
        return self.config.get_board_style()

    # --------------------------------------------------------- lifecycle
    def start(self):
        """Create the battle record in the database (idempotent)."""
        if self.game_id is not None:
            return
        self.start_time = int(time.time())
        self.game_id = self.db.create_game_record(
            self.GAME_TYPE, self.player1.player_id, self.player2.player_id, self.start_time
        )
        self.db.log_operation(
            self.game_id, f"开始对局: {self.player1.name} vs {self.player2.name}"
        )

    def resume(self, game_id):
        """Restore an unfinished battle from the database by replaying its moves."""
        info = self.db.get_game(game_id)
        if info is None:
            raise ValueError("未找到该对局")
        if info["status"] != STATUS_ONGOING:
            raise ValueError("该对局已结束，无法继续")
        self.game_id = game_id
        self.start_time = info["start_time"]
        moves = self.db.get_game_moves(game_id)
        restored = 0
        for text in moves:
            move = self.parse_move(text)
            record = self.validate_and_apply(move) if move is not None else None
            if record is None:
                print(f"警告：第 {restored + 1} 手记录异常，已截断恢复。")
                break
            self._records.append(record)
            self.move_texts.append(self.format_move(record))
            restored += 1
        for index in range(restored, len(moves)):
            self.db.delete_move(game_id, index)
        self.can_undo = False
        self.db.log_operation(game_id, f"恢复对局，共恢复 {restored} 手")
        return restored

    def play(self):
        """Run the interactive loop until the game ends or is suspended."""
        if self.game_id is None:
            self.start()
        self.paused = False
        print(f"\n========== {self.TITLE} ==========")
        print(f"{self.side_label(self.player1)}: {self.player1.name}    "
              f"{self.side_label(self.player2)}: {self.player2.name}")
        try:
            while not self.finished and not self.paused:
                self.render_status()
                text = input("请输入: ").strip()
                self.handle_input(text)
        except (KeyboardInterrupt, EOFError):
            print("\n检测到异常退出，已保存当前进度，可在“继续对局”中恢复。")
            self.paused = True
            if self.game_id is not None:
                self.db.log_operation(self.game_id, "异常退出，已保存进度")
        finally:
            self.flush()
        if self.paused and not self.finished:
            print("对局已暂停并保存。")

    def render_status(self):
        print(self.render())
        current = self.current_player()
        if self.move_texts:
            last = f"上一手: {self.move_texts[-1]}"
        else:
            last = "尚未落子"
        print(f"{last}  |  已走 {len(self.move_texts)} 手")
        print(f"轮到: {current.name} ({self.side_label(current)})")
        print("命令: u=悔棋 h=提示 q=认输 s=暂停保存")

    def handle_input(self, text):
        if not text:
            print("输入不能为空，请重新输入。")
            return
        command = text.lower()
        if command in UNDO_COMMANDS:
            self.undo()
        elif command in FORFEIT_COMMANDS:
            self.forfeit()
        elif command in TIP_COMMANDS:
            self.show_tip()
        elif command in SAVE_COMMANDS:
            self.paused = True
        else:
            self.make_move(text)

    # ------------------------------------------------------------ moves
    def make_move(self, text):
        move = self.parse_move(text)
        if move is None:
            print("输入格式错误，请按棋盘坐标输入（例如 H8 / 参见棋盘标记）。")
            return
        mover = self.current_player()
        record = self.validate_and_apply(move)
        if record is None:
            print("该走法不合法，请重新输入。")
            return
        notation = self.format_move(record)
        self._records.append(record)
        self.move_texts.append(notation)
        self._pending.append((len(self.move_texts) - 1, notation))
        self.can_undo = True
        self.after_move(record)
        if len(self.move_texts) % AUTO_SAVE_INTERVAL == 0:
            self.flush()
        if self.is_win(record):
            print(f"恭喜 {mover.name} 获胜！")
            self._finish(mover)
        elif self.is_draw():
            print("和棋。")
            self._finish(None)

    def undo(self):
        """Undo only the most recent move."""
        if not self.can_undo or not self._records:
            print("当前只能悔棋一步，且必须是刚刚走过的一手。")
            return False
        record = self._records.pop()
        self.revert_move(record)
        self.move_texts.pop()
        index = len(self.move_texts)
        if self._pending and self._pending[-1][0] == index:
            self._pending.pop()
        elif self.game_id is not None:
            self.db.delete_move(self.game_id, index)
        self.can_undo = False
        if self.game_id is not None:
            self.db.log_operation(self.game_id, "悔棋一步")
        print("已悔棋一步。")
        return True

    def forfeit(self):
        loser = self.current_player()
        winner = self.opponent_of(loser)
        print(f"{loser.name} 认输，{winner.name} 获胜。")
        if self.game_id is not None:
            self.db.log_operation(self.game_id, f"{loser.name} 认输")
        self._finish(winner)

    def show_tip(self):
        if len(self.move_texts) < TIP_MIN_MOVES:
            print(f"提示功能将在对局进行到至少 {TIP_MIN_MOVES} 手后开放。")
            return
        tip = self.suggest_move()
        if tip is None:
            print("暂无提示。")
        else:
            print(f"提示: 建议走法 {tip}")
        if self.game_id is not None:
            self.db.log_operation(self.game_id, "请求提示")

    # ------------------------------------------------- persistence flow
    def flush(self):
        """Write cached moves to the database."""
        if self._pending and self.game_id is not None:
            self.db.append_moves(self.game_id, self._pending)
            self._pending = []

    def _finish(self, winner):
        self.flush()
        self.finished = True
        self.winner = winner
        self.end_time = int(time.time())
        if self.game_id is not None:
            self.db.finish_game(
                self.game_id,
                winner.player_id if winner is not None else None,
                self.end_time,
                len(self.move_texts),
                list(self.move_texts),
            )
            result = winner.name if winner is not None else "和棋"
            self.db.log_operation(self.game_id, f"对局结束，结果: {result}")
