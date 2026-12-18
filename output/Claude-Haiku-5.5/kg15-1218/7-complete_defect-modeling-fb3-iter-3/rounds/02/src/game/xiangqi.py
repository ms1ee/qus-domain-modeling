"""Chinese Chess (Xiangqi) battle module."""

import re

from .base_game import BaseGame
from .minimax import MinimaxEvaluator
from .xiangqi_board import COLS, PIECE_NAMES, RED, BLACK, ROWS, XiangqiBoard

__all__ = ["XiangqiGame", "XiangqiBoard"]

MOVE_PATTERN = re.compile(r"^([a-i])(\d)([a-i])(\d)$")
COLUMN_LETTERS = "abcdefghi"
SPACING = {"compact": " ", "standard": "  ", "expanded": "   "}


class XiangqiGame(BaseGame):
    GAME_TYPE = "xiangqi"

    def __init__(self, player1, player2, db_manager, config_manager):
        super().__init__(player1, player2, db_manager, config_manager)
        self.board = XiangqiBoard()
        self.evaluator = MinimaxEvaluator(search_depth=2)

    def side_color(self, side):
        return RED if side == 0 else BLACK

    def _is_valid_move(self, from_row, from_col, to_row, to_col):
        """True when the side to move owns the piece and the move is legal."""
        return self.board.is_legal_move(from_row, from_col, to_row, to_col,
                                        self.side_color(self.turn))

    @staticmethod
    def _parse_notation(notation):
        match = MOVE_PATTERN.match(notation)
        return (int(match.group(2)), COLUMN_LETTERS.index(match.group(1)),
                int(match.group(4)), COLUMN_LETTERS.index(match.group(3)))

    # ----- hooks -----
    def _parse_move(self, text):
        cleaned = re.sub(r"[\s\-]", "", text).lower()
        if not MOVE_PATTERN.match(cleaned):
            raise ValueError("走法格式错误，应为 起点+终点，如 h2e2（列 a-i，行 0-9，0 为黑方底线）")
        return cleaned

    def _validate(self, notation):
        fr, fc, tr, tc = self._parse_notation(notation)
        color = self.side_color(self.turn)
        piece = self.board.piece_at(fr, fc)
        if piece is None:
            return "起点没有棋子"
        if self.board.color_of(piece) != color:
            return "这不是你的棋子"
        target = self.board.piece_at(tr, tc)
        if target is not None and self.board.color_of(target) == color:
            return "不能吃自己的棋子"
        if not self._is_valid_move(fr, fc, tr, tc):
            return "该走法不符合象棋规则，或会导致己方被将军"
        return None

    def _apply(self, notation):
        fr, fc, tr, tc = self._parse_notation(notation)
        captured = self.board.apply_move(fr, fc, tr, tc)
        return {"coords": (fr, fc, tr, tc), "captured": captured}

    def _revert(self, undo, notation):
        fr, fc, tr, tc = undo["coords"]
        self.board.undo_move(fr, fc, tr, tc, undo["captured"])

    def _check_result(self, record):
        mover = record["side"]
        captured = record["undo"]["captured"]
        if captured is not None and captured.upper() == "K":
            return mover, f"{self.players[mover].name} 吃掉将帅，获胜"
        opponent_color = self.side_color(self.turn)
        if not self.board.legal_moves(opponent_color):
            return mover, f"{self.players[self.turn].name} 无棋可走，{self.players[mover].name} 获胜"
        return None

    def _warnings(self, record):
        if self.board.in_check(self.side_color(self.turn)):
            return ["将军！"]
        return []

    def _show_tip(self):
        color = self.side_color(self.turn)
        move, score = self.evaluator.best_move(self.board, color)
        if move is None:
            print("当前没有可用走法。")
            return
        fr, fc, tr, tc = move
        notation = f"{COLUMN_LETTERS[fc]}{fr}{COLUMN_LETTERS[tc]}{tr}"
        print(f"提示：建议走 {notation}（局面评估 {score / 100:+.1f}，"
              f"搜索深度 {self.evaluator.search_depth}）")

    def render(self):
        sep = SPACING.get(self.config.display_mode, SPACING["standard"])
        lines = ["   " + sep.join(COLUMN_LETTERS)]
        for r in range(ROWS):
            cells = []
            for c in range(COLS):
                piece = self.board.grid[r][c]
                if piece is None:
                    cells.append("+")
                else:
                    color = self.board.color_of(piece)
                    cells.append(PIECE_NAMES[color][piece.upper()])
            lines.append(f"{r:>2} " + sep.join(cells))
            if r == 4:
                lines.append("   " + "楚 河" + " " * (COLS * 2) + "汉 界")
        return "\n".join(lines)
