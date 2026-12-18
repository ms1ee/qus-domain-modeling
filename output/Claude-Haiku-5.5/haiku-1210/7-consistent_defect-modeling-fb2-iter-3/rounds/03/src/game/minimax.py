"""Simple minimax evaluator for xiangqi tips (not used for AI opponents)."""

import math

from game.xiangqi import RED, legal_moves, apply_move, opponent, piece_color

MATERIAL = {"k": 10000, "a": 200, "e": 200, "h": 400, "r": 900, "c": 450, "p": 100}
SOLDIER_RIVER_BONUS = 50
MATE_SCORE = 100000


class MinimaxEvaluator:
    def __init__(self, search_depth=2):
        self.search_depth = search_depth
        self.evaluation_score = 0.0

    def evaluate(self, grid, perspective):
        """Material and river-crossing evaluation from `perspective`'s point of view."""
        score = 0
        for r, row in enumerate(grid):
            for piece in row:
                if piece is None:
                    continue
                value = MATERIAL[piece.lower()]
                if piece == "P" and r <= 4:
                    value += SOLDIER_RIVER_BONUS
                elif piece == "p" and r >= 5:
                    value += SOLDIER_RIVER_BONUS
                score += value if piece_color(piece) == perspective else -value
        return float(score)

    def _search(self, grid, side, root, depth, alpha, beta):
        if depth == 0:
            return self.evaluate(grid, root)
        moves = legal_moves(grid, side)
        if not moves:
            # No legal move means checkmate or stalemate, both losses.
            return -MATE_SCORE if side == root else MATE_SCORE
        if side == root:
            best = -math.inf
            for fr, fc, tr, tc in moves:
                child = apply_move(grid, fr, fc, tr, tc)
                value = self._search(child, opponent(side), root, depth - 1, alpha, beta)
                best = max(best, value)
                alpha = max(alpha, best)
                if alpha >= beta:
                    break
            return best
        best = math.inf
        for fr, fc, tr, tc in moves:
            child = apply_move(grid, fr, fc, tr, tc)
            value = self._search(child, opponent(side), root, depth - 1, alpha, beta)
            best = min(best, value)
            beta = min(beta, best)
            if alpha >= beta:
                break
        return best

    def best_move(self, grid, color):
        """Return ((from_row, from_col, to_row, to_col), score) for `color`."""
        moves = legal_moves(grid, color)
        if not moves:
            self.evaluation_score = -MATE_SCORE
            return None, self.evaluation_score
        best_move = None
        best_value = -math.inf
        alpha = -math.inf
        for fr, fc, tr, tc in moves:
            child = apply_move(grid, fr, fc, tr, tc)
            value = self._search(child, opponent(color), color,
                                 self.search_depth - 1, alpha, math.inf)
            if value > best_value:
                best_value = value
                best_move = (fr, fc, tr, tc)
            alpha = max(alpha, best_value)
        self.evaluation_score = best_value
        return best_move, best_value

    def evaluate_position(self, grid, color=RED):
        self.evaluation_score = self.evaluate(grid, color)
        return self.evaluation_score
