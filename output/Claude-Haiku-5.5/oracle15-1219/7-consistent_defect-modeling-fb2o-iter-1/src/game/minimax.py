"""Minimax situation evaluation, used only to produce tips for Xiangqi."""
import math

from game.xiangqi_rules import apply_move, is_red, legal_moves

PIECE_VALUES = {"K": 10000, "A": 200, "E": 200, "H": 420, "R": 900, "C": 450, "P": 100}
CROSSED_SOLDIER_BONUS = 60
MATE_SCORE = 100000


class MinimaxEvaluator:
    """Depth-limited minimax over legal moves that scores positions for tips."""

    def __init__(self, tip_window_moves=10, search_depth=2):
        self.tip_window_moves = tip_window_moves
        self.search_depth = search_depth
        self.evaluation_score = 0.0

    def evaluate(self, grid):
        """Static evaluation from Red's perspective (positive favours Red)."""
        score = 0
        for r, row in enumerate(grid):
            for piece in row:
                if piece is None:
                    continue
                red = is_red(piece)
                kind = piece.upper()
                value = PIECE_VALUES[kind]
                if kind == "P":
                    crossed = r <= 4 if red else r >= 5
                    if crossed:
                        value += CROSSED_SOLDIER_BONUS
                score += value if red else -value
        return float(score)

    def _search(self, grid, red_to_move, depth):
        moves = legal_moves(grid, red_to_move)
        if not moves:
            return -MATE_SCORE if red_to_move else MATE_SCORE
        if depth <= 0:
            return self.evaluate(grid)
        if red_to_move:
            best = -math.inf
            for move in moves:
                value = self._search(apply_move(grid, *move), False, depth - 1)
                best = max(best, value)
            return best
        best = math.inf
        for move in moves:
            value = self._search(apply_move(grid, *move), True, depth - 1)
            best = min(best, value)
        return best

    def get_tip(self, grid, red_to_move, move_history=None):
        """Return {'move': (fr,fc,tr,tc), 'score': float, 'window': [...]} or None.

        The recent window (last `tip_window_moves` tokens) is returned so the caller can
        present the recent-move context used for the tip.
        """
        moves = legal_moves(grid, red_to_move)
        if not moves:
            return None
        window = list(move_history or [])[-self.tip_window_moves:]
        best_move = None
        best_value = None
        for move in moves:
            child = apply_move(grid, *move)
            value = self._search(child, not red_to_move, max(0, self.search_depth - 1))
            perspective = value if red_to_move else -value
            if best_value is None or perspective > best_value:
                best_value = perspective
                best_move = move
        self.evaluation_score = best_value
        return {"move": best_move, "score": best_value, "window": window}
