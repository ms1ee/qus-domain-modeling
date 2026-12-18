"""Minimax (alpha-beta) situation evaluator used for Xiangqi tips only."""

import math

RED = "red"
BLACK = "black"
PIECE_VALUES = {"K": 0, "A": 20, "E": 20, "H": 40, "R": 90, "C": 45, "P": 10}
SOLDIER_RIVER_BONUS = 15
MATE_SCORE = 100000


class MinimaxEvaluator:
    """Material + soldier-advancement evaluation, searched with minimax.

    Scores are always from Red's perspective (positive favours Red).
    The engine is never used to play automatically; it only produces tips.
    """

    def __init__(self, search_depth=2, tip_window_moves=10):
        self.search_depth = search_depth
        self.tip_window_moves = tip_window_moves

    def evaluate(self, grid):
        score = 0
        for r, row in enumerate(grid):
            for c, piece in enumerate(row):
                if piece is None:
                    continue
                kind = piece.upper()
                value = PIECE_VALUES.get(kind, 0)
                if kind == "P" and ((piece.isupper() and r <= 4) or (piece.islower() and r >= 5)):
                    value += SOLDIER_RIVER_BONUS
                score += value if piece.isupper() else -value
        return score

    def _search(self, grid, color, depth, alpha, beta, moves_fn, apply_fn):
        if depth == 0:
            return self.evaluate(grid)
        moves = moves_fn(grid, color)
        if not moves:
            # Side to move has no legal move: it loses (checkmate or stalemate).
            return -MATE_SCORE if color == RED else MATE_SCORE
        maximizing = color == RED
        opponent = BLACK if maximizing else RED
        best = -math.inf if maximizing else math.inf
        for move in moves:
            child = apply_fn(grid, *move)
            score = self._search(child, opponent, depth - 1, alpha, beta, moves_fn, apply_fn)
            if maximizing:
                best = max(best, score)
                alpha = max(alpha, best)
            else:
                best = min(best, score)
                beta = min(beta, best)
            if beta <= alpha:
                break
        return best

    def suggest(self, grid, color, moves_fn, apply_fn):
        """Best move for `color` searched to `search_depth` plies.

        moves_fn(grid, color) -> list of (fr, fc, tr, tc); apply_fn(grid, fr, fc, tr, tc) -> new grid.
        """
        maximizing = color == RED
        opponent = BLACK if maximizing else RED
        best_move = None
        best_score = -math.inf if maximizing else math.inf
        for move in moves_fn(grid, color):
            child = apply_fn(grid, *move)
            score = self._search(child, opponent, self.search_depth - 1,
                                 -math.inf, math.inf, moves_fn, apply_fn)
            if (maximizing and score > best_score) or (not maximizing and score < best_score):
                best_move, best_score = move, score
        if best_move is None:
            return {"best_move": None, "score": self.evaluate(grid), "depth": self.search_depth}
        return {"best_move": best_move, "score": best_score, "depth": self.search_depth}

    def review_recent(self, snapshots, window=None):
        """Evaluate the most recent moves. Returns [(step_number, score)]."""
        window = self.tip_window_moves if window is None else window
        start = max(0, len(snapshots) - window)
        return [(index + 1, self.evaluate(snapshots[index]))
                for index in range(start, len(snapshots))]
