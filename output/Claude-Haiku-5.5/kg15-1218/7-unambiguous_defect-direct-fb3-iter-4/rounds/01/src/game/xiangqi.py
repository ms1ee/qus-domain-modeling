"""Chinese Chess (Xiangqi) battle module."""
import re
import time

ROWS = 10
COLS = 9
RED = "R"
BLACK = "B"
COLUMN_LETTERS = "ABCDEFGHI"
MOVE_PATTERN = re.compile(
    r"\s*([A-Ia-i])\s*([0-9])\s*[-\s]?\s*([A-Ia-i])\s*([0-9])\s*")
SYNC_INTERVAL = 5
WIN_SCORE = 1000000
STYLE_GAP = {"compact": " ", "standard": "  ", "expanded": "   "}
SYMBOLS = {
    "K": "帅", "A": "仕", "E": "相", "H": "马", "R": "车", "C": "炮", "P": "兵",
    "k": "将", "a": "士", "e": "象", "h": "马", "r": "车", "c": "炮", "p": "卒",
}
PIECE_VALUES = {"K": 10000, "A": 200, "E": 200, "H": 400, "R": 900, "C": 450, "P": 100}


def in_bounds(row, col):
    return 0 <= row < ROWS and 0 <= col < COLS


def color_of(piece):
    return RED if piece.isupper() else BLACK


def opposite(side):
    return BLACK if side == RED else RED


def position_to_text(row, col):
    return f"{COLUMN_LETTERS[col]}{row}"


def _palace(color, row, col):
    if not (3 <= col <= 5):
        return False
    if color == RED:
        return 7 <= row <= 9
    return 0 <= row <= 2


def _between_count(grid, fr, fc, tr, tc):
    """Count pieces strictly between two points on the same row or column.

    Returns -1 when the points are not aligned.
    """
    if fr == tr:
        lo, hi = sorted((fc, tc))
        return sum(1 for c in range(lo + 1, hi) if grid[fr][c] is not None)
    if fc == tc:
        lo, hi = sorted((fr, tr))
        return sum(1 for r in range(lo + 1, hi) if grid[r][fc] is not None)
    return -1


def piece_pattern_ok(grid, fr, fc, tr, tc):
    """Movement-rule check for the piece at (fr, fc) moving to (tr, tc).

    Does not consider whether the move exposes the own general.
    """
    if not (in_bounds(fr, fc) and in_bounds(tr, tc)):
        return False
    if fr == tr and fc == tc:
        return False
    piece = grid[fr][fc]
    if piece is None:
        return False
    target = grid[tr][tc]
    color = color_of(piece)
    if target is not None and color_of(target) == color:
        return False
    dr, dc = tr - fr, tc - fc
    adr, adc = abs(dr), abs(dc)
    kind = piece.upper()

    if kind == "K":
        return adr + adc == 1 and _palace(color, tr, tc)

    if kind == "A":
        return adr == 1 and adc == 1 and _palace(color, tr, tc)

    if kind == "E":
        if not (adr == 2 and adc == 2):
            return False
        if color == RED and tr < 5:
            return False
        if color == BLACK and tr > 4:
            return False
        return grid[fr + dr // 2][fc + dc // 2] is None

    if kind == "H":
        if not ((adr == 2 and adc == 1) or (adr == 1 and adc == 2)):
            return False
        if adr == 2:
            leg_r, leg_c = fr + dr // 2, fc
        else:
            leg_r, leg_c = fr, fc + dc // 2
        return grid[leg_r][leg_c] is None

    if kind == "R":
        if not (fr == tr or fc == tc):
            return False
        return _between_count(grid, fr, fc, tr, tc) == 0

    if kind == "C":
        if not (fr == tr or fc == tc):
            return False
        between = _between_count(grid, fr, fc, tr, tc)
        if target is None:
            return between == 0
        return between == 1

    if kind == "P":
        forward = -1 if color == RED else 1
        if dr == forward and dc == 0:
            return True
        crossed = fr <= 4 if color == RED else fr >= 5
        return crossed and dr == 0 and adc == 1

    return False


def find_king(grid, color):
    target = "K" if color == RED else "k"
    for r in range(ROWS):
        for c in range(COLS):
            if grid[r][c] == target:
                return r, c
    return None


def kings_face(grid):
    """True when both generals face each other on an open file."""
    red_king = find_king(grid, RED)
    black_king = find_king(grid, BLACK)
    if red_king is None or black_king is None:
        return False
    if red_king[1] != black_king[1]:
        return False
    return _between_count(grid, black_king[0], black_king[1],
                          red_king[0], red_king[1]) == 0


def is_square_attacked(grid, row, col, by_color):
    for r in range(ROWS):
        for c in range(COLS):
            piece = grid[r][c]
            if piece is not None and color_of(piece) == by_color:
                if piece_pattern_ok(grid, r, c, row, col):
                    return True
    return False


def in_check(grid, color):
    """True when the general of `color` is attacked or the generals face each other."""
    king = find_king(grid, color)
    if king is None:
        return True
    if is_square_attacked(grid, king[0], king[1], opposite(color)):
        return True
    return kings_face(grid)


def pseudo_moves(grid, color):
    """All movement-rule-compliant moves for a side (ignores self-check)."""
    moves = []
    for fr in range(ROWS):
        for fc in range(COLS):
            piece = grid[fr][fc]
            if piece is None or color_of(piece) != color:
                continue
            for tr in range(ROWS):
                for tc in range(COLS):
                    if piece_pattern_ok(grid, fr, fc, tr, tc):
                        moves.append((fr, fc, tr, tc))
    return moves


def move_leaves_in_check(grid, fr, fc, tr, tc):
    piece = grid[fr][fc]
    captured = grid[tr][tc]
    grid[tr][tc] = piece
    grid[fr][fc] = None
    try:
        return in_check(grid, color_of(piece))
    finally:
        grid[fr][fc] = piece
        grid[tr][tc] = captured


def _make(grid, move):
    fr, fc, tr, tc = move
    captured = grid[tr][tc]
    grid[tr][tc] = grid[fr][fc]
    grid[fr][fc] = None
    return captured


def _unmake(grid, move, captured):
    fr, fc, tr, tc = move
    grid[fr][fc] = grid[tr][tc]
    grid[tr][tc] = captured


def evaluate(grid):
    """Material evaluation from Red's perspective."""
    score = 0
    for row in grid:
        for piece in row:
            if piece is None:
                continue
            value = PIECE_VALUES[piece.upper()]
            score += value if color_of(piece) == RED else -value
    return score


def minimax(grid, side, depth):
    """Minimax search over pseudo-legal moves. Used only for tips."""
    if depth == 0:
        return evaluate(grid)
    moves = pseudo_moves(grid, side)
    maximizing = side == RED
    if not moves:
        return -WIN_SCORE if maximizing else WIN_SCORE
    best = None
    for move in moves:
        captured = _make(grid, move)
        score = minimax(grid, opposite(side), depth - 1)
        _unmake(grid, move, captured)
        if best is None or (maximizing and score > best) or (not maximizing and score < best):
            best = score
    return best


class XiangqiBoard:
    """9x10 Xiangqi board. grid[row][col]; None = empty.

    Row 0 is Black's back rank, row 9 is Red's back rank.
    Uppercase = Red, lowercase = Black.
    """

    def __init__(self, empty=False):
        self.grid = [[None] * COLS for _ in range(ROWS)]
        if not empty:
            self.setup_initial()

    def setup_initial(self):
        back = "RHEAKAEHR"
        for c, piece in enumerate(back):
            self.grid[9][c] = piece
            self.grid[0][c] = piece.lower()
        self.grid[7][1] = self.grid[7][7] = "C"
        self.grid[2][1] = self.grid[2][7] = "c"
        for c in (0, 2, 4, 6, 8):
            self.grid[6][c] = "P"
            self.grid[3][c] = "p"

    def place_piece(self, row, col, piece):
        """Place a piece; None clears the cell."""
        self.grid[row][col] = piece

    def get_piece(self, row, col):
        if in_bounds(row, col):
            return self.grid[row][col]
        return None

    def render(self, style="standard"):
        gap = STYLE_GAP.get(style, STYLE_GAP["standard"])
        lines = ["    " + gap.join(COLUMN_LETTERS)]
        for r in range(ROWS):
            cells = []
            for c in range(COLS):
                piece = self.grid[r][c]
                cells.append(SYMBOLS[piece] if piece else "+")
            lines.append(f"{r:>2}  " + gap.join(cells))
            if r == 4:
                lines.append("    " + "-" * 8 + " 楚河   汉界 " + "-" * 8)
        return "\n".join(lines)


class XiangqiGame:
    """Two-player Xiangqi match. Constructing it does not start or read input."""

    def __init__(self, player1, player2, db_manager, config_manager):
        self.player1 = player1
        self.player2 = player2
        self.db_manager = db_manager
        self.config_manager = config_manager
        self.board = XiangqiBoard()
        self.side_to_move = RED
        self.history = []   # (fr, fc, tr, tc, moved_piece, captured_piece, mover_side)
        self.operation_log = []
        self.game_id = None
        self.start_time = None
        self.winner = None
        self.finished = False
        self.last_undoable = False

    # ----- helpers -------------------------------------------------------

    def _side_of(self, player):
        return RED if player.player_id == self.player1.player_id else BLACK

    def _player_for_side(self, side):
        return self.player1 if side == RED else self.player2

    def _style(self):
        if self.config_manager is None:
            return "standard"
        return self.config_manager.get_board_style()

    def _parse_move(self, text):
        if not isinstance(text, str):
            return None
        match = MOVE_PATTERN.fullmatch(text)
        if match is None:
            return None
        fc = COLUMN_LETTERS.index(match.group(1).upper())
        fr = int(match.group(2))
        tc = COLUMN_LETTERS.index(match.group(3).upper())
        tr = int(match.group(4))
        return (fr, fc), (tr, tc)

    def _is_valid_move(self, from_row, from_col, to_row, to_col):
        grid = self.board.grid
        if not (in_bounds(from_row, from_col) and in_bounds(to_row, to_col)):
            return False
        if grid[from_row][from_col] is None:
            return False
        if not piece_pattern_ok(grid, from_row, from_col, to_row, to_col):
            return False
        return not move_leaves_in_check(grid, from_row, from_col, to_row, to_col)

    def legal_moves(self, side):
        grid = self.board.grid
        result = []
        for move in pseudo_moves(grid, side):
            fr, fc, tr, tc = move
            if not move_leaves_in_check(grid, fr, fc, tr, tc):
                result.append(move)
        return result

    def _apply(self, fr, fc, tr, tc):
        grid = self.board.grid
        piece = grid[fr][fc]
        mover = self.side_to_move
        captured = grid[tr][tc]
        grid[tr][tc] = piece
        grid[fr][fc] = None
        self.history.append((fr, fc, tr, tc, piece, captured, mover))
        self.side_to_move = opposite(mover)
        return captured

    def move_sequence(self):
        return ";".join(
            f"{position_to_text(fr, fc)}-{position_to_text(tr, tc)}"
            for fr, fc, tr, tc, _, _, _ in self.history)

    def _sync_progress(self):
        if self.game_id is not None and not self.finished:
            self.db_manager.save_progress(
                self.game_id, len(self.history), self.move_sequence())

    def _finish(self, winner):
        self.finished = True
        self.winner = winner
        if self.game_id is not None:
            self.db_manager.finish_game(
                self.game_id,
                winner.player_id if winner is not None else None,
                time.time(),
                len(self.history),
                self.move_sequence(),
            )

    # ----- lifecycle -----------------------------------------------------

    def start(self):
        self.start_time = time.time()
        self.game_id = self.db_manager.create_game_record(
            "xiangqi", self.player1.player_id, self.player2.player_id, self.start_time)
        return self.game_id

    def restore(self, game_id, move_sequence, start_time=None):
        """Rebuild an unfinished game from its recorded move sequence."""
        self.game_id = game_id
        self.start_time = start_time
        moves = [m for m in (move_sequence or "").split(";") if m.strip()]
        for text in moves:
            parts = text.strip().split("-")
            if len(parts) != 2:
                raise ValueError("invalid move in record: %r" % (text,))
            parsed = self._parse_move(parts[0] + parts[1])
            if parsed is None:
                raise ValueError("invalid move in record: %r" % (text,))
            (fr, fc), (tr, tc) = parsed
            if not self._is_valid_move(fr, fc, tr, tc):
                raise ValueError("illegal move in record: %r" % (text,))
            mover = self._player_for_side(self.side_to_move)
            self._apply(fr, fc, tr, tc)
            if not self.legal_moves(self.side_to_move):
                self.finished = True
                self.winner = mover
                break
        self.last_undoable = False
        self.operation_log.append("对局已从记录中恢复")

    def make_move(self, text):
        """Process a move such as 'H2 H4'. Returns (success, message)."""
        if self.finished:
            return False, "对局已结束。"
        parsed = self._parse_move(text)
        if parsed is None:
            return False, "走法格式错误，请输入如 H2 H4 或 H2-H4（列A-I，行0-9）。"
        (fr, fc), (tr, tc) = parsed
        grid = self.board.grid
        piece = grid[fr][fc]
        if piece is None:
            return False, "起点没有棋子。"
        if color_of(piece) != self.side_to_move:
            return False, "该棋子不属于当前行棋方。"
        if not self._is_valid_move(fr, fc, tr, tc):
            return False, "该走法不合法（不符合走法规则，或会导致己方将帅被攻击）。"

        mover = self._player_for_side(self.side_to_move)
        captured = self._apply(fr, fc, tr, tc)
        self.last_undoable = True
        src = position_to_text(fr, fc)
        dst = position_to_text(tr, tc)
        message = f"{mover.name} 走子 {src}->{dst}"
        self.operation_log.append(f"第{len(self.history)}手: {message}")
        if captured is not None:
            message += f"，吃掉{SYMBOLS[captured]}"

        opponent = self.side_to_move
        if not self.legal_moves(opponent):
            if in_check(grid, opponent):
                message += " —— 将死！"
            else:
                message += " —— 困毙（无子可动）！"
            self._finish(mover)
            message += f" {mover.name}获胜！"
        else:
            if in_check(grid, opponent):
                message += " 将军！"
            if len(self.history) % SYNC_INTERVAL == 0:
                self._sync_progress()
        return True, message

    def undo(self):
        """Undo only the last move. Returns (success, message)."""
        if self.finished:
            return False, "对局已结束，无法悔棋。"
        if not self.history:
            return False, "没有可以悔的棋。"
        if not self.last_undoable:
            return False, "只能撤销上一手棋。"
        fr, fc, tr, tc, piece, captured, mover = self.history.pop()
        grid = self.board.grid
        grid[fr][fc] = piece
        grid[tr][tc] = captured
        self.side_to_move = mover
        self.last_undoable = False
        player = self._player_for_side(mover)
        self.operation_log.append(
            f"悔棋: 撤销 {player.name} 的走子 {position_to_text(fr, fc)}->{position_to_text(tr, tc)}")
        self._sync_progress()
        return True, f"已撤销 {player.name} 的走子。"

    def forfeit(self, player=None):
        if self.finished:
            return False, "对局已结束。"
        loser = player if player is not None else self._player_for_side(self.side_to_move)
        winner = self._player_for_side(opposite(self._side_of(loser)))
        self.operation_log.append(f"{loser.name} 认输")
        self._finish(winner)
        return True, f"{loser.name} 认输，{winner.name} 获胜。"

    def suggest_tip(self):
        """Minimax (depth 2) tip for the side to move. Not used for AI play."""
        if self.finished:
            return "对局已结束。"
        side = self.side_to_move
        moves = self.legal_moves(side)
        if not moves:
            return "当前无合法走法。"
        grid = self.board.grid
        best_move = None
        best_score = None
        for move in moves:
            captured = _make(grid, move)
            score = minimax(grid, opposite(side), 1)
            _unmake(grid, move, captured)
            better = (best_score is None
                      or (side == RED and score > best_score)
                      or (side == BLACK and score < best_score))
            if better:
                best_move, best_score = move, score
        fr, fc, tr, tc = best_move
        return (f"提示走法: {position_to_text(fr, fc)} {position_to_text(tr, tc)} "
                f"（评估分 {best_score}）")

    # ----- interactive loop ----------------------------------------------

    def _show_board(self):
        print(self.board.render(self._style()))

    def run(self):
        """Interactive battle loop. Returns the winner (or None if saved)."""
        if self.game_id is None and not self.finished:
            self.start()
        print("=== 中国象棋对局 ===")
        print(f"红方: {self.player1.name}    黑方: {self.player2.name}")
        print("命令: undo 悔棋 | forfeit 认输 | tip 提示 | log 操作日志 | save 保存并返回")
        print("走法示例: H2 H4 或 H2-H4 （列A-I，行0-9）")
        while not self.finished:
            self._show_board()
            side_name = "红方" if self.side_to_move == RED else "黑方"
            player = self._player_for_side(self.side_to_move)
            prompt = f"[{player.name}({side_name})] 请输入走法: "
            try:
                text = input(prompt).strip()
            except EOFError:
                print("\n对局已保存，可在“继续对局”中恢复。")
                return None
            command = text.lower()
            if not command:
                continue
            if command in ("save", "quit"):
                self._sync_progress()
                print("对局已保存，可在“继续对局”中恢复。")
                return None
            if command == "log":
                for entry in self.operation_log[-10:]:
                    print("  " + entry)
                continue
            if command == "tip":
                print(self.suggest_tip())
                continue
            if command == "undo":
                _, message = self.undo()
            elif command in ("forfeit", "认输"):
                _, message = self.forfeit()
            else:
                _, message = self.make_move(text)
            print(message)
        self._show_board()
        if self.winner is not None:
            print(f"对局结束，胜者: {self.winner.name}")
        return self.winner
