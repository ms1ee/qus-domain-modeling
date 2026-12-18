"""Shared battle flow for board games: input loop, undo, forfeit, cache flushing and recovery."""

import time

CACHE_INTERVAL = 5
STYLE_SEPARATORS = {"compact": "", "standard": " ", "expanded": "   "}
HELP_TEXT = (
    "可用指令：\n"
    "  落子: 输入坐标，例如 {example}\n"
    "  u  悔棋（仅可撤销上一步）\n"
    "  t  提示\n"
    "  f  认输\n"
    "  h  帮助\n"
    "  q  保存并退出（对局可稍后继续）"
)


def render_grid(col_labels, row_labels, cells, style="standard", river_after=None, river_text=""):
    """Draw a grid of single-cell strings with labels in the requested display style."""
    separator = STYLE_SEPARATORS.get(style, " ")
    width = max(len(str(label)) for label in row_labels)
    lines = [" " * (width + 1) + separator.join(col_labels)]
    last = len(cells) - 1
    for r, row_cells in enumerate(cells):
        label = str(row_labels[r]).rjust(width)
        lines.append(f"{label} " + separator.join(row_cells))
        if style == "expanded" and r < last:
            lines.append("")
        if river_after is not None and r == river_after:
            lines.append(river_text)
            if style == "expanded":
                lines.append("")
    return "\n".join(lines)


class BaseGame:
    GAME_TYPE = ""
    GAME_NAME = ""
    EXAMPLE_MOVE = ""

    def __init__(self, player1, player2, db_manager, config_manager):
        self.player1 = player1
        self.player2 = player2
        self.db = db_manager
        self.config = config_manager
        self.game_id = None
        self.start_time = None
        self.notations = []
        self.turn_index = 0
        self.finished = False
        self.winner = None
        self.pending_messages = []
        self._unsaved_moves = 0
        self._can_undo = False

    # ----- lifecycle -----------------------------------------------------------
    def start(self):
        if self.game_id is not None:
            return self.game_id
        self.start_time = time.time()
        self.game_id = self.db.create_game_record(
            self.GAME_TYPE, self.player1.player_id, self.player2.player_id, self.start_time
        )
        self.db.add_operation_log(
            self.game_id, "START", f"{self.GAME_NAME}: {self.player1.name} vs {self.player2.name}"
        )
        return self.game_id

    def resume(self, game_id, start_time, move_sequence):
        """Restore an unfinished battle by replaying its recorded moves."""
        if self.game_id is not None:
            raise RuntimeError("game already started")
        self.game_id = game_id
        self.start_time = start_time
        tokens = move_sequence.split() if move_sequence else []
        for index, token in enumerate(tokens, start=1):
            move = self._parse(token)
            error = self._check_move(move)
            if error:
                raise ValueError(f"第 {index} 步 '{token}' 无效：{error}")
            result = self._apply(move)
            self.notations.append(self._notation(move))
            self.turn_index ^= 1
            if result is not None:
                raise ValueError(f"第 {index} 步之后对局已经结束，记录数据不一致")
        self.pending_messages.clear()
        self._can_undo = bool(self.notations)
        self.db.add_operation_log(self.game_id, "RESUME", f"恢复 {len(self.notations)} 步")
        return self

    def play(self):
        """Interactive loop. Returns 'finished' or 'suspended'."""
        if self.finished:
            print("该对局已结束。")
            return "finished"
        if self.game_id is None:
            self.start()
        print(f"\n===== {self.GAME_NAME} 对局 (编号 {self.game_id}) =====")
        print(f"先手: {self.player1.name}    后手: {self.player2.name}")
        print(HELP_TEXT.format(example=self.EXAMPLE_MOVE))
        self._show_board()
        try:
            while not self.finished:
                prompt = (f"[{self._player_name(self.turn_index)} · "
                          f"{self._side_label(self.turn_index)}] 请输入: ")
                if self._handle_input(input(prompt)) == "quit":
                    self.suspend()
                    print("对局已保存，可通过'继续对局'恢复。")
                    return "suspended"
        except (EOFError, KeyboardInterrupt):
            self.suspend()
            print("\n检测到异常退出，当前对局已自动保存。")
            return "suspended"
        return "finished"

    def suspend(self):
        """Flush cached moves and mark this battle as unfinished."""
        if self.game_id is None or self.finished:
            return
        self.flush_cache()
        self.db.add_operation_log(self.game_id, "SUSPEND", f"保存于第 {len(self.notations)} 步")
        self.db.set_unfinished_game(self.game_id)

    def flush_cache(self):
        """Write buffered moves to the database (every CACHE_INTERVAL moves and on demand)."""
        if self.game_id is None:
            return
        self.db.update_game_progress(self.game_id, len(self.notations), self.move_sequence())
        self._unsaved_moves = 0

    def move_sequence(self):
        return " ".join(self.notations)

    # ----- input handling ------------------------------------------------------
    def _handle_input(self, raw):
        text = raw.strip()
        lowered = text.lower()
        if not text:
            print("输入不能为空，请输入坐标或指令（h 查看帮助）。")
            return None
        if lowered in ("u", "undo"):
            self.undo()
            return None
        if lowered in ("f", "forfeit"):
            confirm = input("确认认输？(y/n): ").strip().lower()
            if confirm == "y":
                self.forfeit()
            return None
        if lowered in ("q", "quit", "exit"):
            return "quit"
        if lowered in ("t", "tip"):
            print(self._tip())
            return None
        if lowered in ("h", "help"):
            print(HELP_TEXT.format(example=self.EXAMPLE_MOVE))
            return None
        move = self._parse(text)
        if move is None:
            print("输入无效：坐标格式错误，请参考帮助输入走法。")
            return None
        error = self._check_move(move)
        if error:
            print(error)
            return None
        self._commit_move(move)
        return None

    # ----- actions -------------------------------------------------------------
    def _commit_move(self, move):
        mover = self.turn_index
        notation = self._notation(move)
        result = self._apply(move)
        self.notations.append(notation)
        self.turn_index ^= 1
        self._can_undo = True
        self._unsaved_moves += 1
        self.db.add_operation_log(self.game_id, "MOVE", f"{self._player_name(mover)} {notation}")
        if self._unsaved_moves >= CACHE_INTERVAL:
            self.flush_cache()
        self._show_board()
        for message in self.pending_messages:
            print(message)
        self.pending_messages.clear()
        if result == "win":
            self._finish(self._player_by_index(mover))
        elif result == "draw":
            self._finish(None)

    def undo(self):
        if self.finished:
            return
        if not self._can_undo or not self.notations:
            print("只能撤销上一步操作，当前无法悔棋。")
            return
        last = self.notations[-1]
        self._undo()
        self.notations.pop()
        self.turn_index ^= 1
        self._can_undo = False
        self.db.add_operation_log(self.game_id, "UNDO", f"撤销 {last}")
        self.flush_cache()
        print(f"已撤销上一步 ({last})。")
        self._show_board()

    def forfeit(self):
        if self.finished:
            return
        loser = self._player_by_index(self.turn_index)
        winner = self._player_by_index(self.turn_index ^ 1)
        self.db.add_operation_log(self.game_id, "FORFEIT", f"{loser.name} 认输")
        print(f"{loser.name} 认输。")
        self._finish(winner)

    def _finish(self, winner):
        self.finished = True
        self.winner = winner
        winner_id = winner.player_id if winner is not None else None
        self.db.finish_game(self.game_id, winner_id, time.time(),
                            len(self.notations), self.move_sequence())
        self.db.add_operation_log(
            self.game_id, "FINISH", f"winner={winner.name if winner else 'draw'}"
        )
        self.db.clear_unfinished_game(self.game_id)
        self._unsaved_moves = 0
        if winner is not None:
            print(f"对局结束！恭喜 {winner.name} 获胜。")
        else:
            print("对局结束！双方平局。")

    # ----- helpers -------------------------------------------------------------
    def _player_by_index(self, index):
        return self.player1 if index == 0 else self.player2

    def _player_name(self, index):
        return self._player_by_index(index).name

    def _style(self):
        if self.config is None:
            return "standard"
        return self.config.get_display_style()

    def _show_board(self):
        print(self._render())
        print(f"当前第 {len(self.notations)} 手")

    # ----- hooks for subclasses ------------------------------------------------
    def _parse(self, text):
        raise NotImplementedError

    def _check_move(self, move):
        raise NotImplementedError

    def _apply(self, move):
        raise NotImplementedError

    def _undo(self):
        raise NotImplementedError

    def _notation(self, move):
        raise NotImplementedError

    def _render(self):
        raise NotImplementedError

    def _side_label(self, index):
        raise NotImplementedError

    def _tip(self):
        return "暂无可用提示。"
