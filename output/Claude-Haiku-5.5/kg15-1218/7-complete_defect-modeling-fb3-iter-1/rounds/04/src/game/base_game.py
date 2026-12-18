"""Shared turn-based game flow: records, cache flushing, undo, forfeit, recovery and command loop."""
import time

RESULT_TEXT = {
    "five_in_a_row": "五连获胜",
    "checkmate": "将死获胜",
    "stalemate": "困毙获胜",
    "forfeit": "对方认输",
    "draw": "和棋",
}


class BaseGame:
    """Common behaviour for two-player board games.

    Constructing a game does not start it or read input; call run() to play.
    """

    GAME_TYPE = ""
    GAME_NAME = ""
    CACHE_INTERVAL = 5
    EXIT_COMMANDS = ("quit", "exit", "退出", "暂停")
    UNDO_COMMANDS = ("undo", "悔棋")
    FORFEIT_COMMANDS = ("forfeit", "认输")
    HELP_COMMANDS = ("help", "帮助", "?")
    TIP_COMMANDS = ("tip", "提示")

    def __init__(self, player1, player2, db_manager, config_manager):
        self.player1 = player1
        self.player2 = player2
        self.db_manager = db_manager
        self.config_manager = config_manager
        self.board = None
        self.current_turn = 0          # 0 = player1 (first mover), 1 = player2
        self.moves = []                # notation of active (not undone) moves
        self.move_times = []
        self.operation_logs = []
        self.game_id = None
        self.start_time = None
        self.end_time = None
        self.finished = False
        self.winner = None
        self.victory_result = None
        self.last_flushed_index = 0
        self._last_snapshot = None
        self._replaying = False

    # ----- helpers -----
    @staticmethod
    def _pid(player):
        return getattr(player, "player_id", player)

    @staticmethod
    def _pname(player):
        return getattr(player, "name", str(player))

    def player_for_turn(self, turn):
        return self.player1 if turn == 0 else self.player2

    def side_label(self, turn):
        return "先手" if turn == 0 else "后手"

    def move_sequence(self):
        return " ".join(self.moves)

    def render_board(self):
        style = "standard"
        if self.config_manager is not None:
            style = self.config_manager.get_display_style()
        return self.board.render(style)

    def _status_line(self):
        name = self._pname(self.player_for_turn(self.current_turn))
        return (f"已走 {len(self.moves)} 步 | 当前回合：{name}"
                f"（{self.side_label(self.current_turn)}）")

    # ----- records and logs -----
    def attach_record(self, game_id, start_time):
        """Attach an existing database record (used when resuming an unfinished battle)."""
        self.game_id = game_id
        self.start_time = start_time

    def start_record(self):
        if self.game_id is not None or self.db_manager is None:
            return
        self.start_time = time.time()
        self.game_id = self.db_manager.create_game_record(
            self.GAME_TYPE, self._pid(self.player1), self._pid(self.player2), self.start_time)
        self.log_operation("START", f"{self._pname(self.player1)} vs {self._pname(self.player2)}")

    def log_operation(self, operation_type, details=""):
        timestamp = time.time()
        self.operation_logs.append({"operation_type": operation_type,
                                    "timestamp": timestamp, "details": details})
        if self.game_id is not None and self.db_manager is not None:
            self.db_manager.log_operation(self.game_id, operation_type, timestamp, details)

    def flush_cache(self):
        """Write the buffered move sequence to the database."""
        if self.game_id is None or self.db_manager is None:
            return
        self.db_manager.update_game_progress(self.game_id, len(self.moves), self.move_sequence())
        self.last_flushed_index = len(self.moves)

    def _take_snapshot(self):
        self._last_snapshot = (self.board.snapshot(), self.current_turn)

    def _record_move(self, notation):
        self.moves.append(notation)
        self.move_times.append(time.time())
        if self._replaying:
            return
        self.log_operation("MOVE", notation)
        if len(self.moves) % self.CACHE_INTERVAL == 0:
            self.flush_cache()

    def _finish(self, winner_turn, result):
        self.finished = True
        self.end_time = time.time()
        self.winner = None if winner_turn is None else self.player_for_turn(winner_turn)
        self.victory_result = result
        if self.game_id is not None and self.db_manager is not None:
            winner_id = None if self.winner is None else self._pid(self.winner)
            self.db_manager.finish_game(self.game_id, winner_id, self.end_time,
                                        len(self.moves), self.move_sequence(),
                                        victory_result=result)
        self.log_operation("FINISH", result)

    # ----- commands -----
    def undo(self):
        """Undo only the last move."""
        if self.finished:
            return False, "对局已结束，无法悔棋"
        if self._last_snapshot is None or not self.moves:
            return False, "当前没有可撤销的步骤（仅支持撤销上一步）"
        state, turn = self._last_snapshot
        self.board.restore(state)
        self.current_turn = turn
        undone = self.moves.pop()
        self.move_times.pop()
        self._last_snapshot = None
        self.log_operation("UNDO", undone)
        self.flush_cache()
        return True, f"已撤销上一步 {undone}"

    def forfeit(self):
        if self.finished:
            return False, "对局已结束"
        loser_turn = self.current_turn
        winner_turn = 1 - loser_turn
        self._finish(winner_turn, "forfeit")
        return True, f"{self._pname(self.player_for_turn(loser_turn))} 认输，" \
                     f"{self._pname(self.player_for_turn(winner_turn))} 获胜"

    def suspend(self):
        self.flush_cache()
        self.log_operation("SUSPEND", f"after {len(self.moves)} moves")

    def replay_moves(self, notations):
        """Re-apply stored moves without writing duplicate records (data recovery)."""
        self._replaying = True
        try:
            for token in notations:
                ok, msg = self.apply_input(token)
                if not ok:
                    raise ValueError(f"第 {len(self.moves) + 1} 步 {token} 无法重放：{msg}")
                if self.finished:
                    break
        finally:
            self._replaying = False
        self.last_flushed_index = len(self.moves)

    def resume(self, move_sequence):
        tokens = [t for t in (move_sequence or "").split() if t]
        if not tokens:
            return True
        try:
            self.replay_moves(tokens)
        except ValueError as exc:
            print(f"对局数据恢复失败：{exc}")
            return False
        return True

    def apply_input(self, text):
        raise NotImplementedError

    def help_text(self):
        return ("指令：undo/悔棋 撤销上一步；forfeit/认输 认输；"
                "quit/暂停 保存并退出；help/帮助 查看说明")

    def show_tip(self):
        return "该游戏暂不提供提示"

    def _print_result(self):
        if self.winner is None:
            print(f"对局结束：{RESULT_TEXT.get(self.victory_result, '和棋')}。")
        else:
            print(f"对局结束：{self._pname(self.winner)} "
                  f"{RESULT_TEXT.get(self.victory_result, '获胜')}。")

    def run(self):
        """Interactive loop. Returns True when the game finished, False when suspended."""
        if self.game_id is None:
            self.start_record()
        print(f"\n对局开始：{self.GAME_NAME}  {self._pname(self.player1)}（{self.side_label(0)}）"
              f" VS {self._pname(self.player2)}（{self.side_label(1)}）")
        print("输入 help 查看指令说明。")
        while not self.finished:
            print(self.render_board())
            print(self._status_line())
            try:
                line = input("请输入落子或指令> ")
            except (EOFError, KeyboardInterrupt):
                print()
                line = "quit"
            line = line.strip()
            cmd = line.lower()
            if not line:
                print("输入为空，请重新输入。")
                continue
            if cmd in self.EXIT_COMMANDS:
                self.suspend()
                print("对局已保存（未完成），可通过“继续对局”恢复。")
                return False
            if cmd in self.UNDO_COMMANDS:
                print(self.undo()[1])
                continue
            if cmd in self.FORFEIT_COMMANDS:
                print(self.forfeit()[1])
                continue
            if cmd in self.HELP_COMMANDS:
                print(self.help_text())
                continue
            if cmd in self.TIP_COMMANDS:
                print(self.show_tip())
                continue
            ok, msg = self.apply_input(line)
            print(msg)
        print(self.render_board())
        self._print_result()
        return True
