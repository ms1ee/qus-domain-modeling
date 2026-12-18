"""Chinese Chess (Xiangqi) battle module on a 9x10 board."""
import re

from game.battle_base import BattleBase

ROWS = 10
COLS = 9
RIVER_UPPER_ROW = 4
RIVER_LOWER_ROW = 5
RED = "red"
BLACK = "black"
BACK_RANK = "RHEAKAEHR"
PIECE_NAMES = {"K": "King/General", "A": "Advisor", "E": "Elephant", "H": "Horse",
               "R": "Chariot", "C": "Cannon", "P": "Soldier"}
PIECE_VALUES = {"K": 10000, "A": 20, "E": 20, "H": 40, "R": 90, "C": 45, "P": 10}
MATE_SCORE = 100000
INF = float("inf")
STYLE_SEPARATORS = {"compact": "", "standard": " ", "expanded": "  "}
_MOVE_PATTERN = re.compile(r"^\s*([a-iA-I])\s*([0-9])\s*[-\s]?\s*([a-iA-I])\s*([0-9])\s*$")


# ----- module level rule engine ----------------------------------------------
def in_board(row, col):
    return 0 <= row < ROWS and 0 <= col < COLS


def in_palace(row, col, red):
    if not 3 <= col <= 5:
        return False
    return 7 <= row <= 9 if red else 0 <= row <= 2


def _count_between(grid, from_row, from_col, to_row, to_col):
    count = 0
    if from_row == to_row:
        step = 1 if to_col > from_col else -1
        for col in range(from_col + step, to_col, step):
            if grid[from_row][col] is not None:
                count += 1
    else:
        step = 1 if to_row > from_row else -1
        for row in range(from_row + step, to_row, step):
            if grid[row][from_col] is not None:
                count += 1
    return count


def pattern_ok(grid, fr, fc, tr, tc):
    """Checks whether the piece at (fr, fc) may move to (tr, tc) by its own pattern."""
    piece = grid[fr][fc]
    if piece is None or not in_board(tr, tc):
        return False
    if fr == tr and fc == tc:
        return False
    target = grid[tr][tc]
    red = piece.isupper()
    if target is not None and target.isupper() == red:
        return False
    d_row, d_col = tr - fr, tc - fc
    abs_row, abs_col = abs(d_row), abs(d_col)
    kind = piece.upper()
    if kind == "R":
        if d_row and d_col:
            return False
        return _count_between(grid, fr, fc, tr, tc) == 0
    if kind == "C":
        if d_row and d_col:
            return False
        between = _count_between(grid, fr, fc, tr, tc)
        return between == 1 if target is not None else between == 0
    if kind == "H":
        if not ((abs_row == 2 and abs_col == 1) or (abs_row == 1 and abs_col == 2)):
            return False
        leg_row = fr + (d_row // 2 if abs_row == 2 else 0)
        leg_col = fc + (d_col // 2 if abs_col == 2 else 0)
        return grid[leg_row][leg_col] is None
    if kind == "E":
        if not (abs_row == 2 and abs_col == 2):
            return False
        if red and (fr < RIVER_LOWER_ROW or tr < RIVER_LOWER_ROW):
            return False
        if not red and (fr > RIVER_UPPER_ROW or tr > RIVER_UPPER_ROW):
            return False
        return grid[fr + d_row // 2][fc + d_col // 2] is None
    if kind == "A":
        return abs_row == 1 and abs_col == 1 and in_palace(tr, tc, red)
    if kind == "K":
        return abs_row + abs_col == 1 and in_palace(tr, tc, red)
    if kind == "P":
        forward = -1 if red else 1
        crossed = fr <= RIVER_UPPER_ROW if red else fr >= RIVER_LOWER_ROW
        if d_row == forward and d_col == 0:
            return True
        return crossed and d_row == 0 and abs_col == 1
    return False


def find_king(grid, red):
    target = "K" if red else "k"
    for row in range(ROWS):
        for col in range(COLS):
            if grid[row][col] == target:
                return row, col
    return None


def kings_face(grid):
    red_king = find_king(grid, True)
    black_king = find_king(grid, False)
    if red_king is None or black_king is None or red_king[1] != black_king[1]:
        return False
    col = red_king[1]
    low, high = sorted((red_king[0], black_king[0]))
    return all(grid[row][col] is None for row in range(low + 1, high))


def in_check(grid, red):
    king = find_king(grid, red)
    if king is None:
        return False
    king_row, king_col = king
    for row in range(ROWS):
        for col in range(COLS):
            piece = grid[row][col]
            if piece is not None and piece.isupper() != red:
                if pattern_ok(grid, row, col, king_row, king_col):
                    return True
    return False


def apply_on_copy(grid, fr, fc, tr, tc):
    new_grid = [row[:] for row in grid]
    new_grid[tr][tc] = new_grid[fr][fc]
    new_grid[fr][fc] = None
    return new_grid


def is_legal_move(grid, fr, fc, tr, tc):
    if not (in_board(fr, fc) and in_board(tr, tc)):
        return False
    piece = grid[fr][fc]
    if piece is None:
        return False
    if not pattern_ok(grid, fr, fc, tr, tc):
        return False
    new_grid = apply_on_copy(grid, fr, fc, tr, tc)
    if kings_face(new_grid):
        return False
    return not in_check(new_grid, piece.isupper())


def iter_legal_moves(grid, red):
    for row in range(ROWS):
        for col in range(COLS):
            piece = grid[row][col]
            if piece is None or piece.isupper() != red:
                continue
            for tr in range(ROWS):
                for tc in range(COLS):
                    if is_legal_move(grid, row, col, tr, tc):
                        yield (row, col, tr, tc)


def legal_moves(grid, red):
    return list(iter_legal_moves(grid, red))


def has_legal_move(grid, red):
    return any(True for _ in iter_legal_moves(grid, red))


def evaluate(grid):
    """Material evaluation from Red's perspective (positive favours Red)."""
    score = 0
    for row in range(ROWS):
        for col in range(COLS):
            piece = grid[row][col]
            if piece is None:
                continue
            kind = piece.upper()
            value = PIECE_VALUES[kind]
            if kind == "P":
                if piece.isupper() and row <= RIVER_UPPER_ROW:
                    value += 10
                elif not piece.isupper() and row >= RIVER_LOWER_ROW:
                    value += 10
            score += value if piece.isupper() else -value
    return score


def minimax(grid, depth, alpha, beta, red_to_move):
    """Alpha-beta minimax over legal moves; used only for advisory tips."""
    if depth == 0:
        return evaluate(grid)
    moves = legal_moves(grid, red_to_move)
    if not moves:
        return -MATE_SCORE if red_to_move else MATE_SCORE
    if red_to_move:
        best = -INF
        for fr, fc, tr, tc in moves:
            value = minimax(apply_on_copy(grid, fr, fc, tr, tc), depth - 1, alpha, beta, False)
            best = max(best, value)
            alpha = max(alpha, best)
            if beta <= alpha:
                break
        return best
    best = INF
    for fr, fc, tr, tc in moves:
        value = minimax(apply_on_copy(grid, fr, fc, tr, tc), depth - 1, alpha, beta, True)
        best = min(best, value)
        beta = min(beta, best)
        if beta <= alpha:
            break
    return best


# ----- board -------------------------------------------------------------------
class XiangqiBoard:
    def __init__(self):
        self.rows = ROWS
        self.columns = COLS
        self.grid = [[None] * COLS for _ in range(ROWS)]
        self.setup_initial()

    def setup_initial(self):
        self.grid = [[None] * COLS for _ in range(ROWS)]
        for col, code in enumerate(BACK_RANK):
            self.grid[0][col] = code.lower()
            self.grid[9][col] = code
        self.grid[2][1] = self.grid[2][7] = "c"
        self.grid[7][1] = self.grid[7][7] = "C"
        for col in (0, 2, 4, 6, 8):
            self.grid[3][col] = "p"
            self.grid[6][col] = "P"

    def in_bounds(self, row, col):
        return in_board(row, col)

    def get_piece(self, row, col):
        return self.grid[row][col]

    def place_piece(self, row, col, piece):
        """Place a piece; piece None clears the cell. Returns the previous content."""
        if not self.in_bounds(row, col):
            raise ValueError(f"position out of bounds: {row}, {col}")
        previous = self.grid[row][col]
        self.grid[row][col] = piece
        return previous

    def render(self, style="standard"):
        separator = STYLE_SEPARATORS.get(style, " ")
        lines = ["   " + separator.join(chr(ord("a") + c) for c in range(COLS))]
        for row in range(ROWS):
            if row == RIVER_LOWER_ROW:
                lines.append("   ~~~~~~ 楚河 ~~~~~~ 汉界 ~~~~~~")
            cells = [("+" if self.grid[row][col] is None else self.grid[row][col])
                     for col in range(COLS)]
            lines.append(f"{row:>2} " + separator.join(cells))
        return "\n".join(lines)


# ----- battle -------------------------------------------------------------------
class XiangqiGame(BattleBase):
    GAME_TYPE = "xiangqi"

    def __init__(self, player1, player2, db_manager, config_manager):
        super().__init__(player1, player2, db_manager, config_manager)
        self.board = XiangqiBoard()
        self.current_turn = RED
        self.current = player1
        self.is_stalemate = False
        self.evaluations = []

    def side_of(self, player):
        return RED if player.player_id == self.player1.player_id else BLACK

    def player_for_side(self, side):
        return self.player1 if side == RED else self.player2

    def _parse_move(self, text):
        if not isinstance(text, str):
            return None
        match = _MOVE_PATTERN.match(text)
        if not match:
            return None
        from_col = ord(match.group(1).lower()) - ord("a")
        from_row = int(match.group(2))
        to_col = ord(match.group(3).lower()) - ord("a")
        to_row = int(match.group(4))
        if not (in_board(from_row, from_col) and in_board(to_row, to_col)):
            return None
        return from_row, from_col, to_row, to_col

    def _to_notation(self, fr, fc, tr, tc):
        return f"{chr(ord('a') + fc)}{fr}{chr(ord('a') + tc)}{tr}"

    def _is_valid_move(self, from_row, from_col, to_row, to_col):
        return is_legal_move(self.board.grid, from_row, from_col, to_row, to_col)

    def make_move(self, from_row, from_col, to_row, to_col):
        if self.finished:
            return False, "对局已结束。"
        if not (in_board(from_row, from_col) and in_board(to_row, to_col)):
            return False, "坐标越界。"
        grid = self.board.grid
        piece = grid[from_row][from_col]
        if piece is None:
            return False, "起点没有棋子。"
        mover_red = piece.isupper()
        if mover_red != (self.current_turn == RED):
            return False, "这不是你的棋子，现在轮到另一方。"
        if not self._is_valid_move(from_row, from_col, to_row, to_col):
            return False, "非法走法。"
        self.ensure_record()
        mover = self.player_for_side(self.current_turn)
        captured = self.board.place_piece(to_row, to_col, piece)
        self.board.place_piece(from_row, from_col, None)
        notation = self._to_notation(from_row, from_col, to_row, to_col)
        self.after_move(notation)
        message = f"{mover.name} 走子 {notation}"
        if captured is not None:
            message += f"，吃掉 {PIECE_NAMES[captured.upper()]}"
        self.current_turn = BLACK if mover_red else RED
        self.current = self.player_for_side(self.current_turn)
        opponent_red = self.current_turn == RED
        if not has_legal_move(self.board.grid, opponent_red):
            checked = in_check(self.board.grid, opponent_red)
            self.is_stalemate = not checked
            victory = "checkmate" if checked else "stalemate"
            self.finish(mover, victory)
            message += "\n将死！" if checked else "\n困毙（无子可动）！"
        elif in_check(self.board.grid, opponent_red):
            message += "\n将军！"
        return True, message

    def resign(self, player=None):
        if self.finished:
            return False
        player = player or self.current
        self.op_log.add("resign", f"{player.name} resigned")
        self.finish(self.other_player(player), "resign")
        return True

    def suggest_move(self, depth=2):
        """Minimax advice for the side to move. Keeps the last 10 evaluations."""
        red = self.current_turn == RED
        grid = self.board.grid
        moves = legal_moves(grid, red)
        if not moves:
            return None
        best_move = None
        best_score = None
        for move in moves:
            score = minimax(apply_on_copy(grid, *move), depth - 1, -INF, INF, not red)
            if best_score is None or (red and score > best_score) or (not red and score < best_score):
                best_move, best_score = move, score
        self.evaluations.append({"score": best_score, "algorithm": "minimax", "depth": depth})
        del self.evaluations[:-10]
        return best_move, best_score

    def apply_notation(self, token):
        parsed = self._parse_move(token)
        if parsed is None:
            return False
        ok, _ = self.make_move(*parsed)
        return ok

    def play(self):
        self.ensure_record()
        print(f"中国象棋对局 #{self.game_id}: {self.player1.name}(红) vs {self.player2.name}(黑)")
        while not self.finished:
            print(self.board.render(self.display_style()))
            side_name = "红方" if self.current_turn == RED else "黑方"
            print(f"轮到 {self.current.name} ({side_name})")
            text = self.read_input(
                "请输入走法(如 b2e2)，tip=提示 r=认输 q=保存退出: ").strip()
            command = text.lower()
            if command == "q":
                self.flush()
                print("对局已保存，可通过 Continue Battle 继续。")
                return None
            if command == "r":
                self.resign(self.current)
                print(f"{self.winner.name} 获胜。")
                break
            if command == "tip":
                suggestion = self.suggest_move()
                if suggestion is None:
                    print("当前无合法走法。")
                else:
                    move, score = suggestion
                    print(f"建议走法: {self._to_notation(*move)} (评估分数 {score:.0f})")
                continue
            parsed = self._parse_move(text)
            if parsed is None:
                print("走法格式错误，请输入类似 b2e2 的走法（列 a-i，行 0-9）。")
                continue
            _, message = self.make_move(*parsed)
            print(message)
        print(self.board.render(self.display_style()))
        return self.winner
