"""Minimax situation evaluator used only to produce Xiangqi tips."""

RED = "red"
BLACK = "black"
PIECE_VALUES = {"K": 0, "A": 2, "E": 2, "H": 4, "R": 9, "C": 4.5, "P": 1}
MATE_SCORE = 10000.0


class SituationEvaluator:
    def __init__(self, search_depth=2, tip_window_moves=10):
        self.search_depth = search_depth
        self.tip_window_moves = tip_window_moves

    def evaluate(self, game):
        """Material balance from Red's perspective (positive favours Red)."""
        score = 0.0
        for row in game.board.grid:
            for piece in row:
                if piece is None:
                    continue
                value = PIECE_VALUES.get(piece.upper(), 0)
                score += value if piece.isupper() else -value
        return score

    def _minimax(self, game, side, depth, alpha, beta):
        if depth == 0:
            return self.evaluate(game)
        moves = game.legal_moves(side)
        if not moves:
            return -MATE_SCORE if side == RED else MATE_SCORE
        opponent = BLACK if side == RED else RED
        if side == RED:
            best = float("-inf")
            for move in moves:
                moved, captured = game.apply_raw(move)
                value = self._minimax(game, opponent, depth - 1, alpha, beta)
                game.undo_raw(move, moved, captured)
                best = max(best, value)
                alpha = max(alpha, best)
                if beta <= alpha:
                    break
            return best
        best = float("inf")
        for move in moves:
            moved, captured = game.apply_raw(move)
            value = self._minimax(game, opponent, depth - 1, alpha, beta)
            game.undo_raw(move, moved, captured)
            best = min(best, value)
            beta = min(beta, best)
            if beta <= alpha:
                break
        return best

    def best_move(self, game, side):
        """Return (move, score) where move is (from_row, from_col, to_row, to_col)."""
        moves = game.legal_moves(side)
        if not moves:
            return None, self.evaluate(game)
        opponent = BLACK if side == RED else RED
        best_move = None
        best_score = float("-inf") if side == RED else float("inf")
        for move in moves:
            moved, captured = game.apply_raw(move)
            score = self._minimax(game, opponent, self.search_depth - 1,
                                  float("-inf"), float("inf"))
            game.undo_raw(move, moved, captured)
            if (side == RED and score > best_score) or (side != RED and score < best_score):
                best_score = score
                best_move = move
        return best_move, best_score
