"""Minimax situation evaluator for Chinese chess tips (not used for AI play)."""

MATE_SCORE = 100000
INFINITY = 10 ** 9
PIECE_VALUES = {"K": 10000, "A": 20, "E": 20, "H": 40, "R": 90, "C": 45, "P": 10}
RED = "red"
BLACK = "black"


def _opponent(color):
    return BLACK if color == RED else RED


class MinimaxEvaluator:
    """Depth-limited minimax with alpha-beta pruning over material evaluation.

    Operates on any board object exposing grid, legal_moves, apply_move and undo_move.
    """

    def __init__(self, search_depth=2, tip_window_moves=10):
        self.search_depth = search_depth
        self.tip_window_moves = tip_window_moves

    def evaluate(self, board, perspective):
        """Material balance from the perspective color (positive is good)."""
        score = 0
        for row in board.grid:
            for piece in row:
                if piece is None:
                    continue
                value = PIECE_VALUES.get(piece.upper(), 0)
                is_red = piece.isupper()
                own = (is_red and perspective == RED) or (not is_red and perspective == BLACK)
                score += value if own else -value
        return score

    def best_move(self, board, color):
        """Return ((fr, fc, tr, tc) or None, score) for the side to move."""
        work = board.copy()
        moves = work.legal_moves(color)
        if not moves:
            return None, -MATE_SCORE
        best_move = None
        best_score = -INFINITY
        for move in moves:
            captured = work.apply_move(*move)
            score = self._minimax(work, self.search_depth - 1, _opponent(color),
                                  color, -INFINITY, INFINITY)
            work.undo_move(*move, captured)
            if score > best_score:
                best_score = score
                best_move = move
        return best_move, best_score

    def _minimax(self, board, depth, to_move, root, alpha, beta):
        if depth <= 0:
            return self.evaluate(board, root)
        moves = board.legal_moves(to_move)
        if not moves:
            # side to move has no legal move: checkmate or stalemate, loses
            return -MATE_SCORE if to_move == root else MATE_SCORE
        maximizing = (to_move == root)
        best = -INFINITY if maximizing else INFINITY
        for move in moves:
            captured = board.apply_move(*move)
            score = self._minimax(board, depth - 1, _opponent(to_move), root, alpha, beta)
            board.undo_move(*move, captured)
            if maximizing:
                best = max(best, score)
                alpha = max(alpha, best)
            else:
                best = min(best, score)
                beta = min(beta, best)
            if alpha >= beta:
                break
        return best
