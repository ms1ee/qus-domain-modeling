"""Minimax evaluator used only to provide Chinese Chess tips (not for AI play)."""

import math

PIECE_VALUES = {"K": 10000, "A": 20, "E": 20, "H": 40, "R": 90, "C": 45, "P": 10}
CROSSED_SOLDIER_BONUS = 10
MATE_SCORE = 100000


def _opponent(side):
    return "black" if side == "red" else "red"


class MinimaxEvaluator:
    """Alpha-beta minimax over legal moves of a XiangqiGame-like object.

    The game object must provide:
      legal_moves(side) -> list of (fr, fc, tr, tc)
      _raw_move(move) -> captured piece
      _raw_undo(move, captured)
      board.grid
    """

    def __init__(self, search_depth=2):
        self.search_depth = search_depth
        self.evaluation_score = 0.0

    def evaluate_position(self, grid, side):
        score = 0
        for row_index, row in enumerate(grid):
            for piece in row:
                if piece is None:
                    continue
                kind = piece.upper()
                value = PIECE_VALUES[kind]
                if kind == "P":
                    crossed = (piece.isupper() and row_index <= 4) or (piece.islower() and row_index >= 5)
                    if crossed:
                        value += CROSSED_SOLDIER_BONUS
                if piece.isupper() == (side == "red"):
                    score += value
                else:
                    score -= value
        self.evaluation_score = float(score)
        return float(score)

    def best_move(self, game, side):
        """Return (best_move, score) for ``side`` searching ``search_depth`` plies."""
        moves = game.legal_moves(side)
        if not moves:
            self.evaluation_score = float(-MATE_SCORE)
            return None, float(-MATE_SCORE)
        best_move = None
        best_score = -math.inf
        alpha = -math.inf
        beta = math.inf
        for move in moves:
            captured = game._raw_move(move)
            try:
                score = self._search(game, self.search_depth - 1, False, side, alpha, beta)
            finally:
                game._raw_undo(move, captured)
            if score > best_score:
                best_score = score
                best_move = move
            alpha = max(alpha, best_score)
        self.evaluation_score = float(best_score)
        return best_move, float(best_score)

    def _search(self, game, depth, maximizing, root_side, alpha, beta):
        if depth <= 0:
            return self.evaluate_position(game.board.grid, root_side)
        to_move = root_side if maximizing else _opponent(root_side)
        moves = game.legal_moves(to_move)
        if not moves:
            # The side to move has no legal move and loses.
            return -MATE_SCORE if maximizing else MATE_SCORE
        if maximizing:
            value = -math.inf
            for move in moves:
                captured = game._raw_move(move)
                try:
                    value = max(value, self._search(game, depth - 1, False, root_side, alpha, beta))
                finally:
                    game._raw_undo(move, captured)
                alpha = max(alpha, value)
                if alpha >= beta:
                    break
            return value
        value = math.inf
        for move in moves:
            captured = game._raw_move(move)
            try:
                value = min(value, self._search(game, depth - 1, True, root_side, alpha, beta))
            finally:
                game._raw_undo(move, captured)
            beta = min(beta, value)
            if alpha >= beta:
                break
        return value
