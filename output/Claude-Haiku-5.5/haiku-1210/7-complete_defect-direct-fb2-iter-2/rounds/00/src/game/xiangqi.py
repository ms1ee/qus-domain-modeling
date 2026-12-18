"""Chinese chess (xiangqi) battle module."""

import re
import time

ROWS = 10
COLS = 9
RED = "red"
BLACK = "black"
PIECE_NAMES_RED = {"K": "帅", "A": "仕", "E": "相", "H": "马",
                   "R": "车", "C": "炮", "P": "兵"}
PIECE_NAMES_BLACK = {"K": "将", "A": "士", "E": "象", "H": "马",
                     "R": "车", "C": "炮", "P": "卒"}
PIECE_VALUES = {"K": 10000, "A": 200, "E": 200, "H": 400,
                "R": 900, "C": 450, "P": 100}
VALID_CODES = set("KAEHRCP") | set("kaehrcp")
COL_LETTERS = "abcdefghi"
SEPARATORS = {"compact": "", "standard": " ", "expanded": "  "}
MATE_SCORE = 100000
ENDGAME_PIECE_LIMIT = 12   # tips are only offered in the endgame phase
TIP_DEPTH = 2              # plies searched by the minimax tip engine
CACHE_INTERVAL = 5
_MOVE_RE = re.compile(r"^([a-iA-I])\s*(\d)\s*([a-iA-I])\s*(\d)$")


# ----- coordinate helpers ---------------------------------------------------
def to_token(fr, fc, tr, tc):
    return f"{COL_LETTERS[fc]}{fr}{COL_LETTERS[tc]}{tr}"


def parse_token(text):
    """'b7e7' -> (from_row, from_col, to_row, to_col) or None."""
    if not isinstance(text, str):
        return None
    match = _MOVE_RE.match(text.strip())
    if not match:
        return None
    fc = ord(match.group(1).lower()) - ord("a")
    fr = int(match.group(2))
    tc = ord(match.group(3).lower()) - ord("a")
    tr = int(match.group(4))
    if in_bounds(fr, fc) and in_bounds(tr, tc):
        return fr, fc, tr, tc
    return None


# ----- rule primitives ------------------------------------------------------
def in_bounds(row, col):
    return 0 <= row < ROWS and 0 <= col < COLS


def color_of(piece):
    if not piece:
        return None
    return RED if piece.isupper() else BLACK


def opposite(color):
    return BLACK if color == RED else RED


def in_palace(row, col, color):
    if not 3 <= col <= 5:
        return False
    return 7 <= row <= 9 if color == RED else 0 <= row <= 2


def on_own_side(row, color):
    return row >= 5 if color == RED else row <= 4


def _sign(value):
    return (value > 0) - (value < 0)


def _count_between(grid, fr, fc, tr, tc):
    """Pieces strictly between two squares on the same row or column."""
    sr, sc = _sign(tr - fr), _sign(tc - fc)
    r, c = fr + sr, fc + sc
    count = 0
    while (r, c) != (tr, tc):
        if grid[r][c] is not None:
            count += 1
        r, c = r + sr, c + sc
    return count


def pseudo_legal(grid, fr, fc, tr, tc):
    """Movement-geometry check for a single piece, ignoring self-check."""
    if not (in_bounds(fr, fc) and in_bounds(tr, tc)):
        return False
    if (fr, fc) == (tr, tc):
        return False
    piece = grid[fr][fc]
    if piece is None:
        return False
    color = color_of(piece)
    target = grid[tr][tc]
    if target is not None and color_of(target) == color:
        return False
    dr, dc = tr - fr, tc - fc
    adr, adc = abs(dr), abs(dc)
    kind = piece.upper()

    if kind == "K":
        return in_palace(tr, tc, color) and adr + adc == 1
    if kind == "A":
        return in_palace(tr, tc, color) and adr == 1 and adc == 1
    if kind == "E":
        if adr != 2 or adc != 2 or not on_own_side(tr, color):
            return False
        return grid[fr + dr // 2][fc + dc // 2] is None
    if kind == "H":
        if (adr, adc) == (2, 1):
            leg = (fr + _sign(dr), fc)
        elif (adr, adc) == (1, 2):
            leg = (fr, fc + _sign(dc))
        else:
            return False
        return grid[leg[0]][leg[1]] is None
    if kind == "R":
        if dr != 0 and dc != 0:
            return False
        return _count_between(grid, fr, fc, tr, tc) == 0
    if kind == "C":
        if dr != 0 and dc != 0:
            return False
        between = _count_between(grid, fr, fc, tr, tc)
        return between == 0 if target is None else between == 1
    if kind == "P":
        forward = -1 if color == RED else 1
        if dr == forward and dc == 0:
            return True
        crossed = not on_own_side(fr, color)
        return dr == 0 and adc == 1 and crossed
    return False


def find_king(grid, color):
    target = "K" if color == RED else "k"
    for r in range(ROWS):
        for c in range(COLS):
            if grid[r][c] == target:
                return r, c
    return None


def kings_face(grid):
    red = find_king(grid, RED)
    black = find_king(grid, BLACK)
    if red is None or black is None or red[1] != black[1]:
        return False
    return _count_between(grid, black[0], black[1], red[0], red[1]) == 0


def is_attacked(grid, row, col, by_color):
    for fr in range(ROWS):
        for fc in range(COLS):
            piece = grid[fr][fc]
            if piece and color_of(piece) == by_color and pseudo_legal(grid, fr, fc, row, col):
                return True
    return False


def in_check(grid, color):
    king = find_king(grid, color)
    if king is None:
        return True
    return is_attacked(grid, king[0], king[1], opposite(color))


def apply_move(grid, fr, fc, tr, tc):
    new_grid = [row[:] for row in grid]
    new_grid[tr][tc] = new_grid[fr][fc]
    new_grid[fr][fc] = None
    return new_grid


def is_legal(grid, fr, fc, tr, tc):
    if not pseudo_legal(grid, fr, fc, tr, tc):
        return False
    color = color_of(grid[fr][fc])
    new_grid = apply_move(grid, fr, fc, tr, tc)
    return not in_check(new_grid, color) and not kings_face(new_grid)


def legal_moves(grid, color):
    moves = []
    for fr in range(ROWS):
        for fc in range(COLS):
            piece = grid[fr][fc]
            if piece is None or color_of(piece) != color:
                continue
            for tr in range(ROWS):
                for tc in range(COLS):
                    if is_legal(grid, fr, fc, tr, tc):
                        moves.append((fr, fc, tr, tc))
    return moves


def evaluate(grid, color):
    """Material balance from the perspective of `color`."""
    score = 0
    for row in grid:
        for piece in row:
            if piece:
                value = PIECE_VALUES[piece.upper()]
                score += value if color_of(piece) == color else -value
    return score


def _search(grid, turn, depth, root_color, alpha, beta):
    """Minimax with alpha-beta pruning."""
    moves = legal_moves(grid, turn)
    if not moves:
        return -MATE_SCORE if turn == root_color else MATE_SCORE
    if depth == 0:
        return evaluate(grid, root_color)
    if turn == root_color:
        best = float("-inf")
        for fr, fc, tr, tc in moves:
            value = _search(apply_move(grid, fr, fc, tr, tc), opposite(turn),
                            depth - 1, root_color, alpha, beta)
            best = max(best, value)
            alpha = max(alpha, best)
            if beta <= alpha:
                break
    else:
        best = float("inf")
        for fr, fc, tr, tc in moves:
            value = _search(apply_move(grid, fr, fc, tr, tc), opposite(turn),
                            depth - 1, root_color, alpha, beta)
            best = min(best, value)
            beta = min(beta, best)
            if beta <= alpha:
                break
    return best


# ----- board ----------------------------------------------------------------
class XiangqiBoard:
    """10 rows x 9 columns; row 0 is Black's back rank, row 9 is Red's."""

    def __init__(self):
        self.grid = [[None] * COLS for _ in range(ROWS)]

    def place_piece(self, row, col, piece):
        if not in_bounds(row, col):
            raise ValueError(f"position out of bounds: {row}, {col}")
        if piece is not None and piece not in VALID_CODES:
            raise ValueError(f"invalid piece code: {piece}")
        self.grid[row][col] = piece

    def get_piece(self, row, col):
        return self.grid[row][col]

    def initial_setup(self):
        back = ["R", "H", "E", "A", "K", "A", "E", "H", "R"]
        for col, code in enumerate(back):
            self.grid[9][col] = code
            self.grid[0][col] = code.lower()
        self.grid[7][1] = self.grid[7][7] = "C"
        self.grid[2][1] = self.grid[2][7] = "c"
        for col in (0, 2, 4, 6, 8):
            self.grid[6][col] = "P"
            self.grid[3][col] = "p"

    def piece_count(self):
        return sum(1 for row in self.grid for p in row if p)

    @staticmethod
    def _cell_text(piece):
        if piece is None:
            return "+ "
        names = PIECE_NAMES_RED if piece.isupper() else PIECE_NAMES_BLACK
        return names[piece.upper()]

    def render(self, style="standard"):
        sep = SEPARATORS.get(style, " ")
        lines = ["   " + sep.join(letter.ljust(2) for letter in COL_LETTERS)]
        for r in range(ROWS):
            cells = sep.join(self._cell_text(self.grid[r][c]) for c in range(COLS))
            lines.append(f"{r:>2} {cells}")
            if r == 4:
                lines.append("   " + "-" * 6 + " 楚 河 " + "-" * 4 + " 汉 界 " + "-" * 6)
        return "\n".join(lines)


# ----- game -----------------------------------------------------------------
class XiangqiGame:
    """A two-player xiangqi match. Player1 plays Red and moves first."""

    def __init__(self, player1, player2, db_manager, config_manager):
        self.player1 = player1   # Red
        self.player2 = player2   # Black
        self.db = db_manager
        self.config = config_manager
        self.board = XiangqiBoard()
        self.board.initial_setup()
        self.turn = RED
        self.moves = []          # tokens such as 'b7e7'
        self.game_id = None
        self.start_time = None
        self.finished = False
        self.winner = None
        self.last_move = None

    def _player_of(self, color):
        return self.player1 if color == RED else self.player2

    def current_player(self):
        return self._player_of(self.turn)

    def _is_valid_move(self, from_row, from_col, to_row, to_col):
        return is_legal(self.board.grid, from_row, from_col, to_row, to_col)

    def legal_moves(self, color=None):
        return legal_moves(self.board.grid, color or self.turn)

    def _apply_move(self, fr, fc, tr, tc):
        """Pure board update (no logging or persistence)."""
        piece = self.board.get_piece(fr, fc)
        self.board.place_piece(tr, tc, piece)
        self.board.place_piece(fr, fc, None)
        token = to_token(fr, fc, tr, tc)
        self.moves.append(token)
        self.last_move = token
        self.turn = opposite(self.turn)
        return token

    def resume(self, game_id, tokens, start_time=None):
        """Restores an unfinished battle by replaying its recorded moves."""
        self.game_id = game_id
        self.start_time = start_time or int(time.time())
        for token in tokens:
            parsed = parse_token(token)
            if parsed is None or not self._is_valid_move(*parsed):
                raise ValueError(f"corrupted move record: {token}")
            self._apply_move(*parsed)
        self.db.log_operation(game_id, "resume", f"{len(tokens)} moves restored",
                              step=len(tokens))

    def start_new(self):
        self.start_time = int(time.time())
        self.game_id = self.db.create_game_record(
            "xiangqi", self.player1.player_id, self.player2.player_id, self.start_time)
        self.db.log_operation(self.game_id, "start",
                              f"{self.player1.name}(红) vs {self.player2.name}(黑)")

    def make_move(self, fr, fc, tr, tc):
        if self.finished:
            return False
        piece = self.board.get_piece(fr, fc)
        if color_of(piece) != self.turn:
            return False
        if not self._is_valid_move(fr, fc, tr, tc):
            return False
        mover = self.turn
        token = self._apply_move(fr, fc, tr, tc)
        self.db.log_operation(self.game_id, "move", token, step=len(self.moves))
        grid = self.board.grid
        if not legal_moves(grid, self.turn):
            reason = "checkmate" if in_check(grid, self.turn) else "stalemate"
            self._finish(self._player_of(mover), reason)
        else:
            if in_check(grid, self.turn):
                print("将军！")
            if len(self.moves) % CACHE_INTERVAL == 0:
                self._save_cache()
        return True

    def suggest_move(self):
        """Minimax tip. Only available in the endgame (<= ENDGAME_PIECE_LIMIT pieces).

        Returns (token, score) or None when unavailable.
        """
        if self.finished or self.board.piece_count() > ENDGAME_PIECE_LIMIT:
            return None
        grid = self.board.grid
        best_move, best_score = None, float("-inf")
        for fr, fc, tr, tc in legal_moves(grid, self.turn):
            child = apply_move(grid, fr, fc, tr, tc)
            score = _search(child, opposite(self.turn), TIP_DEPTH - 1,
                            self.turn, float("-inf"), float("inf"))
            if score > best_score:
                best_move, best_score = (fr, fc, tr, tc), score
        if best_move is None:
            return None
        return to_token(*best_move), best_score

    def forfeit(self):
        self.db.log_operation(self.game_id, "forfeit", self.current_player().name,
                              step=len(self.moves))
        self._finish(self._player_of(opposite(self.turn)), "forfeit")

    def _finish(self, winner_player, reason):
        self.finished = True
        self.winner = winner_player
        self.db.finish_game(self.game_id, winner_player.player_id, int(time.time()),
                            len(self.moves), self.moves, reason)
        self.db.log_operation(self.game_id, "finish", reason, step=len(self.moves))

    def _save_cache(self):
        if self.game_id is not None:
            self.db.save_cache(self.game_id, self.moves)

    # ----- interaction ----------------------------------------------------
    def _show_board(self):
        style = self.config.get_board_style() if self.config else "standard"
        print(self.board.render(style))
        if self.last_move:
            print(f"上一手：{self.last_move}  总步数：{len(self.moves)}")

    def play(self):
        """Runs the interactive loop. Returns 'finished' or 'suspended'."""
        if self.game_id is None:
            self.start_new()
        try:
            while not self.finished:
                self._show_board()
                side = "红方" if self.turn == RED else "黑方"
                text = input(f"{side} {self.current_player().name} 走棋(如 b7e7)，"
                             f"输入 提示/tip、认输/forfeit、存档/save: ").strip()
                lower = text.lower()
                if lower in ("save", "存档", "s"):
                    self._save_cache()
                    print("对局已存档，可在【继续对局】中恢复。")
                    return "suspended"
                if lower in ("forfeit", "resign", "认输"):
                    self.forfeit()
                    continue
                if lower in ("tip", "提示"):
                    tip = self.suggest_move()
                    if tip is None:
                        print("提示仅在残局阶段（棋子数不超过12）提供。")
                    else:
                        print(f"建议走法：{tip[0]}（评估分 {tip[1]}）")
                    continue
                parsed = parse_token(text)
                if parsed is None:
                    print("坐标无效：请输入如 b7e7 的格式（列a-i，行0-9）。")
                    continue
                if not self.make_move(*parsed):
                    print("走法不合法（非己方棋子、不符合走法规则或会导致己方被将军）。")
        except (EOFError, KeyboardInterrupt):
            self._save_cache()
            raise
        if self.winner is None:
            print("对局结束：平局。")
        else:
            print(f"对局结束！胜者：{self.winner.name}")
        return "finished"
