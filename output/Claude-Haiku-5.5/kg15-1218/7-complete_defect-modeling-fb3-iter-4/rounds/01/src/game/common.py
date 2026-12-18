"""Shared battle infrastructure: move caching, board formatting and the turn loop."""
import time

from data.database import STATUS_IN_PROGRESS

BATCH_SIZE = 5
SPACING = {"compact": 1, "standard": 2, "expanded": 3}
RESULT_TEXT = {
    "five_in_row": "五连获胜",
    "checkmate": "将死对方",
    "stalemate": "对方无子可动（困毙）",
    "forfeit": "认输",
}


def normalize_style(style):
    return style if style in SPACING else "standard"


def format_grid(cells, row_labels, col_labels, style="standard",
                river_after=None, river_text=""):
    """Render a grid of single-character cells as ASCII text.

    style: 'compact' (tight), 'standard' (default), 'expanded' (blank lines between rows).
    river_after: optional row index after which river_text is inserted.
    """
    style = normalize_style(style)
    gap = " " * SPACING[style]
    lines = ["   " + gap.join(col_labels)]
    last = len(cells) - 1
    for index, (label, row) in enumerate(zip(row_labels, cells)):
        lines.append(f"{label:>2} " + gap.join(row))
        if river_after is not None and index == river_after:
            lines.append(river_text)
        if style == "expanded" and index < last:
            lines.append("")
    return "\n".join(lines)


class BattleCache:
    """Buffers moves and signals when a batch should be flushed to storage."""

    def __init__(self, batch_size=BATCH_SIZE):
        self.batch_size = batch_size
        self.pending_moves = []
        self.last_flushed_at = None

    def add(self, move):
        self.pending_moves.append(move)

    def should_flush(self):
        return len(self.pending_moves) >= self.batch_size

    def mark_flushed(self):
        self.pending_moves = []
        self.last_flushed_at = int(time.time())


class BaseBattle:
    """Common battle flow shared by Gomoku and Xiangqi.

    Subclasses implement: render_board, parse_input, apply_token,
    check_end_after_move and optionally handle_command / help_text.
    Move tokens are kept in self.moves; the player to move is determined
    by the move count (player1 moves first).
    """

    GAME_TYPE = ""
    TITLE = ""
    SIDE_NAMES = ("先手", "后手")

    def __init__(self, player1, player2, db_manager, config_manager):
        if player1.player_id == player2.player_id:
            raise ValueError("两名玩家不能相同")
        self.player1 = player1
        self.player2 = player2
        self.db = db_manager
        self.config = config_manager
        self.game_id = None
        self.start_time = None
        self.moves = []
        self.cache = BattleCache(BATCH_SIZE)
        self.finished = False
        self.suspended = False
        self.winner = None
        self.victory_result = None

    # ----- helpers -----------------------------------------------------------
    def player_to_move(self):
        return self.player1 if len(self.moves) % 2 == 0 else self.player2

    def opponent_of(self, player):
        return self.player2 if player.player_id == self.player1.player_id else self.player1

    def side_label(self, player):
        if player.player_id == self.player1.player_id:
            return self.SIDE_NAMES[0]
        return self.SIDE_NAMES[1]

    def render(self):
        style = self.config.get_display_style() if self.config else "standard"
        return self.render_board(style)

    def help_text(self):
        return "输入走法，或输入 help 查看帮助，forfeit 认输，quit 暂存对局并返回菜单。"

    # ----- hooks for subclasses ---------------------------------------------
    def render_board(self, style):
        raise NotImplementedError

    def parse_input(self, text):
        """Convert user text into a canonical move token, or None if malformed."""
        raise NotImplementedError

    def apply_token(self, token):
        """Validate and apply a move token for the side to move. Returns bool.

        Must not modify self.moves; the caller appends the token on success.
        """
        raise NotImplementedError

    def check_end_after_move(self, mover):
        """Called after a valid move is appended. Returns a reason string or None."""
        return None

    def handle_command(self, command):
        """Handle game-specific commands. Returns True if the command was consumed."""
        return False

    # ----- persistence -------------------------------------------------------
    def start(self):
        self.start_time = int(time.time())
        self.game_id = self.db.create_game_record(
            self.GAME_TYPE,
            self.player1.player_id,
            self.player2.player_id,
            self.start_time,
        )
        self.config.set_unfinished_battle(self.game_id)
        self.db.add_operation_log(
            self.game_id, "start",
            f"{self.player1.name} vs {self.player2.name}",
        )

    def resume(self, record):
        """Restore an unfinished battle from its stored record by replaying moves."""
        if record["status"] != STATUS_IN_PROGRESS:
            raise ValueError("只能继续未完成的对局")
        self.game_id = record["game_id"]
        self.start_time = record["start_time"]
        for token in (record["move_sequence"] or "").split():
            if not self.apply_token(token):
                raise ValueError(f"对局 #{self.game_id} 的走法记录损坏：{token}")
            self.moves.append(token)
        self.cache.mark_flushed()
        self.config.set_unfinished_battle(self.game_id)
        self.db.add_operation_log(
            self.game_id, "resume", f"restored {len(self.moves)} moves"
        )

    def _flush(self):
        """Write the full move sequence to storage (batch flush)."""
        self.db.update_game_moves(self.game_id, " ".join(self.moves), len(self.moves))
        self.cache.mark_flushed()

    def _suspend(self):
        if self.finished or self.game_id is None:
            return
        self._flush()
        self.db.add_operation_log(self.game_id, "suspend", f"{len(self.moves)} moves")
        self.config.set_unfinished_battle(self.game_id)
        self.suspended = True

    def _finish(self, winner, reason):
        self.finished = True
        self.winner = winner
        self.victory_result = reason
        self.db.finish_game(
            self.game_id,
            winner.player_id if winner else None,
            int(time.time()),
            len(self.moves),
            " ".join(self.moves),
            reason,
        )
        self.cache.mark_flushed()
        self.db.add_operation_log(self.game_id, "finish", reason)
        self.config.set_unfinished_battle(None)

    # ----- interaction loop --------------------------------------------------
    def _read(self, prompt):
        try:
            return input(prompt).strip()
        except EOFError:
            return "quit"

    def _confirm(self, prompt):
        return self._read(prompt).lower() in ("y", "yes", "是")

    def _play_turn(self):
        mover = self.player_to_move()
        print()
        print(self.render())
        print(f"轮到 {mover.name}（{self.side_label(mover)}）行动")
        text = self._read("请输入走法 > ")
        if not text:
            return
        command = text.lower()
        if command in ("quit", "menu", "exit"):
            self._suspend()
            print("对局已暂存，可通过“Continue Battle”恢复。")
            return
        if command == "help":
            print(self.help_text())
            return
        if command == "forfeit":
            if self._confirm("确认认输吗？(y/n) > "):
                self._finish(self.opponent_of(mover), "forfeit")
            return
        if self.handle_command(command):
            return
        token = self.parse_input(text)
        if token is None:
            print("输入格式错误，请按规定格式重新输入。")
            return
        if not self.apply_token(token):
            print("非法走法：该走法不符合规则，请重新输入。")
            return
        self.moves.append(token)
        self.db.add_operation_log(self.game_id, "move", f"{mover.name} {token}")
        self.cache.add(token)
        if self.cache.should_flush():
            self._flush()
        reason = self.check_end_after_move(mover)
        if reason:
            self._finish(mover, reason)

    def run(self):
        """Run the interactive battle loop until the game ends or is suspended."""
        if self.game_id is None:
            self.start()
        print(f"\n=== {self.TITLE} 对局 #{self.game_id}："
              f"{self.player1.name} vs {self.player2.name} ===")
        print(self.help_text())
        try:
            while not self.finished and not self.suspended:
                self._play_turn()
        except KeyboardInterrupt:
            self._suspend()
            raise
        if self.finished and self.winner is not None:
            print(f"\n对局结束：{self.winner.name}（{self.side_label(self.winner)}）获胜，"
                  f"结果：{RESULT_TEXT.get(self.victory_result, self.victory_result)}")
