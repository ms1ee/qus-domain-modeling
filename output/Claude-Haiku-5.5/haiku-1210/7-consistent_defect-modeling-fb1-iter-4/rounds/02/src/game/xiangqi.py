"""Chinese Chess (Xiangqi) battle engine: rules, legality, minimax tips and console interaction."""
import re

from game.common import BattleBase

ROWS = 10
COLS = 9
COLUMN_LETTERS = "abcdefghi"
TOKEN_PATTERN = re.compile(r"^([a-i])(\d)\s*([a-i])(\d)$")
NAMES = {
    "K": "帅", "A": "仕", "E": "相", "H": "马", "R": "车", "C": "炮", "P": "兵",
    "k": "将", "a": "士", "e": "象", "h": "马", "r": "车", "c": "炮", "p": "卒",
}
# row 0 = Black back rank, row 9 = Red back rank. Uppercase = Red, lowercase = Black.
INITIAL_LAYOUT = [
    "rheakaehr",
    ".........",
    ".c.....c.",
    "p.p.p.p.p",
    ".........",
    ".........",
    "P.P.P.P.P",
    ".C.....C.",
    ".........",
    "RHEAKAEHR",
]
MATE_SCORE = 100000
INF = float("inf")
PIECE_VALUES = {"K": 10000, "A": 20, "E": 20, "H": 40, "R": 90, "C": 50, "P": 10}
TIP_MIN_MOVES = 10


def is_red(piece):
    return piece is not None and piece.isupper()


def in_bounds(row, col):
    return 0 <= row < ROWS and 0 <= col < COLS


def in_palace(row, col, red):
    if not 3 <= col <= 5:
        return False
    return 7 <= row <= 9 if red else 0 <= row <= 2


def crossed_river(row, red):
    return row <= 4 if red else row >= 5


def count_between(grid, fr, fc, tr, tc):
    """Number of pieces strictly between two squares on a straight line."""
    sr = (tr > fr) - (tr < fr)
    sc = (tc > fc) - (tc < fc)
    r, c = fr + sr, fc + sc
    count = 0
    while (r, c) != (tr, tc):
        if grid[r][c] is not None:
            count += 1
        r += sr
        c += sc
    return count


def pattern_ok(grid, fr, fc, tr, tc):
    """Geometric movement rule for the piece on (fr, fc); no turn or check logic."""
    piece = grid[fr][fc]
    if piece is None or not in_bounds(tr, tc) or (fr, fc) == (tr, tc):
        return False
    target = grid[tr][tc]
    red = piece.isupper()
    if target is not None and target.isupper() == red:
        return False
    kind = piece.upper()
    dr, dc = tr - fr, tc - fc
    adr, adc = abs(dr), abs(dc)
    if kind == "K":
        return in_palace(tr, tc, red) and adr + adc == 1
    if kind == "A":
        return in_palace(tr, tc, red) and adr == 1 and adc == 1
    if kind == "E":
        if adr != 2 or adc != 2:
            return False
        if red and tr < 5:
            return False
        if not red and tr > 4:
            return False
        return grid[fr + dr // 2][fc + dc // 2] is None
    if kind == "H":
        if not ((adr == 2 and adc == 1) or (adr == 1 and adc == 2)):
            return False
        if adr == 2:
            leg = (fr + dr // 2, fc)
        else:
            leg = (fr, fc + dc // 2)
        return grid[leg[0]][leg[1]] is None
    if kind in ("R", "C"):
        if dr != 0 and dc != 0:
            return False
        between = count_between(grid, fr, fc, tr, tc)
        if kind == "R":
            return between == 0
        if target is None:
            return between == 0
        return between == 1
    if kind == "P":
        forward = -1 if red else 1
        if dr == forward and dc == 0:
            return True
        if crossed_river(fr, red) and dr == 0 and adc == 1:
            return True
        return False
    return False


def find_king(grid, red):
    for r in range(ROWS):
        for c in range(COLS):
            if grid[r][c] == ("K" if red else "k"):
                return (r, c)
    return None


def kings_face(grid):
    red_king = find_king(grid, True)
    black_king = find_king(grid, False)
    if red_king is None or black_king is None or red_king[1] != black_king[1]:
        return False
    return count_between(grid, red_king[0], red_king[1], black_king[0], black_king[1]) == 0


def is_attacked(grid, row, col, by_red):
    for r in range(ROWS):
        for c in range(COLS):
            piece = grid[r][c]
            if piece is not None and is_red(piece) == by_red:
                if pattern_ok(grid, r, c, row, col):
                    return True
    return False


def in_check(grid, red):
    king = find_king(grid, red)
    if king is None:
        return True
    return is_attacked(grid, king[0], king[1], not red) or kings_face(grid)


def apply_move(grid, move):
    fr, fc, tr, tc = move
    new_grid = [row[:] for row in grid]
    new_grid[tr][tc] = new_grid[fr][fc]
    new_grid[fr][fc] = None
    return new_grid


def move_is_legal(grid, fr, fc, tr, tc):
    if not pattern_ok(grid, fr, fc, tr, tc):
        return False
    red = is_red(grid[fr][fc])
    return not in_check(apply_move(grid, (fr, fc, tr, tc)), red)


def generate_legal_moves(grid, red):
    moves = []
    for r in range(ROWS):
        for c in range(COLS):
            piece = grid[r][c]
            if piece is None or is_red(piece) != red:
                continue
            for tr in range(ROWS):
                for tc in range(COLS):
                    if move_is_legal(grid, r, c, tr, tc):
                        moves.append((r, c, tr, tc))
    return moves


def has_legal_move(grid, red):
    for r in range(ROWS):
        for c in range(COLS):
            piece = grid[r][c]
            if piece is None or is_red(piece) != red:
                continue
            for tr in range(ROWS):
                for tc in range(COLS):
                    if move_is_legal(grid, r, c, tr, tc):
                        return True
    return False


def square_token(row, col):
    return f"{COLUMN_LETTERS[col]}{row}"


def parse_move_text(text):
    """Parse 'b7b4' or 'b7 b4' into (from_row, from_col, to_row, to_col)."""
    if not isinstance(text, str):
        return None
    match = TOKEN_PATTERN.match(text.strip().lower())
    if not match:
        return None
    fc = ord(match.group(1)) - ord("a")
    fr = int(match.group(2))
    tc = ord(match.group(3)) - ord("a")
    tr = int(match.group(4))
    return (fr, fc, tr, tc)


class SituationEvaluator:
    """Material-plus-position evaluation with a minimax search (used for tips only)."""

    def __init__(self, search_depth=2):
        self.search_depth = search_depth
        self.score = 0.0

    def evaluate(self, grid):
        total = 0.0
        for r in range(ROWS):
            for c in range(COLS):
                piece = grid[r][c]
                if piece is None:
                    continue
                kind = piece.upper()
                value = PIECE_VALUES[kind]
                red = is_red(piece)
                if kind == "P" and crossed_river(r, red):
                    value += 10
                total += value if red else -value
        self.score = total
        return total

    def minimax(self, grid, depth, red_turn, alpha=-INF, beta=INF):
        moves = generate_legal_moves(grid, red_turn)
        if not moves:
            return (-MATE_SCORE if red_turn else MATE_SCORE), None
        if depth == 0:
            return self.evaluate(grid), None
        best_move = None
        if red_turn:
            best = -INF
            for move in moves:
                value, _ = self.minimax(apply_move(grid, move), depth - 1, False, alpha, beta)
                if value > best:
                    best, best_move = value, move
                alpha = max(alpha, best)
                if alpha >= beta:
                    break
        else:
            best = INF
            for move in moves:
                value, _ = self.minimax(apply_move(grid, move), depth - 1, True, alpha, beta)
                if value < best:
                    best, best_move = value, move
                beta = min(beta, best)
                if alpha >= beta:
                    break
        return best, best_move

    def best_move(self, grid, red_turn):
        return self.minimax(grid, self.search_depth, red_turn)


class XiangqiBoard:
    """9x10 board; grid[row][col] holds a piece code or None."""

    rows = ROWS
    columns = COLS

    def __init__(self, initial=True):
        self.grid = [[None] * COLS for _ in range(ROWS)]
        if initial:
            self.setup_initial()

    def setup_initial(self):
        for r, line in enumerate(INITIAL_LAYOUT):
            for c, ch in enumerate(line):
                self.grid[r][c] = None if ch == "." else ch

    def place_piece(self, row, col, piece):
        self.grid[row][col] = piece

    def get_piece(self, row, col):
        return self.grid[row][col]

    def render(self, style="standard"):
        if style == "compact":
            separator = ""
        elif style == "expanded":
            separator = "   "
        else:
            separator = " "

        def symbol(piece):
            if piece is None:
                return "." if style == "compact" else "+"
            return piece if style == "compact" else NAMES[piece]

        lines = ["  " + separator.join(COLUMN_LETTERS)]
        for r in range(ROWS):
            lines.append(f"{r} " + separator.join(symbol(self.grid[r][c]) for c in range(COLS)))
            if r == 4:
                lines.append("   楚 河          汉 界")
        return "\n".join(lines)


class XiangqiGame(BattleBase):
    GAME_TYPE = "xiangqi"

    def __init__(self, player1, player2, db_manager, config_manager):
        super().__init__(player1, player2, db_manager, config_manager)
        self.board = XiangqiBoard(initial=True)
        self.evaluator = SituationEvaluator(search_depth=2)

    def _is_valid_move(self, from_row, from_col, to_row, to_col):
        """Pure rule check: piece exists, movement pattern, and own king not left in check."""
        if not (in_bounds(from_row, from_col) and in_bounds(to_row, to_col)):
            return False
        grid = self.board.grid
        if grid[from_row][from_col] is None:
            return False
        return move_is_legal(grid, from_row, from_col, to_row, to_col)

    def _is_turn_valid(self, from_row, from_col):
        piece = self.board.grid[from_row][from_col]
        return piece is not None and is_red(piece) == (self.turn_index == 0)

    def play(self, from_row, from_col, to_row, to_col):
        """Execute a legal move for the side to move. Returns 'invalid', 'win', 'check' or 'ok'."""
        if not self._is_valid_move(from_row, from_col, to_row, to_col):
            return "invalid"
        if not self._is_turn_valid(from_row, from_col):
            return "invalid"
        grid = self.board.grid
        piece = grid[from_row][from_col]
        captured = grid[to_row][to_col]
        turn = self.turn_index
        token = square_token(from_row, from_col) + square_token(to_row, to_col)
        self.board.place_piece(to_row, to_col, piece)
        self.board.place_piece(from_row, from_col, None)
        self.move_tokens.append(token)
        self.last_move = {
            "from": (from_row, from_col),
            "to": (to_row, to_col),
            "piece": piece,
            "captured": captured,
            "token": token,
            "turn_index": turn,
        }
        self.log_operation("move", f"{self.current_player().name} moved {NAMES[piece]} {token}")
        self._after_move()
        mover = self.current_player()
        opponent_red = not is_red(piece)
        if not has_legal_move(self.board.grid, opponent_red):
            result = "checkmate" if in_check(self.board.grid, opponent_red) else "stalemate"
            self.finish(mover, result)
            return "win"
        self.turn_index = 1 - turn
        if in_check(self.board.grid, opponent_red):
            return "check"
        return "ok"

    def restore_from_sequence(self, tokens):
        for token in tokens:
            move = parse_move_text(token)
            if move is None or not self._is_valid_move(*move):
                raise ValueError(f"invalid move in stored record: {token}")
            fr, fc, tr, tc = move
            piece = self.board.grid[fr][fc]
            self.board.place_piece(tr, tc, piece)
            self.board.place_piece(fr, fc, None)
            self.move_tokens.append(square_token(fr, fc) + square_token(tr, tc))
            self.turn_index = 1 - self.turn_index
        self.last_move = None

    def _revert_move(self, info):
        fr, fc = info["from"]
        tr, tc = info["to"]
        self.board.place_piece(fr, fc, info["piece"])
        self.board.place_piece(tr, tc, info["captured"])

    def hint(self):
        """Minimax tip for the side to move. Tips are only offered from the 10th move on."""
        if len(self.move_tokens) < TIP_MIN_MOVES:
            return f"提示功能在对局进行到第 {TIP_MIN_MOVES} 步后可用。"
        red_turn = self.turn_index == 0
        score, move = self.evaluator.best_move(self.board.grid, red_turn)
        if move is None:
            return "当前无合法走法。"
        fr, fc, tr, tc = move
        return f"建议走法: {square_token(fr, fc)}{square_token(tr, tc)} (评估分 {score:.0f})"

    def _show(self):
        print()
        print(self.board.render(self.display_style()))
        if self.last_move:
            print(f"Last move: {self.last_move['token']}")
        print(f"红方: {self.player1.name}    黑方: {self.player2.name}    当前: {self.current_player().name}")

    def run(self):
        """Interactive loop. Returns the winner Player, or None if saved."""
        print("中国象棋对局。输入走法如 b7b4（列 a-i，行 0-9，行 0 为黑方底线）")
        print("命令: undo 悔棋 / resign 认输 / hint 提示 / save 保存并返回")
        while not self.finished:
            self._show()
            raw = input(f"[{self.current_player().name}] 请输入走法: ").strip()
            command = raw.lower()
            if command == "undo":
                print("已悔棋。" if self.undo() else "没有可以悔的棋（仅可悔最近一步）。")
                continue
            if command in ("resign", "forfeit", "giveup"):
                self.forfeit()
                print(f"{self.winner.name} 获胜（对方认输）。")
                break
            if command in ("hint", "tip"):
                print(self.hint())
                continue
            if command in ("save", "exit", "quit"):
                self.save_progress()
                print("对局已保存，可稍后通过「Continue Battle」继续。")
                return None
            move = parse_move_text(raw)
            if move is None:
                print("走法格式错误：请输入如 b7b4 的格式。")
                continue
            status = self.play(*move)
            if status == "invalid":
                print("走法不合法（请检查棋子走法、阻挡、九宫、过河、执行方以及是否使己方被将军）。")
            elif status == "win":
                self._show()
                if self.victory_result == "checkmate":
                    print(f"将死！{self.winner.name} 获胜。")
                else:
                    print(f"困毙（无棋可走视为负）！{self.winner.name} 获胜。")
            elif status == "check":
                print("将军！")
        return self.winner
