"""Chinese Chess (xiangqi) battle module."""
import re
import time

ROWS = 10
COLS = 9
COL_LETTERS = "abcdefghi"
SEPARATORS = {"compact": "", "standard": " ", "expanded": "  "}
SAVE_INTERVAL = 5
PALACE_COLS = (3, 4, 5)
RED_PALACE_ROWS = (7, 8, 9)
BLACK_PALACE_ROWS = (0, 1, 2)
RIVER_LAST_BLACK_ROW = 4   # rows 0..4 belong to Black's half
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
PIECE_NAMES = {
    "K": "帅", "A": "仕", "E": "相", "H": "马", "R": "车", "C": "炮", "P": "兵",
    "k": "将", "a": "士", "e": "象", "h": "马", "r": "车", "c": "炮", "p": "卒",
}
PIECE_VALUES = {"K": 1000, "A": 20, "E": 20, "H": 40, "R": 90, "C": 45, "P": 10}
WIN_SCORE = 1000000
INF = 10 ** 9
MOVE_PATTERN = re.compile(r"([a-iA-I])(\d)\s*-?\s*([a-iA-I])(\d)")


class XiangqiBoard:
    """10x9 board. grid[row][col]; row 0 = Black's back rank, row 9 = Red's.
    Uppercase = Red, lowercase = Black, None = empty."""

    def __init__(self, initial=True):
        self.grid = [[None] * COLS for _ in range(ROWS)]
        if initial:
            for r, line in enumerate(INITIAL_LAYOUT):
                for c, ch in enumerate(line):
                    if ch != ".":
                        self.grid[r][c] = ch

    def in_bounds(self, row, col):
        return 0 <= row < ROWS and 0 <= col < COLS

    def get(self, row, col):
        return self.grid[row][col]

    def place_piece(self, row, col, piece):
        """Place a piece code; None clears the cell."""
        self.grid[row][col] = piece

    def find_king(self, red):
        target = "K" if red else "k"
        for r in range(ROWS):
            for c in range(COLS):
                if self.grid[r][c] == target:
                    return (r, c)
        return None

    @staticmethod
    def _symbol(piece):
        return "+" if piece is None else PIECE_NAMES[piece]

    def render(self, style="standard"):
        sep = SEPARATORS.get(style, " ")
        lines = ["   " + sep.join(COL_LETTERS)]
        for r in range(ROWS):
            cells = sep.join(self._symbol(self.grid[r][c]) for c in range(COLS))
            lines.append(f"{r:>2} {cells}")
            if r == RIVER_LAST_BLACK_ROW:
                lines.append("   ~~~~~~~ 楚 河      汉 界 ~~~~~~~")
            elif style == "expanded" and r < ROWS - 1:
                lines.append("")
        return "\n".join(lines)


class XiangqiGame:
    """Interactive xiangqi match. player1 plays Red and moves first."""

    def __init__(self, player1, player2, db_manager, config_manager):
        self.player1 = player1
        self.player2 = player2
        self.db = db_manager
        self.config = config_manager
        self.board = XiangqiBoard()
        self.red_to_move = True
        self.history = []          # move strings such as "b9c7"
        self.operation_log = []
        self.game_id = None
        self.start_time = None
        self.finished = False
        self.winner = None
        self._suspended = False

    # ----- utilities -----
    def log(self, message):
        self.operation_log.append(f"{time.strftime('%H:%M:%S')} {message}")

    def _style(self):
        if self.config is None:
            return "standard"
        return self.config.get_board_style()

    def _player_for(self, red):
        return self.player1 if red else self.player2

    def _current_player(self):
        return self._player_for(self.red_to_move)

    @staticmethod
    def _move_text(fr, fc, tr, tc):
        return f"{COL_LETTERS[fc]}{fr}{COL_LETTERS[tc]}{tr}"

    def _parse_move(self, text):
        if not isinstance(text, str):
            return None
        m = MOVE_PATTERN.fullmatch(text.strip())
        if not m:
            return None
        fc = COL_LETTERS.index(m.group(1).lower())
        fr = int(m.group(2))
        tc = COL_LETTERS.index(m.group(3).lower())
        tr = int(m.group(4))
        return (fr, fc, tr, tc)

    # ----- rule engine -----
    def _pieces_between(self, fr, fc, tr, tc):
        count = 0
        if fr == tr and fc != tc:
            step = 1 if tc > fc else -1
            for c in range(fc + step, tc, step):
                if self.board.get(fr, c) is not None:
                    count += 1
        elif fc == tc and fr != tr:
            step = 1 if tr > fr else -1
            for r in range(fr + step, tr, step):
                if self.board.get(r, fc) is not None:
                    count += 1
        return count

    def _is_pseudo_legal(self, fr, fc, tr, tc):
        """Movement rules only (no check to own king)."""
        b = self.board
        if not (b.in_bounds(fr, fc) and b.in_bounds(tr, tc)):
            return False
        if (fr, fc) == (tr, tc):
            return False
        piece = b.get(fr, fc)
        if piece is None:
            return False
        target = b.get(tr, tc)
        red = piece.isupper()
        if target is not None and target.isupper() == red:
            return False
        dr, dc = tr - fr, tc - fc
        adr, adc = abs(dr), abs(dc)
        kind = piece.upper()
        palace_rows = RED_PALACE_ROWS if red else BLACK_PALACE_ROWS

        if kind == "K":
            # Flying general: kings face each other with nothing between.
            if (target is not None and target.upper() == "K" and fc == tc
                    and self._pieces_between(fr, fc, tr, tc) == 0):
                return True
            return (adr + adc == 1 and tc in PALACE_COLS and tr in palace_rows)
        if kind == "A":
            return adr == 1 and adc == 1 and tc in PALACE_COLS and tr in palace_rows
        if kind == "E":
            if adr != 2 or adc != 2:
                return False
            if (red and tr < 5) or (not red and tr > 4):
                return False
            return b.get(fr + dr // 2, fc + dc // 2) is None
        if kind == "H":
            if adr == 2 and adc == 1:
                leg = (fr + dr // 2, fc)
            elif adr == 1 and adc == 2:
                leg = (fr, fc + dc // 2)
            else:
                return False
            return b.get(*leg) is None
        if kind == "R":
            if fr != tr and fc != tc:
                return False
            return self._pieces_between(fr, fc, tr, tc) == 0
        if kind == "C":
            if fr != tr and fc != tc:
                return False
            between = self._pieces_between(fr, fc, tr, tc)
            return between == 1 if target is not None else between == 0
        if kind == "P":
            forward = -1 if red else 1
            if dr == forward and dc == 0:
                return True
            crossed = fr <= RIVER_LAST_BLACK_ROW if red else fr >= 5
            return crossed and dr == 0 and adc == 1
        return False

    def _kings_face(self):
        rk = self.board.find_king(True)
        bk = self.board.find_king(False)
        if rk is None or bk is None or rk[1] != bk[1]:
            return False
        return self._pieces_between(rk[0], rk[1], bk[0], bk[1]) == 0

    def _is_attacked(self, row, col, by_red):
        for r in range(ROWS):
            for c in range(COLS):
                p = self.board.get(r, c)
                if p is not None and p.isupper() == by_red and \
                        self._is_pseudo_legal(r, c, row, col):
                    return True
        return False

    def _in_check(self, red):
        king = self.board.find_king(red)
        if king is None:
            return False
        return self._is_attacked(king[0], king[1], not red)

    def _is_valid_move(self, from_row, from_col, to_row, to_col):
        """Full legality: movement rules plus no self-check and no facing kings."""
        if not self._is_pseudo_legal(from_row, from_col, to_row, to_col):
            return False
        grid = self.board.grid
        piece = grid[from_row][from_col]
        captured = grid[to_row][to_col]
        red = piece.isupper()
        grid[to_row][to_col] = piece
        grid[from_row][from_col] = None
        try:
            illegal = self._in_check(red) or self._kings_face()
        finally:
            grid[from_row][from_col] = piece
            grid[to_row][to_col] = captured
        return not illegal

    def get_legal_moves(self, red):
        moves = []
        for r in range(ROWS):
            for c in range(COLS):
                p = self.board.get(r, c)
                if p is None or p.isupper() != red:
                    continue
                for tr in range(ROWS):
                    for tc in range(COLS):
                        if self._is_valid_move(r, c, tr, tc):
                            moves.append((r, c, tr, tc))
        return moves

    def _raw_move(self, fr, fc, tr, tc):
        piece = self.board.get(fr, fc)
        captured = self.board.get(tr, tc)
        self.board.place_piece(tr, tc, piece)
        self.board.place_piece(fr, fc, None)
        return piece, captured

    def _raw_undo(self, fr, fc, tr, tc, piece, captured):
        self.board.place_piece(fr, fc, piece)
        self.board.place_piece(tr, tc, captured)

    # ----- evaluation and tips (minimax used only for tips) -----
    def _evaluate(self):
        score = 0
        for row in self.board.grid:
            for p in row:
                if p is not None:
                    value = PIECE_VALUES[p.upper()]
                    score += value if p.isupper() else -value
        return score

    def _minimax(self, depth, red, alpha, beta):
        if depth == 0:
            return self._evaluate()
        moves = self.get_legal_moves(red)
        if not moves:
            return -WIN_SCORE if red else WIN_SCORE
        if red:
            best = -INF
            for fr, fc, tr, tc in moves:
                piece, cap = self._raw_move(fr, fc, tr, tc)
                if cap is not None and cap.upper() == "K":
                    val = WIN_SCORE
                else:
                    val = self._minimax(depth - 1, False, alpha, beta)
                self._raw_undo(fr, fc, tr, tc, piece, cap)
                best = max(best, val)
                alpha = max(alpha, best)
                if beta <= alpha:
                    break
            return best
        best = INF
        for fr, fc, tr, tc in moves:
            piece, cap = self._raw_move(fr, fc, tr, tc)
            if cap is not None and cap.upper() == "K":
                val = -WIN_SCORE
            else:
                val = self._minimax(depth - 1, True, alpha, beta)
            self._raw_undo(fr, fc, tr, tc, piece, cap)
            best = min(best, val)
            beta = min(beta, best)
            if beta <= alpha:
                break
        return best

    def suggest_move(self, depth=2):
        """Return ((fr, fc, tr, tc), score) for the side to move, or (None, 0)."""
        red = self.red_to_move
        moves = self.get_legal_moves(red)
        if not moves:
            return None, 0
        best_move, best_score = None, None
        for fr, fc, tr, tc in moves:
            piece, cap = self._raw_move(fr, fc, tr, tc)
            if cap is not None and cap.upper() == "K":
                score = WIN_SCORE if red else -WIN_SCORE
            else:
                score = self._minimax(depth - 1, not red, -INF, INF)
            self._raw_undo(fr, fc, tr, tc, piece, cap)
            if best_score is None or (red and score > best_score) or \
                    (not red and score < best_score):
                best_move, best_score = (fr, fc, tr, tc), score
        return best_move, best_score

    # ----- state changes -----
    def make_move(self, fr, fc, tr, tc):
        """Apply a legal move for the side to move. Returns True on success."""
        if self.finished:
            return False
        piece = self.board.get(fr, fc)
        if piece is None or piece.isupper() != self.red_to_move:
            return False
        if not self._is_valid_move(fr, fc, tr, tc):
            return False
        mover_red = self.red_to_move
        mover = self._player_for(mover_red)
        _, captured = self._raw_move(fr, fc, tr, tc)
        self.history.append(self._move_text(fr, fc, tr, tc))
        self.red_to_move = not self.red_to_move
        self.log(f"{mover.name} 走子 {self._move_text(fr, fc, tr, tc)}")

        if captured is not None and captured.upper() == "K":
            self._finish(mover)
            return True
        if not self.get_legal_moves(self.red_to_move):
            if self._in_check(self.red_to_move):
                print(f"\n将死！{mover.name} 获胜。")
            else:
                print(f"\n困毙（无子可动）！{mover.name} 获胜。")
            self._finish(mover)
            return True
        if self._in_check(self.red_to_move):
            print("【将军】")
        if len(self.history) % SAVE_INTERVAL == 0:
            self._save_progress()
        return True

    def restore_from_moves(self, moves):
        """Rebuild the position from saved move strings (data recovery)."""
        for text in moves:
            move = self._parse_move(text)
            if move is None:
                return False
            fr, fc, tr, tc = move
            piece = self.board.get(fr, fc)
            if piece is None or piece.isupper() != self.red_to_move:
                return False
            if not self._is_valid_move(fr, fc, tr, tc):
                return False
            self._raw_move(fr, fc, tr, tc)
            self.history.append(self._move_text(fr, fc, tr, tc))
            self.red_to_move = not self.red_to_move
        self.log(f"从存档恢复 {len(moves)} 手")
        return True

    def forfeit(self):
        """Side to move resigns; opponent wins."""
        loser = self._current_player()
        winner = self._player_for(not self.red_to_move)
        self.log(f"{loser.name} 认输")
        print(f"\n{loser.name} 认输，{winner.name} 获胜。")
        self._finish(winner)

    def _finish(self, winner):
        self.finished = True
        self.winner = winner
        if self.game_id is not None:
            self.db.finish_game(
                self.game_id,
                winner.player_id if winner is not None else None,
                int(time.time()),
                len(self.history),
                list(self.history),
            )

    def _save_progress(self):
        if self.game_id is not None:
            self.db.save_progress(self.game_id, list(self.history), len(self.history))

    # ----- interaction -----
    def _show_status(self):
        print()
        print(self.board.render(self._style()))
        side = "红方" if self.red_to_move else "黑方"
        print(f"第 {len(self.history) + 1} 手 | 轮到 {side}: {self._current_player().name}")

    def _show_tip(self):
        move, score = self.suggest_move(depth=2)
        if move is None:
            print("没有可行走法。")
            return
        fr, fc, tr, tc = move
        print(f"提示：建议走 {self._move_text(fr, fc, tr, tc)} "
              f"(评估分 {score}，正值表示红方优势)")

    def handle_command(self, raw):
        text = (raw or "").strip()
        lower = text.lower()
        if not text:
            print("输入不能为空，请输入走法（如 b9c7）或命令。")
            return
        if lower in ("quit", "exit", "q", "暂停"):
            self._suspended = True
            return
        if lower in ("resign", "认输"):
            self.forfeit()
            return
        if lower in ("tip", "提示"):
            self._show_tip()
            return
        move = self._parse_move(text)
        if move is None:
            print("走法格式错误，请输入类似 b9c7 的格式（列 a-i，行 0-9）。")
            return
        if not self.make_move(*move):
            print("非法走法：请检查棋子颜色、走子规则及是否会导致己方被将军。")

    def play(self, resume=False):
        """Run the interactive battle loop. Returns 'finished' or 'suspended'."""
        if self.game_id is None:
            self.start_time = int(time.time())
            self.game_id = self.db.create_game_record(
                "xiangqi", self.player1.player_id, self.player2.player_id, self.start_time
            )
            self.log("开始对局")
        self._suspended = False
        try:
            while not self.finished and not self._suspended:
                self._show_status()
                raw = input(f"[{self._current_player().name}] 请输入走法(如 b9c7)，"
                            f"或 tip/resign/quit: ")
                self.handle_command(raw)
        except (EOFError, KeyboardInterrupt):
            self._suspended = True
            print()
        if self.finished:
            print(self.board.render(self._style()))
            return "finished"
        self._save_progress()
        print("对局已暂存，可通过【继续对局】恢复。")
        return "suspended"
