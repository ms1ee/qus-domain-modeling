"""Shared battle flow used by every board game: turns, undo, forfeit,
persistence every 5 moves, suspend/restore and operation logging."""

import time

SAVE_COMMANDS = {"save", "exit", "quit", "保存退出", "退出"}
UNDO_COMMANDS = {"undo", "悔棋"}
FORFEIT_COMMANDS = {"forfeit", "resign", "认输"}
HINT_COMMANDS = {"hint", "提示"}
HELP_COMMANDS = {"help", "帮助", "?"}

HELP_TEXT = (
    "可用指令：\n"
    "  走法      输入坐标落子，例如 H8\n"
    "  undo      悔棋（只能悔最后一步）\n"
    "  forfeit   当前行动方认输\n"
    "  hint      提示（仅中国象棋）\n"
    "  save      保存并返回主菜单（可在“继续对局”中恢复）\n"
    "  help      显示帮助"
)


class BaseGame:
    """Abstract board game battle. Subclasses implement the board-specific hooks."""

    GAME_TYPE = None
    SIDE_LABELS = ("先手", "后手")
    SUPPORTS_HINT = False
    FLUSH_INTERVAL = 5

    def __init__(self, player1, player2, db_manager, config_manager):
        self.player1 = player1
        self.player2 = player2
        self.players = (player1, player2)
        self.db = db_manager
        self.config = config_manager
        self.board = self._create_board()
        self.current_side = 0
        self.history = []  # list of (move, captured)
        self.game_id = None
        self.start_time = None
        self.finished = False
        self.winner_side = None
        self.result = None
        self._undo_available = False
        self._unflushed_moves = 0
        self._pending_logs = []

    # ----- hooks for subclasses -----

    def _create_board(self):
        raise NotImplementedError

    def _parse_move(self, text):
        raise NotImplementedError

    def _format_move(self, move):
        raise NotImplementedError

    def _is_legal(self, move):
        raise NotImplementedError

    def _apply(self, move):
        raise NotImplementedError

    def _revert(self, move, captured):
        raise NotImplementedError

    def _check_end(self, move, mover):
        """Return (ended, winner_side). winner_side None means draw."""
        raise NotImplementedError

    def _warnings(self, move, mover):
        return []

    def _hint(self):
        return "当前棋类不支持提示。"

    def _render_board(self):
        return self.board.render(self.config.display_style)

    # ----- helpers -----

    def _side_name(self, side):
        return "%s-%s" % (self.SIDE_LABELS[side], self.players[side].name)

    def _sequence_string(self):
        return " ".join(self._format_move(move) for move, _ in self.history)

    def _flush(self, force=False):
        """Write progress and cached logs every FLUSH_INTERVAL moves (or when forced)."""
        if self.game_id is None:
            return
        if not force and self._unflushed_moves < self.FLUSH_INTERVAL:
            return
        self.db.update_game_progress(self.game_id, len(self.history), self._sequence_string())
        for operation, details in self._pending_logs:
            self.db.add_operation_log(self.game_id, operation, details)
        self._pending_logs = []
        self._unflushed_moves = 0

    def _clear_exit_marker(self):
        if self.game_id is not None and self.config.last_exit_battle_id == str(self.game_id):
            self.config.set_last_exit_battle_id(None)
            self.config.save()

    # ----- lifecycle -----

    def start(self):
        """Create the battle record in the database."""
        if self.game_id is not None:
            return
        self.start_time = time.time()
        self.game_id = self.db.create_game_record(
            self.GAME_TYPE,
            self.player1.player_id,
            self.player2.player_id,
            self.start_time,
        )

    def restore(self, game_id, move_tokens, start_time=None):
        """Rebuild an unfinished battle from its stored move sequence."""
        self.game_id = int(game_id)
        self.start_time = start_time if start_time is not None else time.time()
        for token in move_tokens:
            move = self._parse_move(token)
            if move is None or not self._is_legal(move):
                raise ValueError("无法恢复对局，非法走子：%s" % token)
            captured = self._apply(move)
            self.history.append((move, captured))
            self.current_side = 1 - self.current_side
        self._undo_available = bool(self.history)
        self.db.mark_recovered(self.game_id)
        self.db.add_operation_log(
            self.game_id, "RECOVER", "recovered battle with %d moves" % len(self.history)
        )
        print("已恢复对局 #%s，共 %d 步。" % (self.game_id, len(self.history)))

    def play(self, input_func=input):
        """Run the interactive loop until the battle finishes or is suspended."""
        if self.game_id is None:
            self.start()
        if self.finished:
            return "finished"
        print("\n===== %s 对局 #%s =====" % (self.GAME_TYPE, self.game_id))
        print("%s  vs  %s" % (self._side_name(0), self._side_name(1)))
        while not self.finished:
            print(self._render_board())
            print("轮到 %s 行动" % self._side_name(self.current_side))
            try:
                text = input_func("请输入指令或走法 (help 查看帮助)：").strip()
            except (EOFError, KeyboardInterrupt):
                print()
                self.suspend()
                return "suspended"
            if not text:
                continue
            command = text.lower()
            if command in SAVE_COMMANDS:
                self.suspend()
                return "suspended"
            if command in UNDO_COMMANDS:
                self.undo()
            elif command in FORFEIT_COMMANDS:
                self.forfeit()
            elif command in HELP_COMMANDS:
                print(HELP_TEXT)
            elif command in HINT_COMMANDS:
                if self.SUPPORTS_HINT:
                    print(self._hint())
                else:
                    print("当前棋类不支持提示。")
            else:
                self.make_move(text)
        return "finished"

    def make_move(self, text):
        """Validate and apply a move entered by the current side."""
        if self.finished:
            print("对局已结束。")
            return False
        if self.game_id is None:
            self.start()
        move = self._parse_move(text)
        if move is None:
            print("坐标格式错误，请重新输入（例如 H8 或 b2e2）。")
            return False
        if not self._is_legal(move):
            print("非法走子：该走法不符合规则或位置不可用。")
            return False

        mover = self.current_side
        captured = self._apply(move)
        self.history.append((move, captured))
        self._undo_available = True
        self.current_side = 1 - mover
        self._unflushed_moves += 1
        self._pending_logs.append(
            ("MOVE", "#%d %s %s" % (len(self.history), self._side_name(mover), self._format_move(move)))
        )
        for message in self._warnings(move, mover):
            print(message)

        ended, winner = self._check_end(move, mover)
        if ended:
            self._finish(winner, forfeit=False)
        else:
            self._flush()
        return True

    def undo(self):
        """Undo the last move only."""
        if self.finished:
            print("对局已结束，无法悔棋。")
            return False
        if not self.history:
            print("当前没有可悔的棋。")
            return False
        if not self._undo_available:
            print("只能悔最后一步棋。")
            return False
        move, captured = self.history.pop()
        self._revert(move, captured)
        self.current_side = 1 - self.current_side
        self._undo_available = False
        self._pending_logs.append(("UNDO", "undo %s" % self._format_move(move)))
        self._flush(force=True)
        print("已悔棋。")
        return True

    def forfeit(self):
        """The side to move forfeits the battle."""
        if self.finished:
            print("对局已结束。")
            return False
        if self.game_id is None:
            self.start()
        loser = self.current_side
        winner = 1 - loser
        self._pending_logs.append(("FORFEIT", "%s forfeited" % self._side_name(loser)))
        self._finish(winner, forfeit=True)
        return True

    def suspend(self):
        """Save progress and remember this battle so it can be resumed later."""
        if self.finished:
            return
        if self.game_id is None:
            self.start()
        self._pending_logs.append(("SAVE", "battle saved after %d moves" % len(self.history)))
        self._flush(force=True)
        self.config.set_last_exit_battle_id(str(self.game_id))
        self.config.save()
        print("对局已保存（#%s），可在“继续对局”中恢复。" % self.game_id)

    def _finish(self, winner_side, forfeit=False):
        self._flush(force=True)
        end_time = time.time()
        winner_id = self.players[winner_side].player_id if winner_side is not None else None
        sequence = self._sequence_string()
        total = len(self.history)
        if forfeit:
            self.db.mark_forfeit(self.game_id, winner_id, end_time, total, sequence)
            self.result = "FORFEIT"
        else:
            self.db.finish_game(self.game_id, winner_id, end_time, total, sequence)
            self.result = "DRAW" if winner_side is None else "WIN"
        self.finished = True
        self.winner_side = winner_side
        self._clear_exit_marker()
        self._print_result(forfeit)

    def _print_result(self, forfeit):
        print(self._render_board())
        if self.winner_side is None:
            print("对局结束：和棋。")
            return
        winner = self.players[self.winner_side].name
        loser = self.players[1 - self.winner_side].name
        if forfeit:
            print("对局结束：%s 认输，%s 获胜！" % (loser, winner))
        else:
            print("对局结束：恭喜 %s 获胜！" % winner)
