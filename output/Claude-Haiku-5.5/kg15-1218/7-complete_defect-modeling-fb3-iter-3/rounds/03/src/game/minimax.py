"""Minimax evaluator used only to produce tips for Xiangqi players (not an AI opponent)."""

from .xiangqi_board import BLACK, RED, opposite

PIECE_VALUES = {"A": 200, "E": 200, "H": 400, "R": 900, "C": 450, "P": 100}
CROSSED_SOLDIER_BONUS = 100
MATE_SCORE = 100000
INF = float("inf")


class MinimaxEvaluator:
    def __init__(self, search_depth=2):
        self.search_depth = search_depth
        self.last_score = 0.0

    def evaluate(self, board, root_color):
        """Material and river-crossing evaluation from root_color's perspective."""
        score = 0
        for r in range(board.ROWS):
            for c in range(board.COLS):
                piece = board.grid[r][c]
                if piece is None:
                    continue
                kind = piece.upper()
                if kind == "K":
                    continue
                color = board.color_of(piece)
                value = PIECE_VALUES.get(kind, 0)
                if kind == "P" and board.crossed_river(r, color):
                    value += CROSSED_SOLDIER_BONUS
                score += value if color == root_color else -value
        return score

    def _search(self, board, depth, side, root, alpha, beta):
        moves = board.legal_moves(side)
        if not moves:
            return -MATE_SCORE if side == root else MATE_SCORE
        if depth <= 0:
            return self.evaluate(board, root)
        maximizing = side == root
        best = -INF if maximizing else INF
        for fr, fc, tr, tc in moves:
            captured = board.apply_move(fr, fc, tr, tc)
            if captured is not None and captured.upper() == "K":
                value = MATE_SCORE if maximizing else -MATE_SCORE
            else:
                value = self._search(board, depth - 1, opposite(side), root, alpha, beta)
            board.undo_move(fr, fc, tr, tc, captured)
            if maximizing:
                best = max(best, value)
                alpha = max(alpha, best)
            else:
                best = min(best, value)
                beta = min(beta, best)
            if beta <= alpha:
                break
        return best

    def best_move(self, board, color):
        """Return ((fr, fc, tr, tc), score) for the best move found, or (None, score)."""
        best = None
        best_score = -INF
        for fr, fc, tr, tc in board.legal_moves(color):
            captured = board.apply_move(fr, fc, tr, tc)
            if captured is not None and captured.upper() == "K":
                score = MATE_SCORE
            else:
                score = self._search(board, self.search_depth - 1, opposite(color),
                                     color, -INF, INF)
            board.undo_move(fr, fc, tr, tc, captured)
            if score > best_score:
                best_score = score
                best = (fr, fc, tr, tc)
        self.last_score = float(best_score) if best is not None else 0.0
        return best, self.last_score
