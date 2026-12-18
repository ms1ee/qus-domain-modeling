"""Minimax based situation evaluator used for Chinese Chess tips only."""

RED = "R"
BLACK = "B"


class MinimaxEvaluator:
    PIECE_VALUES = {"K": 10000, "A": 20, "E": 20, "H": 40, "R": 90, "C": 45, "P": 10}
    CROSSED_SOLDIER_BONUS = 10
    MATE_SCORE = 100000

    def __init__(self, algorithm="minimax", tip_move_window=10):
        self.algorithm = algorithm
        self.tip_move_window = tip_move_window

    def evaluate(self, game, perspective):
        """Material and river-crossing score from the perspective side."""
        score = 0
        grid = game.board.grid
        for r, row in enumerate(grid):
            for piece in row:
                if piece is None:
                    continue
                side = RED if piece.isupper() else BLACK
                kind = piece.upper()
                value = self.PIECE_VALUES[kind]
                if kind == "P" and ((side == RED and r <= 4) or (side == BLACK and r >= 5)):
                    value += self.CROSSED_SOLDIER_BONUS
                score += value if side == perspective else -value
        return score

    def _search(self, game, depth, to_move, root_side, alpha, beta):
        if depth == 0:
            return self.evaluate(game, root_side)
        moves = game.legal_moves(to_move)
        if not moves:
            # Checkmate or stalemate: the side to move loses.
            return -self.MATE_SCORE if to_move == root_side else self.MATE_SCORE
        opponent = BLACK if to_move == RED else RED
        maximizing = to_move == root_side
        best = float("-inf") if maximizing else float("inf")
        for move in moves:
            captured = game._apply_raw(move)
            try:
                score = self._search(game, depth - 1, opponent, root_side, alpha, beta)
            finally:
                game._undo_raw(move, captured)
            if maximizing:
                best = max(best, score)
                alpha = max(alpha, best)
            else:
                best = min(best, score)
                beta = min(beta, best)
            if beta <= alpha:
                break
        return best

    def best_move(self, game, depth=2):
        side = game.current_side
        opponent = BLACK if side == RED else RED
        best_mv = None
        best_score = float("-inf")
        for move in game.legal_moves(side):
            captured = game._apply_raw(move)
            try:
                score = self._search(game, depth - 1, opponent, side,
                                     float("-inf"), float("inf"))
            finally:
                game._undo_raw(move, captured)
            if score > best_score:
                best_score = score
                best_mv = move
        return best_mv, best_score

    def advise(self, game):
        """Tip text. Trend is computed over the last `tip_move_window` moves."""
        if not game.moves:
            return "对局尚未开始，暂无提示。"
        window = game.eval_history[-self.tip_move_window:]
        trend = (window[-1] - window[0]) if len(window) > 1 else 0
        move, score = self.best_move(game, depth=2)
        if move is None:
            return "当前无合法走法。"
        return ("最近%d手局势变化(红方视角): %+d；推荐走法: %s"
                % (len(window), trend, game.format_move(move)))
