"""Minimax situation evaluator for Chinese Chess.

Used only for tips and for reviewing the most recent moves; it never plays
automatically.
"""
from game import xiangqi_rules as rules

RED = rules.RED
BLACK = rules.BLACK
MATE_SCORE = 100000
PIECE_VALUES = {"K": 10000, "A": 200, "E": 200, "H": 420, "R": 900, "C": 480, "P": 100}
SOLDIER_CROSSED_BONUS = 60
CENTRAL_FILE_BONUS = 5
REVIEW_THRESHOLD = 150


class SituationEvaluator:
    def __init__(self, search_depth=2, tip_window_moves=10):
        self.search_depth = search_depth
        self.tip_window_moves = tip_window_moves

    def evaluate(self, grid):
        """Static evaluation from Red's point of view (positive favours Red)."""
        score = 0
        for r in range(rules.ROWS):
            for c in range(rules.COLS):
                piece = grid[r][c]
                if piece is None:
                    continue
                color = rules.color_of(piece)
                kind = piece.upper()
                value = PIECE_VALUES[kind]
                if kind == "P" and rules.has_crossed_river(r, color):
                    value += SOLDIER_CROSSED_BONUS
                if kind in "HCR" and 2 <= c <= 6:
                    value += CENTRAL_FILE_BONUS
                score += value if color == RED else -value
        return score

    def _search(self, grid, depth, color):
        if rules.find_king(grid, RED) is None:
            return -MATE_SCORE
        if rules.find_king(grid, BLACK) is None:
            return MATE_SCORE
        if depth <= 0:
            return self.evaluate(grid)
        moves = rules.generate_pseudo_moves(grid, color)
        if not moves:
            return -MATE_SCORE if color == RED else MATE_SCORE
        maximizing = color == RED
        best = None
        next_color = BLACK if color == RED else RED
        for fr, fc, tr, tc in moves:
            child = rules.copy_grid(grid)
            rules.apply_move_on_grid(child, fr, fc, tr, tc)
            score = self._search(child, depth - 1, next_color)
            if best is None or (maximizing and score > best) or (not maximizing and score < best):
                best = score
        return best

    def best_move(self, grid, color):
        """Return (fr, fc, tr, tc, score) for the best legal move, or None."""
        moves = rules.generate_legal_moves(grid, color)
        if not moves:
            return None
        maximizing = color == RED
        next_color = BLACK if color == RED else RED
        best_move_found = None
        best_score = None
        for fr, fc, tr, tc in moves:
            child = rules.copy_grid(grid)
            rules.apply_move_on_grid(child, fr, fc, tr, tc)
            score = self._search(child, self.search_depth - 1, next_color)
            if best_score is None or (maximizing and score > best_score) or (
                not maximizing and score < best_score
            ):
                best_score = score
                best_move_found = (fr, fc, tr, tc)
        return best_move_found + (best_score,)

    def review_recent_moves(self, move_log, window=None):
        """Evaluate the most recent moves and flag large swings in the mover's favour."""
        window = self.tip_window_moves if window is None else window
        grid = rules.initial_grid()
        evaluations_before = []
        evaluations_after = []
        movers = []
        for fr, fc, tr, tc in move_log:
            mover = rules.color_of(grid[fr][fc])
            evaluations_before.append(self.evaluate(grid))
            rules.apply_move_on_grid(grid, fr, fc, tr, tc)
            evaluations_after.append(self.evaluate(grid))
            movers.append(mover)
        start = max(0, len(move_log) - window)
        lines = []
        for index in range(start, len(move_log)):
            fr, fc, tr, tc = move_log[index]
            sign = 1 if movers[index] == RED else -1
            delta = (evaluations_after[index] - evaluations_before[index]) * sign
            flag = ""
            if delta <= -REVIEW_THRESHOLD:
                flag = "（失误）"
            elif delta >= REVIEW_THRESHOLD:
                flag = "（妙手）"
            name = "红" if movers[index] == RED else "黑"
            lines.append(
                f"第{index + 1}手 {name} {rules.square_name(fr, fc)}"
                f"{rules.square_name(tr, tc)}：局面变化 {delta:+d}{flag}"
            )
        return lines
