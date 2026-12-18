"""Chinese Chess (Xiangqi) battle module."""

import re

from game.recorder import BattleRecorder

ROWS = 10
COLS = 9
RED = "red"
BLACK = "black"
COLUMN_LETTERS = "abcdefghi"
PIECE_NAMES = {
    "K": "帅", "A": "仕", "E": "相", "H": "马", "R": "车", "C": "炮", "P": "兵",
    "k": "将", "a": "士", "e": "象", "h": "马", "r": "车", "c": "炮", "p": "卒",
}
PIECE_VALUES = {"K": 10000, "A": 20, "E": 20, "H": 40, "R": 90, "C": 45, "P": 10}
MATE_SCORE = 100000
NO_CAPTURE_LIMIT = 120          # half-moves without capture before a draw
MOVE_PATTERN = re.compile(r"^\s*([a-iA-I])\s*([0-9])\s*[-\s]?\s*([a-iA-I])\s*([0-9])\s*$")


def in_board(row, col):
    return 0 <= row < ROWS and 0 <= col < COLS


def piece_color(piece):
    return RED if piece.isupper() else BLACK


def opposite(color):
    return BLACK if color == RED else RED


def in_palace(color, row, col):
    if not (3 <= col <= 5):
        return False
    if color == RED:
        return 7 <= row <= 9
    return 0 <= row <= 2


def crossed_river(color, row):
    return row <= 4 if color == RED else row >= 5


def count_between(grid, fr, fc, tr, tc):
    count = 0
    if fr == tr and fc != tc:
        step = 1 if tc > fc else -1
        for c in range(fc + step, tc, step):
            if grid[fr][c] is not None:
                count += 1
    elif fc == tc and fr != tr:
        step = 1 if tr > fr else -1
        for r in range(fr + step, tr, step):
            if grid[r][fc] is not None:
                count += 1
    return count


def pattern_ok(grid, fr, fc, tr, tc):
    """Movement-rule check for the piece at (fr, fc) ignoring self-check."""
    if not (in_board(fr, fc) and in_board(tr, tc)) or (fr == tr and fc == tc):
        return False
    piece = grid[fr][fc]
    if piece is None:
        return False
    color = piece_color(piece)
    target = grid[tr][tc]
    if target is not None and piece_color(target) == color:
        return False
    dr, dc = tr - fr, tc - fc
    adr, adc = abs(dr), abs(dc)
    kind = piece.upper()
    if kind == "K":
        return adr + adc == 1 and in_palace(color, tr, tc)
    if kind == "A":
        return adr == 1 and adc == 1 and in_palace(color, tr, tc)
    if kind == "E":
        if adr != 2 or adc != 2:
            return False
        if (color == RED and tr < 5) or (color == BLACK and tr > 4):
            return False
        return grid[fr + dr // 2][fc + dc // 2] is None
    if kind == "H":
        if (adr, adc) == (2, 1):
            leg = (fr + dr // 2, fc)
        elif (adr, adc) == (1, 2):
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


def find_piece(grid, symbol):
    for r in range(ROWS):
        for c in range(COLS):
            if grid[r][c] == symbol:
                return (r, c)
    return None


def kings_face(grid):
    red_king = find_piece(grid, "K")
    black_king = find_piece(grid, "k")
    if red_king is None or black_king is None:
        return False
    if red_king[1] != black_king[1]:
        return False
    return count_between(grid, red_king[0], red_king[1], black_king[0], black_king[1]) == 0


def in_check(grid, color):
    king = find_piece(grid, "K" if color == RED else "k")
    if king is None:
        return False
    tr, tc = king
    for r in range(ROWS):
        for c in range(COLS):
            piece = grid[r][c]
            if piece is not None and piece_color(piece) == opposite(color):
                if pattern_ok(grid, r, c, tr, tc):
                    return True
    return False


def move_is_legal(grid, fr, fc, tr, tc):
    if not (in_board(fr, fc) and in_board(tr, tc)):
        return False
    piece = grid[fr][fc]
    if piece is None:
        return False
    if not pattern_ok(grid, fr, fc, tr, tc):
        return False
    new_grid = [row[:] for row in grid]
    new_grid[tr][tc] = piece
    new_grid[fr][fc] = None
    if kings_face(new_grid):
        return False
    return not in_check(new_grid, piece_color(piece))


def generate_moves(grid, color, captures_only=False):
    moves = []
    for fr in range(ROWS):
        for fc in range(COLS):
            piece = grid[fr][fc]
            if piece is None or piece_color(piece) != color:
                continue
            for tr in range(ROWS):
                for tc in range(COLS):
                    if captures_only:
                        target = grid[tr][tc]
                        if target is None or piece_color(target) == color:
                            continue
                    if move_is_legal(grid, fr, fc, tr, tc):
                        moves.append((fr, fc, tr, tc))
    return moves


def evaluate(grid, root_color):
    """Material evaluation from root_color's perspective."""
    score = 0
    for r in range(ROWS):
        for c in range(COLS):
            piece = grid[r][c]
            if piece is None:
                continue
            color = piece_color(piece)
            value = PIECE_VALUES[piece.upper()]
            if piece.upper() == "P" and crossed_river(color, r):
                value += 10
            score += value if color == root_color else -value
    return score


class XiangqiBoard:
    def __init__(self):
        self.grid = [[None] * COLS for _ in range(ROWS)]
        self.setup_initial_layout()

    def setup_initial_layout(self):
        self.grid = [[None] * COLS for _ in range(ROWS)]
        back_rank = "RHEAKAEHR"
        for col, symbol in enumerate(back_rank):
            self.grid[9][col] = symbol
            self.grid[0][col] = symbol.lower()
        for col in (1, 7):
            self.grid[7][col] = "C"
            self.grid[2][col] = "c"
        for col in (0, 2, 4, 6, 8):
            self.grid[6][col] = "P"
            self.grid[3][col] = "p"

    def place_piece(self, row, col, piece):
        if piece is not None and piece not in PIECE_NAMES:
            raise ValueError(f"invalid xiangqi piece: {piece!r}")
        self.grid[row][col] = piece

    def get_piece(self, row, col):
        return self.grid[row][col]

    def render(self, style="standard"):
        separator = "  " if style == "expanded" else " "
        lines = []
        if style != "compact":
            lines.append("   " + separator.join(COLUMN_LETTERS))
        for row in range(ROWS):
            cells = []
            for col in range(COLS):
                piece = self.grid[row][col]
                if piece is None:
                    cells.append("+")
                elif style == "compact":
                    cells.append(piece)
                else:
                    cells.append(PIECE_NAMES[piece])
            lines.append(f"{9 - row:>2} " + separator.join(cells))
            if row == 4:
                lines.append("   " + "    楚 河" + "          汉 界")
        return "\n".join(lines)


class XiangqiGame:
    GAME_TYPE = "xiangqi"

    def __init__(self, player1, player2, db_manager, config_manager):
        self.player1 = player1          # plays Red (moves first)
        self.player2 = player2          # plays Black
        self.db_manager = db_manager
        self.config_manager = config_manager
        self.board = XiangqiBoard()
        self.current_color = RED
        self.players = {RED: player1, BLACK: player2}
        self.history = []               # (fr, fc, tr, tc, moved, captured, prev_no_capture)
        self.no_capture_count = 0
        self.recorder = None
        self.finished = False
        self.winner = None
        self.result_type = None
        self._undo_available = False

    # ----- helpers -----
    def _style(self):
        if self.config_manager is None:
            return "standard"
        return self.config_manager.get_board_style()

    def _parse_move(self, text):
        if not isinstance(text, str):
            return None
        match = MOVE_PATTERN.match(text)
        if not match:
            return None
        fc = COLUMN_LETTERS.index(match.group(1).lower())
        fr = 9 - int(match.group(2))
        tc = COLUMN_LETTERS.index(match.group(3).lower())
        tr = 9 - int(match.group(4))
        return (fr, fc, tr, tc)

    def _format_move(self, fr, fc, tr, tc):
        return f"{COLUMN_LETTERS[fc]}{9 - fr}-{COLUMN_LETTERS[tc]}{9 - tr}"

    def _is_valid_move(self, from_row, from_col, to_row, to_col):
        return move_is_legal(self.board.grid, from_row, from_col, to_row, to_col)

    def _apply(self, fr, fc, tr, tc):
        grid = self.board.grid
        moved = grid[fr][fc]
        captured = grid[tr][tc]
        self.history.append((fr, fc, tr, tc, moved, captured, self.no_capture_count))
        grid[tr][tc] = moved
        grid[fr][fc] = None
        self.no_capture_count = 0 if captured is not None else self.no_capture_count + 1
        self.current_color = opposite(piece_color(moved))

    def _after_move(self):
        grid = self.board.grid
        mover_next = self.current_color
        if not generate_moves(grid, mover_next):
            # No legal move: checkmate or stalemate, both lose for the side to move.
            result = "checkmate" if in_check(grid, mover_next) else "stalemate"
            self._finish(opposite(mover_next), result)
        elif self.no_capture_count >= NO_CAPTURE_LIMIT:
            self._finish(None, "draw")

    def _finish(self, winner_color, result_type):
        self.finished = True
        self.winner = self.players[winner_color] if winner_color else None
        self.result_type = result_type
        if self.recorder is not None:
            winner_id = self.winner.player_id if self.winner else None
            self.recorder.finish(winner_id, result_type)

    # ----- public operations -----
    def begin_recording(self, start_time=None):
        self.recorder = BattleRecorder(self.db_manager, self.GAME_TYPE,
                                       self.player1.player_id, self.player2.player_id)
        self.recorder.start(start_time)

    def place_move(self, from_row, from_col, to_row, to_col):
        if self.finished:
            return False
        if not in_board(from_row, from_col):
            return False
        piece = self.board.grid[from_row][from_col]
        if piece is None or piece_color(piece) != self.current_color:
            return False
        if not self._is_valid_move(from_row, from_col, to_row, to_col):
            return False
        text = self._format_move(from_row, from_col, to_row, to_col)
        self._apply(from_row, from_col, to_row, to_col)
        if self.recorder is not None:
            self.recorder.record_move(text)
        self._undo_available = True
        self._after_move()
        return True

    def apply_move_text(self, text):
        parsed = self._parse_move(text)
        if parsed is None:
            return False
        return self.place_move(*parsed)

    def undo(self):
        """Only the last move may be undone."""
        if self.finished or not self._undo_available or not self.history:
            return False
        fr, fc, tr, tc, moved, captured, prev_count = self.history.pop()
        grid = self.board.grid
        grid[fr][fc] = moved
        grid[tr][tc] = captured
        self.no_capture_count = prev_count
        self.current_color = piece_color(moved)
        self._undo_available = False
        if self.recorder is not None:
            undone = self.recorder.remove_last_move()
            self.recorder.log("悔棋", str(undone))
        return True

    def forfeit(self):
        if self.finished:
            return False
        if self.recorder is not None:
            self.recorder.log("认输", self.players[self.current_color].name)
        self._finish(opposite(self.current_color), "forfeit")
        return True

    def is_in_check(self):
        return in_check(self.board.grid, self.current_color)

    def get_tip(self):
        """Minimax (depth 2, captures-only replies) tip for the side to move.
        Returns (move_text, score) or None when no legal move exists."""
        grid = self.board.grid
        root = self.current_color
        best_move = None
        best_score = None
        for fr, fc, tr, tc in generate_moves(grid, root):
            score = self._minimax_score((fr, fc, tr, tc), root)
            if best_score is None or score > best_score:
                best_score = score
                best_move = (fr, fc, tr, tc)
        if best_move is None:
            return None
        return self._format_move(*best_move), best_score

    def _minimax_score(self, move, root):
        fr, fc, tr, tc = move
        grid = [row[:] for row in self.board.grid]
        grid[tr][tc] = grid[fr][fc]
        grid[fr][fc] = None
        opponent = opposite(root)
        replies = generate_moves(grid, opponent, captures_only=True)
        if not replies:
            if not generate_moves(grid, opponent):
                return MATE_SCORE
            return evaluate(grid, root)
        worst = None
        for rfr, rfc, rtr, rtc in replies:
            child = [row[:] for row in grid]
            child[rtr][rtc] = child[rfr][rfc]
            child[rfr][rfc] = None
            score = evaluate(child, root)
            if worst is None or score < worst:
                worst = score
        return worst

    def load(self, move_texts, game_id):
        """Replay a stored battle and attach a recorder to the existing game record."""
        for text in move_texts:
            parsed = self._parse_move(text)
            if parsed is None or not self._is_valid_move(*parsed):
                raise ValueError(f"invalid stored move: {text}")
            fr, fc, _, _ = parsed
            if piece_color(self.board.grid[fr][fc]) != self.current_color:
                raise ValueError(f"stored move out of turn: {text}")
            self._apply(*parsed)
            self._after_move()
            if self.finished:
                raise ValueError("stored battle already finished")
        self._undo_available = False
        self.recorder = BattleRecorder(self.db_manager, self.GAME_TYPE,
                                       self.player1.player_id, self.player2.player_id)
        self.recorder.attach(game_id, move_texts)

    def suspend(self):
        if self.recorder is not None and not self.finished:
            self.recorder.suspend()

    def show(self):
        print(self.board.render(self._style()))

    def _result_message(self):
        if self.result_type == "draw":
            return "长时间无吃子，判和。"
        if self.result_type == "forfeit":
            return f"对方认输，{self.winner.name} 获胜！"
        if self.result_type == "checkmate":
            return f"将死！{self.winner.name} 获胜！"
        return f"困毙（无子可动即判负）！{self.winner.name} 获胜！"

    def run(self):
        """Interactive loop. Returns 'finished' or 'suspended'."""
        if self.recorder is None:
            self.begin_recording()
        print(f"\n===== 中国象棋对局 =====  红方: {self.player1.name}  vs  黑方: {self.player2.name}")
        print("走法示例 b2-e2；u=悔棋  h=提示  f=认输  s=暂存退出")
        while not self.finished:
            self.show()
            side = "红方" if self.current_color == RED else "黑方"
            print(f"轮到 {side} {self.players[self.current_color].name} 走棋")
            if self.is_in_check():
                print("将军！")
            raw = input("> ").strip()
            lower = raw.lower()
            if lower in ("s", "save"):
                self.suspend()
                print("对局已暂存，可在【继续对局】中恢复。")
                return "suspended"
            if lower in ("u", "undo"):
                if self.undo():
                    print("已悔棋。")
                else:
                    print("无法悔棋：只允许撤销上一步。")
                continue
            if lower in ("h", "tip"):
                tip = self.get_tip()
                if tip is None:
                    print("没有可用的提示走法。")
                else:
                    print(f"提示：建议走法 {tip[0]}（minimax 评估 {tip[1]:+d}）")
                continue
            if lower in ("f", "forfeit"):
                confirm = input("确认认输？(y/n): ").strip().lower()
                if confirm == "y":
                    self.forfeit()
                continue
            parsed = self._parse_move(raw)
            if parsed is None:
                print("走法格式错误，示例: b2-e2")
                continue
            if not self.place_move(*parsed):
                print("非法走法：不是你的棋子或不符合该棋子走法/规则。")
        self.show()
        print(self._result_message())
        return "finished"
