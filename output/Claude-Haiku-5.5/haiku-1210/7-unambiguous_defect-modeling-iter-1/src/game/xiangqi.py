"""Chinese Chess battle: board, move execution, special rules and tips."""
import re

from game import xiangqi_rules as rules
from game.base import BaseBattle
from game.evaluator import SituationEvaluator

MOVE_PATTERN = re.compile(r"^\s*([a-iA-I])([0-9])\s*-?\s*([a-iA-I])([0-9])\s*$")
NO_CAPTURE_DRAW_PLIES = 120
STYLE_SPACING = {"compact": "", "standard": " ", "expanded": "  "}
COLOR_NAMES = {rules.RED: "红方", rules.BLACK: "黑方"}


class XiangqiBoard:
    """10x9 board. grid[row][col] holds a piece code or None."""

    ROWS = rules.ROWS
    COLUMNS = rules.COLS

    def __init__(self):
        self.rows = rules.ROWS
        self.columns = rules.COLS
        self.grid = [[None] * rules.COLS for _ in range(rules.ROWS)]

    def setup_initial(self):
        self.grid = rules.initial_grid()

    def place_piece(self, row, col, piece):
        """Place a piece; piece None clears the cell."""
        self.grid[row][col] = piece

    def get_piece(self, row, col):
        return self.grid[row][col]

    def render(self, style="standard"):
        spacing = STYLE_SPACING.get(style, " ")
        lines = ["    " + spacing.join("abcdefghi")]
        for r in range(rules.ROWS):
            label = 9 - r
            symbols = [piece if piece else "+" for piece in self.grid[r]]
            lines.append(f"{label:>2}  " + spacing.join(symbols))
            if r == 4:
                lines.append("    ~~~~~~  楚 河      漢 界  ~~~~~~")
        lines.append("    (大写为红方，小写为黑方；红方在下)")
        return "\n".join(lines)


class XiangqiGame(BaseBattle):
    """A Chinese Chess battle. Player1 plays Red and moves first."""

    GAME_TYPE = "xiangqi"

    def __init__(self, player1, player2, db_manager, config_manager):
        super().__init__(player1, player2, db_manager, config_manager, rules.RED, rules.BLACK)
        self.board = XiangqiBoard()
        self.board.setup_initial()
        self.evaluator = SituationEvaluator()
        self.no_capture_plies = 0
        self.last_move = None
        self.move_log = []

    def color_symbol(self, color):
        return COLOR_NAMES[color]

    def color_name(self, color):
        return COLOR_NAMES[color]

    # ----- parsing and rules --------------------------------------------
    def _parse_move(self, text):
        if not isinstance(text, str):
            return None
        match = MOVE_PATTERN.match(text)
        if not match:
            return None
        start = rules.parse_square(match.group(1) + match.group(2))
        end = rules.parse_square(match.group(3) + match.group(4))
        if start is None or end is None:
            return None
        return start[0], start[1], end[0], end[1]

    def _is_valid_move(self, from_row, from_col, to_row, to_col):
        return rules.is_legal_move(self.board.grid, from_row, from_col, to_row, to_col)

    def is_in_check(self, color):
        return rules.is_in_check(self.board.grid, color)

    # ----- moves ---------------------------------------------------------
    def make_move(self, text):
        if self.is_finished:
            return False, "对局已结束"
        parsed = self._parse_move(text)
        if parsed is None:
            return False, "走法格式错误，请输入如 b2b4 或 b2 b4（列 a-i，行 0-9）"
        fr, fc, tr, tc = parsed
        piece = self.board.get_piece(fr, fc)
        if piece is None:
            return False, "起点没有棋子"
        color = rules.color_of(piece)
        if color != self.current_color:
            return False, f"这是{COLOR_NAMES[color]}的棋子，现在轮到{COLOR_NAMES[self.current_color]}"
        if not self._is_valid_move(fr, fc, tr, tc):
            return False, "不符合走子规则，或会使己方将帅被将军"

        captured = self.board.get_piece(tr, tc)
        prev_no_capture = self.no_capture_plies
        rules.apply_move_on_grid(self.board.grid, fr, fc, tr, tc)
        self.no_capture_plies = 0 if captured is not None else self.no_capture_plies + 1
        token = rules.square_name(fr, fc) + rules.square_name(tr, tc)
        self.tokens.append(token)
        self.move_log.append((fr, fc, tr, tc))
        self.last_move = (fr, fc, tr, tc, captured, prev_no_capture, color)
        self.can_undo = True

        opponent = self.opponent_color(color)
        mover_name = self.player_of(color).name
        if captured is not None and captured.upper() == "K":
            self._finish(color, "checkmate", f"{mover_name} 吃将")
            return True, f"{COLOR_NAMES[color]}吃掉了将帅，{mover_name} 获胜！"

        if not rules.generate_legal_moves(self.board.grid, opponent):
            if rules.is_in_check(self.board.grid, opponent):
                self._finish(color, "checkmate", f"{mover_name} 将死对方")
                return True, f"将死！{mover_name} 获胜"
            # Stalemate: the side that cannot move loses.
            self._finish(color, "stalemate", f"对方无子可动，{mover_name} 获胜")
            return True, f"困毙：对方无合法走法，{mover_name} 获胜"

        if self.no_capture_plies >= NO_CAPTURE_DRAW_PLIES:
            self._finish(None, "move_limit", "连续走子无吃子")
            return True, "连续走子无吃子，判和"

        self.current_color = opponent
        self._sync()
        message = f"{COLOR_NAMES[color]}走子 {token}"
        if captured is not None:
            message += f"，吃掉 {captured}"
        if rules.is_in_check(self.board.grid, opponent):
            message += "，将军！"
        return True, message

    def _revert_last(self):
        fr, fc, tr, tc, captured, prev_no_capture, color = self.last_move
        grid = self.board.grid
        grid[fr][fc] = grid[tr][tc]
        grid[tr][tc] = captured
        self.no_capture_plies = prev_no_capture
        self.current_color = color
        self.last_move = None
        if self.move_log:
            self.move_log.pop()

    # ----- tips ----------------------------------------------------------
    def tip(self):
        best = self.evaluator.best_move(self.board.grid, self.current_color)
        if best is None:
            return "提示：当前没有可行走法。"
        fr, fc, tr, tc, score = best
        lines = [
            f"提示：建议走 {rules.square_name(fr, fc)} -> {rules.square_name(tr, tc)}",
            f"局面评估（红方视角）：{score:+d}",
        ]
        if self.move_log:
            review = self.evaluator.review_recent_moves(self.move_log)
            if review:
                lines.append("最近走法回顾：")
                lines.extend(review)
        return "\n".join(lines)

    # ----- display -------------------------------------------------------
    def render(self):
        header = (
            f"中国象棋  红方：{self.player1.name}（{self.player1.player_id}）  "
            f"黑方：{self.player2.name}（{self.player2.player_id}）"
        )
        return header + "\n" + self.board.render(self.display_style)
