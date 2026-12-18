"""Shared lifecycle, persistence, rendering helpers and command loop for board games."""

import time

CACHE_INTERVAL = 5
QUIT_COMMANDS = ("q", "quit", "退出", "save", "保存")
UNDO_COMMANDS = ("u", "undo", "悔棋")
FORFEIT_COMMANDS = ("f", "forfeit", "认输")
HELP_COMMANDS = ("h", "help", "帮助")
TIP_COMMANDS = ("tip", "提示")
STYLE_WIDTHS = {"compact": 1, "standard": 2, "expanded": 3}


def display_width(text):
    width = 0
    for ch in text:
        width += 2 if ord(ch) >= 0x2E80 else 1
    return width


def pad_cell(text, width):
    return text + " " * max(0, width - display_width(text))


def render_grid(row_count, col_count, cell_text, row_label, col_label, style,
                river_after=None, river_text=None):
    """Render a board grid with column header and row labels."""
    width = STYLE_WIDTHS.get(style, STYLE_WIDTHS["standard"])
    header = "   " + "".join(pad_cell(col_label(c), width) for c in range(col_count))
    lines = [header.rstrip()]
    for r in range(row_count):
        cells = "".join(pad_cell(cell_text(r, c), width) for c in range(col_count))
        lines.append(f"{row_label(r):>2} {cells}".rstrip())
        if river_after is not None and r == river_after and river_text:
            lines.append(river_text)
    return "\n".join(lines)


class BaseGame:
    """Common flow for two-player games.

    Constructing a game does not start it and does not read input.
    """

    GAME_TYPE = ""
    GAME_NAME = ""
    SUPPORTS_TIPS = False
    MOVE_HINT = ""

    def __init__(self, player1, player2, db_manager, config_manager):
        self.player1 = player1
        self.player2 = player2
        self.db = db_manager
        self.config = config_manager
        self.game_id = None
        self.start_time = None
        self.moves = []
        self.started = False
        self.finished = False
        self.suspended = False
        self.winner = None
        self._unsaved = 0
        self._can_undo = False

    # ------------------------------------------------------------------
    @property
    def current_player(self):
        return self.player1 if len(self.moves) % 2 == 0 else self.player2

    def _opponent_of(self, player):
        return self.player2 if player is self.player1 else self.player1

    # ------------------------------------------------------------------
    def start(self):
        if self.started:
            return
        self.start_time = time.time()
        self.game_id = self.db.create_game_record(
            self.GAME_TYPE, self.player1.player_id, self.player2.player_id, self.start_time
        )
        self.started = True
        self.config.set_unfinished_game_id(self.game_id)
        self._record_log("START", f"{self.GAME_NAME}对局开始：{self.player1.name} vs {self.player2.name}")

    def resume(self, game_id, start_time, move_tokens):
        """Rebuild the position from stored moves (data recovery)."""
        if self.started:
            raise RuntimeError("game already started")
        self.game_id = game_id
        self.start_time = start_time
        self.started = True
        for token in move_tokens:
            if self._apply_token(token) is None:
                raise ValueError(f"存档走法 {token} 无法通过规则校验")
        self._unsaved = 0
        self._can_undo = False
        self.config.set_unfinished_game_id(game_id)
        self._record_log("RESUME", f"从存档恢复对局，共 {len(self.moves)} 步")

    def run(self):
        if self.finished:
            print("该对局已结束。")
            return True
        if not self.started:
            self.start()
        print("输入 h 查看操作帮助。")
        self.show()
        while not (self.finished or self.suspended):
            try:
                text = input(self._prompt())
            except (EOFError, KeyboardInterrupt):
                print()
                self.suspend()
                break
            text = text.strip()
            if not text:
                continue
            command = text.lower()
            if command in QUIT_COMMANDS:
                self.suspend()
                break
            if command in UNDO_COMMANDS:
                self.undo()
            elif command in FORFEIT_COMMANDS:
                self.forfeit()
            elif command in HELP_COMMANDS:
                self.print_help()
            elif command in TIP_COMMANDS and self.SUPPORTS_TIPS:
                self.show_tip()
            else:
                self._try_player_move(text)
        return self.finished

    def suspend(self):
        if self.finished or self.suspended:
            return
        self.suspended = True
        if self.game_id is not None:
            self._persist(force=True)
            self._record_log("SUSPEND", f"对局暂停，已保存至第 {len(self.moves)} 步")
            self.config.set_unfinished_game_id(self.game_id)
        print("对局已保存，可在主菜单选择“继续对局”恢复。")

    def forfeit(self):
        loser = self.current_player
        winner = self._opponent_of(loser)
        self._record_log("FORFEIT", f"{loser.name} 认输")
        self._finish(winner)

    def undo(self):
        if not self.moves:
            print("当前没有可以悔的棋。")
            return
        if not self._can_undo:
            print("只能撤销最后一步棋。")
            return
        token = self.moves[-1]
        self._undo_last()
        self.moves.pop()
        self._can_undo = False
        self._record_log("UNDO", f"撤销走法 {token}")
        self._persist(force=True)
        self.show()

    def show(self):
        style = self.config.get_display_style()
        print()
        print(f"=== {self.GAME_NAME}  第 {len(self.moves)} 步  |  "
              f"{self.player1.name} vs {self.player2.name} ===")
        print(self.render_board(style))
        print(f"当前行棋：{self.current_player.name}")

    def show_tip(self):
        print("当前棋类不支持提示功能。")

    def print_help(self):
        hint = "t/提示 " if self.SUPPORTS_TIPS else ""
        print("可用指令：")
        print(f"  走子：{self.MOVE_HINT}")
        print(f"  u/悔棋（仅可撤销最后一步） f/认输  {hint}q/保存退出")

    # ------------------------------------------------------------------
    def _prompt(self):
        return f"[{self.current_player.name}] 请输入走法({self.MOVE_HINT}): "

    def _try_player_move(self, text):
        mover = self.current_player
        notation = self._apply_token(text)
        if notation is None:
            print(f"走法无效：{self._invalid_reason(text)}")
            return
        self._after_move(mover, notation)

    def _after_move(self, mover, notation):
        self._can_undo = True
        self._unsaved += 1
        self._record_log("MOVE", f"{mover.name} 走子 {notation}（第 {len(self.moves)} 步）")
        self._persist()
        self.show()
        over, winner = self._check_game_over(mover)
        if over:
            self._finish(winner)

    def _finish(self, winner):
        if self.finished:
            return
        self.finished = True
        self.winner = winner
        end_time = time.time()
        winner_id = winner.player_id if winner is not None else None
        self.db.finish_game(self.game_id, winner_id, end_time, len(self.moves), " ".join(self.moves))
        self._unsaved = 0
        self.db.add_log(self.game_id, "FINISH",
                        f"对局结束，胜者：{winner.name if winner else '平局'}", end_time)
        self.config.set_unfinished_game_id(None)
        if winner is not None:
            print(f"\n对局结束！胜者：{winner.name}")
        else:
            print("\n对局结束，双方平局。")

    def _persist(self, force=False):
        if self.game_id is None or self.finished:
            return
        if force or self._unsaved >= CACHE_INTERVAL:
            self.db.save_progress(self.game_id, len(self.moves), " ".join(self.moves))
            self._unsaved = 0

    def _record_log(self, operation_type, content):
        if self.game_id is None:
            return
        self.db.add_log(self.game_id, operation_type, content, time.time())

    # ------------------------------------------------------------------
    # Hooks implemented by subclasses
    def _apply_token(self, token):
        """Validate and apply a move; append it to self.moves. Return notation or None."""
        raise NotImplementedError

    def _undo_last(self):
        """Revert the board state of the last move (self.moves is popped by the caller)."""
        raise NotImplementedError

    def _invalid_reason(self, text):
        return "走法无效。"

    def _check_game_over(self, mover):
        """Return (is_over, winner_player_or_None)."""
        return False, None

    def render_board(self, style):
        raise NotImplementedError
