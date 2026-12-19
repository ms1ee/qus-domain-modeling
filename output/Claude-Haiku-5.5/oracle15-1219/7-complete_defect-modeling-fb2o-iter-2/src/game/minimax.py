"""Minimax evaluator used for Xiangqi tips (not for AI opponents)."""
import math

CHECKMATE_SCORE = 10000.0


class MinimaxEvaluator:
    PIECE_VALUES = {"K": 0.0, "A": 2.0, "E": 2.0, "H": 4.0, "R": 9.0, "C": 4.5, "P": 1.0}

    def __init__(self, search_depth=2):
        self.search_depth = search_depth
        self.lastScore = 0.0

    def material_score(self, game, color):
        """Material balance from the perspective of `color` (positive is better)."""
        score = 0.0
        for row in game.board.grid:
            for piece in row:
                if piece is None:
                    continue
                value = self.PIECE_VALUES.get(piece.upper(), 0.0)
                if game.color_of(piece) == color:
                    score += value
                else:
                    score -= value
        return score

    def _search(self, game, to_move, root_color, depth, alpha, beta):
        if depth <= 0:
            return self.material_score(game, root_color)
        moves = game.legal_moves(to_move)
        if not moves:
            return -CHECKMATE_SCORE if to_move == root_color else CHECKMATE_SCORE
        maximizing = to_move == root_color
        other = game.opposite_color(to_move)
        best = -math.inf if maximizing else math.inf
        for move in moves:
            piece, captured = game.apply_move_raw(*move)
            score = self._search(game, other, root_color, depth - 1, alpha, beta)
            game.undo_move_raw(*move, piece, captured)
            if maximizing:
                best = max(best, score)
                alpha = max(alpha, best)
            else:
                best = min(best, score)
                beta = min(beta, best)
            if beta <= alpha:
                break
        return best

    def best_move(self, game, color):
        """Returns (move, score) for the best move of `color`, or (None, 0.0)."""
        moves = game.legal_moves(color)
        if not moves:
            self.lastScore = 0.0
            return None, 0.0
        other = game.opposite_color(color)
        best_move = None
        best_score = -math.inf
        for move in moves:
            piece, captured = game.apply_move_raw(*move)
            score = self._search(
                game, other, color, self.search_depth - 1, -math.inf, math.inf
            )
            game.undo_move_raw(*move, piece, captured)
            if score > best_score:
                best_score = score
                best_move = move
        self.lastScore = best_score
        return best_move, best_score
