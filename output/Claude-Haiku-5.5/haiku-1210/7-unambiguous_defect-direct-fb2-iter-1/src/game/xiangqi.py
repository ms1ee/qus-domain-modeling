"""Chinese chess (xiangqi) rules engine, minimax tips and command-line battle loop.

Coordinates: grid[row][col], row 0 is Black's back rank (top), row 9 is Red's
back rank (bottom). Columns are labelled A-I. A move is written as
<from-col><from-row><to-col><to-row>, e.g. "B2E2".
Uppercase piece codes are Red, lowercase are Black.
"""

from utils.console import read_input

ROWS = 10
COLS = 9
FILE_LABELS = "ABCDEFGHI"
RED = "red"
BLACK = "black"
TIP_MIN_MOVES = 40          # tips are only offered in the late phase of a game
MINIMAX_DEPTH = 2           # our move + opponent reply
FLUSH_INTERVAL = 5
MATE_SCORE = 100000

PIECE_VALUES = {"K": 10000, "R": 900, "C": 450, "H": 400, "A": 200, "E": 200, "P": 100}
CHINESE_NAMES = {
    RED: {"K": "帅", "A": "仕", "E": "相", "H": "马", "R": "车", "C": "炮", "P": "兵"},
    BLACK: {"K": "将", "A": "士", "E": "象", "H": "马", "R": "车", "C": "炮", "P": "卒"},
}
COMPACT_NAMES = {RED: None, BLACK: None}

XIANGQI_HELP = (
    "走法格式: 起点列行 终点列行，如 B2E2（列A-I，行0-9，行0在黑方底线）| "
    "tip 提示 | resign 认输 | save 暂存对局 | help 帮助"
)


# ----------------------------------------------------------- module helpers
def color_of(piece):
    return RED if piece.isupper() else BLACK


def opposite(color):
    return BLACK if color == RED else RED


def in_bounds(row, col):
    return 0 <= row < ROWS and 0 <= col < COLS


def in_palace(color, row, col):
    if not (3 <= col <= 5):
        return False
    if color == RED:
        return 7 <= row <= 9
    return 0 <= row <= 2


def crossed_river(color, row):
    """True when a piece of `color` located on `row` has crossed the river."""
    if color == RED:
        return row <= 4
    return row >= 5


def count_between(grid, fr, fc, tr, tc):
    """Number of pieces strictly between two squares on a straight line."""
    if fr == tr:
        lo, hi = sorted((fc, tc))
        return sum(1 for c in range(lo + 1, hi) if grid[fr][c] is not None)
    if fc == tc:
        lo, hi = sorted((fr, tr))
        return sum(1 for r in range(lo + 1, hi) if grid[r][fc] is not None)
    return -1


def pattern_ok(grid, fr, fc, tr, tc):
    """Movement geometry of the piece at (fr, fc) toward (tr, tc).

    Handles blocking (horses' legs, elephants' eyes, chariots, cannons),
    palace restrictions, river restrictions and soldier promotion of sideways
    movement. Does not check own-piece capture or self-check.
    """
    piece = grid[fr][fc]
    color = color_of(piece)
    kind = piece.upper()
    dr, dc = tr - fr, tc - fc
    adr, adc = abs(dr), abs(dc)
    target = grid[tr][tc]

    if kind == "K":
        return in_palace(color, tr, tc) and adr + adc == 1
    if kind == "A":
        return in_palace(color, tr, tc) and adr == 1 and adc == 1
    if kind == "E":
        if adr != 2 or adc != 2:
            return False
        if crossed_river(color, tr):
            return False
        return grid[fr + dr // 2][fc + dc // 2] is None
    if kind == "H":
        if adr == 2 and adc == 1:
            leg = (fr + dr // 2, fc)
        elif adr == 1 and adc == 2:
            leg = (fr, fc + dc // 2)
        else:
            return False
        return grid[leg[0]][leg[1]] is None
    if kind == "R":
        if dr != 0 and dc != 0:
            return False
        return count_between(grid, fr, fc, tr, tc) == 0
    if kind == "C":
        if dr != 0 and dc != 0:
            return False
        between = count_between(grid, fr, fc, tr, tc)
        if target is None:
            return between == 0
        return between == 1
    if kind == "P":
        forward = -1 if color == RED else 1
        if dr == forward and dc == 0:
            return True
        if crossed_river(color, fr) and dr == 0 and adc == 1:
            return True
        return False
    return False


def find_king(grid, color):
    symbol = "K" if color == RED else "k"
    for r in range(ROWS):
        for c in range(COLS):
            if grid[r][c] == symbol:
                return r, c
    return None


def kings_face(grid):
    red_king = find_king(grid, RED)
    black_king = find_king(grid, BLACK)
    if red_king is None or black_king is None:
        return False
    if red_king[1] != black_king[1]:
        return False
    return count_between(grid, red_king[0], red_king[1],
                         black_king[0], black_king[1]) == 0


def simulate_move(grid, fr, fc, tr, tc):
    new_grid = [row[:] for row in grid]
    new_grid[tr][tc] = new_grid[fr][fc]
    new_grid[fr][fc] = None
    return new_grid


def is_in_check(grid, color):
    king = find_king(grid, color)
    if king is None:
        return False
    kr, kc = king
    for r in range(ROWS):
        for c in range(COLS):
            piece = grid[r][c]
            if piece is not None and color_of(piece) != color:
                if pattern_ok(grid, r, c, kr, kc):
                    return True
    return False


def is_legal_move(grid, fr, fc, tr, tc):
    """Full legality: geometry, own-capture, flying generals and self-check."""
    if not (in_bounds(fr, fc) and in_bounds(tr, tc)):
        return False
    if fr == tr and fc == tc:
        return False
    piece = grid[fr][fc]
    if piece is None:
        return False
    target = grid[tr][tc]
    if target is not None and color_of(target) == color_of(piece):
        return False
    if not pattern_ok(grid, fr, fc, tr, tc):
        return False
    new_grid = simulate_move(grid, fr, fc, tr, tc)
    if kings_face(new_grid):
        return False
    return not is_in_check(new_grid, color_of(piece))


def legal_moves_on_grid(grid, color):
    moves = []
    for r in range(ROWS):
        for c in range(COLS):
            piece = grid[r][c]
            if piece is None or color_of(piece) != color:
                continue
            for tr in range(ROWS):
                for tc in range(COLS):
                    if is_legal_move(grid, r, c, tr, tc):
                        moves.append((r, c, tr, tc))
    return moves


def has_legal_move(grid, color):
    for r in range(ROWS):
        for c in range(COLS):
            piece = grid[r][c]
            if piece is None or color_of(piece) != color:
                continue
            for tr in range(ROWS):
                for tc in range(COLS):
                    if is_legal_move(grid, r, c, tr, tc):
                        return True
    return False


def evaluate_grid(grid):
    """Material plus soldier river-crossing bonus, from Red's perspective."""
    score = 0
    for r in range(ROWS):
        for c in range(COLS):
            piece = grid[r][c]
            if piece is None:
                continue
            color = color_of(piece)
            kind = piece.upper()
            value = PIECE_VALUES[kind]
            if kind == "P" and crossed_river(color, r):
                value += 60
            score += value if color == RED else -value
    return score


def minimax(grid, to_move, depth):
    """Plain minimax over legal moves. Scores are from Red's perspective."""
    if depth == 0:
        return evaluate_grid(grid)
    moves = legal_moves_on_grid(grid, to_move)
    if not moves:
        # No legal move: checkmate or stalemate, the side to move loses.
        return -MATE_SCORE if to_move == RED else MATE_SCORE
    if to_move == RED:
        best = None
        for move in moves:
            value = minimax(simulate_move(grid, *move), BLACK, depth - 1)
            if best is None or value > best:
                best = value
        return best
    best = None
    for move in moves:
        value = minimax(simulate_move(grid, *move), RED, depth - 1)
        if best is None or value < best:
            best = value
    return best


def best_move(grid, color, depth=MINIMAX_DEPTH):
    """Return ((fr, fc, tr, tc), score) for the best move, or (None, None)."""
    moves = legal_moves_on_grid(grid, color)
    if not moves:
        return None, None
    chosen, chosen_score = None, None
    for move in moves:
        score = minimax(simulate_move(grid, *move), opposite(color), depth - 1)
        if chosen is None:
            chosen, chosen_score = move, score
        elif color == RED and score > chosen_score:
            chosen, chosen_score = move, score
        elif color == BLACK and score < chosen_score:
            chosen, chosen_score = move, score
    return chosen, chosen_score


# ---------------------------------------------------------------- board
class XiangqiBoard:
    """10x9 xiangqi board. grid[row][col] is a piece code or None."""

    def __init__(self, setup=True):
        self.grid = [[None] * COLS for _ in range(ROWS)]
        if setup:
            self.setup_initial()

    def setup_initial(self):
        back_rank = "RHEAKAEHR"
        for col, piece in enumerate(back_rank):
            self.grid[0][col] = piece.lower()
            self.grid[9][col] = piece
        self.grid[2][1] = self.grid[2][7] = "c"
        self.grid[7][1] = self.grid[7][7] = "C"
        for col in (0, 2, 4, 6, 8):
            self.grid[3][col] = "p"
            self.grid[6][col] = "P"

    def place_piece(self, row, col, piece):
        """Place a piece code; None clears the cell."""
        self.grid[row][col] = piece if piece else None

    def get_piece(self, row, col):
        if in_bounds(row, col):
            return self.grid[row][col]
        return None

    def find_king(self, color):
        return find_king(self.grid, color)

    def render(self, style="standard"):
        lines = []
        if style == "compact":
            lines.append("  " + FILE_LABELS)
            for r in range(ROWS):
                cells = "".join(self._compact_glyph(self.grid[r][c]) for c in range(COLS))
                lines.append("%d %s" % (r, cells))
            return "\n".join(lines)

        lines.append("   " + "".join(label + " " for label in FILE_LABELS).rstrip())
        for r in range(ROWS):
            cells = "".join(self._wide_glyph(self.grid[r][c]) for c in range(COLS))
            lines.append(("%2d " % r + cells).rstrip())
            if r == 4:
                lines.append("      楚 河          汉 界")
            if style == "expanded" and r < ROWS - 1:
                lines.append("")
        return "\n".join(lines)

    @staticmethod
    def _wide_glyph(piece):
        if piece is None:
            return "＋"
        return CHINESE_NAMES[color_of(piece)][piece.upper()]

    @staticmethod
    def _compact_glyph(piece):
        if piece is None:
            return "+"
        return piece


# ------------------------------------------------------------------ game
class XiangqiGame:
    """A xiangqi battle: player1 plays Red (moves first), player2 plays Black."""

    def __init__(self, player1, player2, db_manager, config_manager):
        self.player1 = player1
        self.player2 = player2
        self.db = db_manager
        self.config = config_manager
        self.board = XiangqiBoard()
        self.current_color = RED
        self.move_texts = []
        self.operation_log = []
        self.game_id = None
        self.start_time = None
        self.end_time = None
        self.winner = None
        self.finished = False
        self.result = ""
        self._pending_flush = 0

    # ----------------------------------------------------------- helpers
    def _player_of(self, color):
        return self.player1 if color == RED else self.player2

    @staticmethod
    def _side_name(color):
        return "红方" if color == RED else "黑方"

    def _coord_text(self, fr, fc, tr, tc):
        return "%s%d%s%d" % (FILE_LABELS[fc], fr, FILE_LABELS[tc], tr)

    def _log(self, message):
        entry = "[%s] %s" % (time.strftime("%H:%M:%S"), message)
        self.operation_log.append(entry)
        if self.game_id is not None:
            self.db.add_operation_log(self.game_id, entry)

    def start_record(self):
        self.start_time = int(time.time())
        self.game_id = self.db.create_game_record(
            "xiangqi", self.player1.player_id, self.player2.player_id, self.start_time)
        self._log("对局开始: %s(红) vs %s(黑)" % (self.player1.name, self.player2.name))

    def render_board(self):
        style = self.config.get_board_style() if self.config else "standard"
        return self.board.render(style)

    @staticmethod
    def _parse_move(text):
        if not isinstance(text, str):
            return None
        token = text.strip().upper().replace("-", "").replace(" ", "")
        if len(token) != 4:
            return None
        if token[0] not in FILE_LABELS or token[2] not in FILE_LABELS:
            return None
        if not token[1].isdigit() or not token[3].isdigit():
            return None
        fr, fc = int(token[1]), FILE_LABELS.index(token[0])
        tr, tc = int(token[3]), FILE_LABELS.index(token[2])
        if not (in_bounds(fr, fc) and in_bounds(tr, tc)):
            return None
        return fr, fc, tr, tc

    def _is_valid_move(self, from_row, from_col, to_row, to_col):
        """Full legality check for the piece on the start square."""
        return is_legal_move(self.board.grid, from_row, from_col, to_row, to_col)

    def has_legal_move(self, color):
        return has_legal_move(self.board.grid, color)

    # ------------------------------------------------------- move handling
    def make_move(self, text):
        """Play a move written as e.g. 'B2E2'. Returns (ok, message)."""
        if self.finished:
            return False, "对局已经结束。"
        parsed = self._parse_move(text)
        if parsed is None:
            return False, "走法格式错误，请输入如 B2E2 的走法（列A-I，行0-9）。"
        fr, fc, tr, tc = parsed
        grid = self.board.grid
        piece = grid[fr][fc]
        if piece is None:
            return False, "起点没有棋子。"
        if color_of(piece) != self.current_color:
            return False, "这不是你的棋子。"
        if not self._is_valid_move(fr, fc, tr, tc):
            target = grid[tr][tc]
            if target is not None and color_of(target) == color_of(piece):
                return False, "不能吃掉自己的棋子。"
            if not pattern_ok(grid, fr, fc, tr, tc):
                return False, "该棋子不能这样走。"
            return False, "走后会导致己方被将军或将帅照面，走法不合规则。"

        color = self.current_color
        captured = grid[tr][tc]
        self.board.place_piece(tr, tc, piece)
        self.board.place_piece(fr, fc, None)
        coord = self._coord_text(fr, fc, tr, tc)
        self.move_texts.append(coord)
        self._log("%s走棋 %s" % (self._player_of(color).name, coord))
        self._pending_flush += 1

        if captured is not None and captured.upper() == "K":
            self._finish(color, "win")
            return True, "吃掉将帅，%s获胜！" % self._player_of(color).name

        opp = opposite(color)
        self.current_color = opp
        check = is_in_check(self.board.grid, opp)
        if not has_legal_move(self.board.grid, opp):
            if check:
                self._finish(color, "checkmate")
                return True, "将死！%s获胜！" % self._player_of(color).name
            self._finish(color, "stalemate")
            return True, "困毙（无子可动）！%s获胜！" % self._player_of(color).name

        if self._pending_flush >= FLUSH_INTERVAL:
            self.flush()
        return True, "走棋成功: %s%s" % (coord, "  将军！" if check else "")

    def resign(self):
        if self.finished:
            return False
        loser = self.current_color
        self._log("%s认输" % self._player_of(loser).name)
        self._finish(opposite(loser), "forfeit")
        return True

    def get_tip(self):
        """Minimax suggestion. Only offered in the late phase of the game."""
        if self.finished:
            return "对局已经结束。"
        if len(self.move_texts) < TIP_MIN_MOVES:
            return "提示功能仅在对局后期（第%d步之后）开放。" % TIP_MIN_MOVES
        move, score = best_move(self.board.grid, self.current_color, MINIMAX_DEPTH)
        if move is None:
            return "当前没有可行走法。"
        fr, fc, tr, tc = move
        return "建议走法: %s（局面评分 %+d，红方视角）" % (
            self._coord_text(fr, fc, tr, tc), score)

    def _finish(self, winner_color, result):
        self.finished = True
        self.result = result
        self.end_time = int(time.time())
        self.winner = self._player_of(winner_color) if winner_color else None
        self._pending_flush = 0
        if self.game_id is not None:
            winner_id = self.winner.player_id if self.winner else None
            self.db.finish_game(self.game_id, winner_id, self.end_time,
                                len(self.move_texts), self.move_texts, result=result)
        self._log("对局结束: %s" % (self.winner.name if self.winner else "和棋"))

    def flush(self):
        self._pending_flush = 0
        if self.game_id is not None:
            self.db.save_moves(self.game_id, self.move_texts)

    def suspend(self):
        self._log("对局暂存")
        self.flush()

    def restore(self, game_id, move_texts):
        """Replay recorded moves and attach the game to an existing record."""
        self.game_id = None
        for text in move_texts:
            ok, _ = self.make_move(text)
            if not ok:
                break
        self.operation_log = []
        self.game_id = game_id
        self._pending_flush = 0
        self._log("对局已恢复，共 %d 步" % len(self.move_texts))
        return True

    # ------------------------------------------------------------ battle loop
    def play(self):
        """Run the interactive loop. Returns the winner Player or None."""
        if self.game_id is None:
            self.start_record()
        print(XIANGQI_HELP)
        while not self.finished:
            print(self.render_board())
            player = self._player_of(self.current_color)
            raw = read_input("[%s %s] 请输入走法或命令: "
                             % (self._side_name(self.current_color), player.name))
            if raw is None:
                self.suspend()
                print("对局已暂存，可在“继续对局”中恢复。")
                return None
            cmd = raw.lower()
            if cmd in ("resign", "认输"):
                self.resign()
                print("已认输。")
            elif cmd in ("tip", "提示"):
                print(self.get_tip())
            elif cmd in ("save", "暂存", "暂停"):
                self.suspend()
                print("对局已暂存，可在“继续对局”中恢复。")
                return None
            elif cmd in ("help", "帮助"):
                print(XIANGQI_HELP)
            elif cmd == "":
                print("请输入走法或命令。")
            else:
                _, message = self.make_move(raw)
                print(message)
        print(self.render_board())
        if self.winner:
            print("对局结束，胜者：%s" % self.winner.name)
        else:
            print("对局结束，和棋。")
        return self.winner
