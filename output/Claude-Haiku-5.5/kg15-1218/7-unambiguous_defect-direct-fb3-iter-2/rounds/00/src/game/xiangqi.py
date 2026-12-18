"""Chinese chess (Xiangqi) battle module."""

import time

ROWS = 10
COLS = 9
FILE_LABELS = "abcdefghi"
INF = float("inf")
MATE_SCORE = 100000
PIECE_VALUES = {"K": 10000, "A": 200, "E": 200, "H": 400, "R": 900, "C": 450, "P": 100}
SAVE_INTERVAL = 5
TIP_MIN_MOVES = 10
TIP_DEPTH = 2
OPERATION_LOG_PATH = "battle_operations.log"
STYLE_SPACING = {"compact": 1, "standard": 2, "expanded": 3}

HELP_TEXT = (
    "走法格式: 起点+终点，如 b2 b4 或 b2b4 （列a-i，行0-9，红方底线为0）\n"
    "命令: tip=提示(已走至少10步后可用)  resign=认输  save=保存并返回菜单  help=帮助"
)


def is_red(piece):
    return piece is not None and piece.isupper()


def is_black(piece):
    return piece is not None and piece.islower()


def in_palace(red, row, col):
    if not (3 <= col <= 5):
        return False
    if red:
        return 7 <= row <= 9
    return 0 <= row <= 2


def parse_xiangqi_position(text):
    """Parse e.g. 'b2' into 0-based (row, col). rank digit 0 = Red back rank (row 9)."""
    if not isinstance(text, str):
        return None
    s = text.strip().lower()
    if len(s) != 2:
        return None
    file_char, rank_char = s[0], s[1]
    if file_char not in FILE_LABELS or not rank_char.isdecimal():
        return None
    rank = int(rank_char)
    if rank > 9:
        return None
    return 9 - rank, FILE_LABELS.index(file_char)


def format_xiangqi_position(row, col):
    return f"{FILE_LABELS[col]}{9 - row}"


def parse_xiangqi_move(text):
    if not isinstance(text, str):
        return None
    s = text.strip().lower().replace("-", "").replace(">", "").replace(" ", "")
    if len(s) != 4:
        return None
    start = parse_xiangqi_position(s[:2])
    end = parse_xiangqi_position(s[2:])
    if start is None or end is None:
        return None
    return start[0], start[1], end[0], end[1]


def format_xiangqi_move(fr, fc, tr, tc):
    return format_xiangqi_position(fr, fc) + format_xiangqi_position(tr, tc)


class XiangqiBoard:
    def __init__(self):
        self.grid = [[None] * COLS for _ in range(ROWS)]
        self.setup_initial_position()

    def setup_initial_position(self):
        back = ["R", "H", "E", "A", "K", "A", "E", "H", "R"]
        for c, piece in enumerate(back):
            self.grid[9][c] = piece
            self.grid[0][c] = piece.lower()
        self.grid[7][1] = self.grid[7][7] = "C"
        self.grid[2][1] = self.grid[2][7] = "c"
        for c in (0, 2, 4, 6, 8):
            self.grid[6][c] = "P"
            self.grid[3][c] = "p"

    def in_bounds(self, row, col):
        return 0 <= row < ROWS and 0 <= col < COLS

    def place_piece(self, row, col, piece):
        """Place a piece; piece None clears the cell."""
        self.grid[row][col] = piece

    def get_piece(self, row, col):
        if not self.in_bounds(row, col):
            return None
        return self.grid[row][col]

    def render(self, style="standard"):
        spacing = STYLE_SPACING.get(style, 2)
        lines = ["    " + "".join(f.ljust(spacing) for f in FILE_LABELS)]
        for r in range(ROWS):
            cells = "".join((piece or "+").ljust(spacing) for piece in self.grid[r])
            lines.append(f"{9 - r:>2}  " + cells.rstrip())
            if r == 4:
                lines.append("    ~~~~~~~~  楚 河      汉 界  ~~~~~~~~")
        return "\n".join(lines)


class XiangqiGame:
    """A xiangqi match. Red (player1) moves first."""

    PIECE_NAMES = {"K": "帅", "A": "仕", "E": "相", "H": "马", "R": "车", "C": "炮", "P": "兵"}

    def __init__(self, player1, player2, db_manager, config_manager):
        self.player1 = player1
        self.player2 = player2
        self.db = db_manager
        self.config = config_manager
        self.board = XiangqiBoard()
        self.red_to_move = True
        self.moves = []  # list of (fr, fc, tr, tc)
        self.game_id = None
        self.start_time = None
        self.winner = None
        self.finished = False
        self.operation_log = []

    # ------------------------------------------------------------------
    # helpers
    # ------------------------------------------------------------------
    def _style(self):
        if self.config is None:
            return "standard"
        return self.config.get_board_style()

    def current_player(self):
        return self.player1 if self.red_to_move else self.player2

    def _opponent_of(self, player):
        return self.player2 if player is self.player1 else self.player1

    def _count_between(self, fr, fc, tr, tc):
        grid = self.board.grid
        count = 0
        if fr == tr:
            for c in range(min(fc, tc) + 1, max(fc, tc)):
                if grid[fr][c] is not None:
                    count += 1
        elif fc == tc:
            for r in range(min(fr, tr) + 1, max(fr, tr)):
                if grid[r][fc] is not None:
                    count += 1
        return count

    def _can_reach(self, fr, fc, tr, tc):
        """Movement rules only (no check for leaving own king in check)."""
        if not (self.board.in_bounds(fr, fc) and self.board.in_bounds(tr, tc)):
            return False
        if fr == tr and fc == tc:
            return False
        grid = self.board.grid
        piece = grid[fr][fc]
        if piece is None:
            return False
        target = grid[tr][tc]
        red = piece.isupper()
        if target is not None and target.isupper() == red:
            return False
        dr, dc = tr - fr, tc - fc
        adr, adc = abs(dr), abs(dc)
        kind = piece.upper()

        if kind == "K":
            return in_palace(red, tr, tc) and adr + adc == 1
        if kind == "A":
            return in_palace(red, tr, tc) and adr == 1 and adc == 1
        if kind == "E":
            if (red and tr < 5) or (not red and tr > 4):
                return False  # elephants may not cross the river
            if adr == 2 and adc == 2:
                return grid[fr + dr // 2][fc + dc // 2] is None  # blocked eye
            return False
        if kind == "H":
            if adr == 2 and adc == 1:
                leg = (fr + dr // 2, fc)
            elif adr == 1 and adc == 2:
                leg = (fr, fc + dc // 2)
            else:
                return False
            return grid[leg[0]][leg[1]] is None
        if kind == "R":
            if fr != tr and fc != tc:
                return False
            return self._count_between(fr, fc, tr, tc) == 0
        if kind == "C":
            if fr != tr and fc != tc:
                return False
            between = self._count_between(fr, fc, tr, tc)
            if target is None:
                return between == 0
            return between == 1
        if kind == "P":
            forward = -1 if red else 1
            if dr == forward and dc == 0:
                return True
            crossed = fr <= 4 if red else fr >= 5
            return crossed and dr == 0 and adc == 1
        return False

    def _find_king(self, red):
        target = "K" if red else "k"
        for r in range(ROWS):
            for c in range(COLS):
                if self.board.grid[r][c] == target:
                    return r, c
        return None

    def _kings_face(self):
        red_king = self._find_king(True)
        black_king = self._find_king(False)
        if red_king is None or black_king is None:
            return False
        if red_king[1] != black_king[1]:
            return False
        return self._count_between(red_king[0], red_king[1],
                                   black_king[0], black_king[1]) == 0

    def _in_check(self, red):
        king = self._find_king(red)
        if king is None:
            return True
        if self._kings_face():
            return True
        kr, kc = king
        grid = self.board.grid
        for r in range(ROWS):
            for c in range(COLS):
                piece = grid[r][c]
                if piece is not None and is_red(piece) != red:
                    if self._can_reach(r, c, kr, kc):
                        return True
        return False

    def _apply(self, fr, fc, tr, tc):
        grid = self.board.grid
        captured = grid[tr][tc]
        grid[tr][tc] = grid[fr][fc]
        grid[fr][fc] = None
        return captured

    def _revert(self, fr, fc, tr, tc, captured):
        grid = self.board.grid
        grid[fr][fc] = grid[tr][tc]
        grid[tr][tc] = captured

    def _safe_after(self, fr, fc, tr, tc, red):
        captured = self._apply(fr, fc, tr, tc)
        safe = not self._in_check(red)
        self._revert(fr, fc, tr, tc, captured)
        return safe

    def _legal_moves_for(self, red):
        moves = []
        grid = self.board.grid
        for fr in range(ROWS):
            for fc in range(COLS):
                piece = grid[fr][fc]
                if piece is None or is_red(piece) != red:
                    continue
                for tr in range(ROWS):
                    for tc in range(COLS):
                        if self._can_reach(fr, fc, tr, tc) and \
                                self._safe_after(fr, fc, tr, tc, red):
                            moves.append((fr, fc, tr, tc))
        return moves

    def _is_valid_move(self, from_row, from_col, to_row, to_col):
        if self.finished:
            return False
        if not (self.board.in_bounds(from_row, from_col) and
                self.board.in_bounds(to_row, to_col)):
            return False
        piece = self.board.grid[from_row][from_col]
        if piece is None or is_red(piece) != self.red_to_move:
            return False
        if not self._can_reach(from_row, from_col, to_row, to_col):
            return False
        return self._safe_after(from_row, from_col, to_row, to_col, self.red_to_move)

    def make_move(self, from_row, from_col, to_row, to_col):
        if not self._is_valid_move(from_row, from_col, to_row, to_col):
            return False
        self._apply(from_row, from_col, to_row, to_col)
        self.moves.append((from_row, from_col, to_row, to_col))
        self.red_to_move = not self.red_to_move
        return True

    def replay(self, tokens):
        for token in tokens:
            move = parse_xiangqi_move(token)
            if move is None or not self.make_move(*move):
                raise ValueError(f"invalid saved move: {token}")

    def _evaluate(self):
        """Material score from Red's perspective."""
        score = 0
        for row in self.board.grid:
            for piece in row:
                if piece is None:
                    continue
                value = PIECE_VALUES[piece.upper()]
                score += value if is_red(piece) else -value
        return score

    def _minimax(self, depth, alpha, beta, red_turn):
        if depth == 0:
            return self._evaluate()
        moves = self._legal_moves_for(red_turn)
        if not moves:
            return -MATE_SCORE if red_turn else MATE_SCORE
        if red_turn:
            best = -INF
            for move in moves:
                captured = self._apply(*move)
                value = self._minimax(depth - 1, alpha, beta, False)
                self._revert(*move, captured)
                best = max(best, value)
                alpha = max(alpha, best)
                if beta <= alpha:
                    break
            return best
        best = INF
        for move in moves:
            captured = self._apply(*move)
            value = self._minimax(depth - 1, alpha, beta, True)
            self._revert(*move, captured)
            best = min(best, value)
            beta = min(beta, best)
            if beta <= alpha:
                break
        return best

    def suggest_move(self, depth=TIP_DEPTH):
        """Minimax-based tip for the side to move. Returns (move, score) or None."""
        red = self.red_to_move
        moves = self._legal_moves_for(red)
        if not moves:
            return None
        best_move = None
        best_score = -INF if red else INF
        for move in moves:
            captured = self._apply(*move)
            score = self._minimax(depth - 1, -INF, INF, not red)
            self._revert(*move, captured)
            if (red and score > best_score) or (not red and score < best_score):
                best_move, best_score = move, score
        return best_move, best_score

    # ------------------------------------------------------------------
    # persistence & outcome
    # ------------------------------------------------------------------
    def move_sequence_text(self):
        return " ".join(format_xiangqi_move(*m) for m in self.moves)

    def _ensure_record(self):
        if self.game_id is None:
            self.start_time = int(time.time())
            self.game_id = self.db.create_game_record(
                "xiangqi", self.player1.player_id, self.player2.player_id, self.start_time
            )

    def _save_progress(self):
        if self.game_id is not None:
            self.db.update_game_progress(self.game_id, len(self.moves),
                                         self.move_sequence_text())

    def _log(self, message):
        stamp = time.strftime("%Y-%m-%d %H:%M:%S")
        entry = f"[{stamp}] xiangqi game={self.game_id} {message}"
        self.operation_log.append(entry)
        try:
            with open(OPERATION_LOG_PATH, "a", encoding="utf-8") as handle:
                handle.write(entry + "\n")
        except OSError:
            pass

    def _finish(self, winner, note=""):
        if self.finished:
            return
        self._ensure_record()
        self.winner = winner
        self.finished = True
        self.db.finish_game(self.game_id, winner.player_id, int(time.time()),
                            len(self.moves), self.move_sequence_text(), note)
        self._log(f"finished winner={winner.name} note={note}")

    def _suspend(self):
        self._ensure_record()
        self._save_progress()
        self._log("suspended")

    def _outcome_after_move(self):
        """If the side to move has no legal moves, the mover wins (checkmate or stalemate)."""
        side_red = self.red_to_move
        if self._legal_moves_for(side_red):
            return None
        mover = self._opponent_of(self.current_player())
        reason = "checkmate" if self._in_check(side_red) else "stalemate"
        return mover, reason

    # ------------------------------------------------------------------
    # interaction loop
    # ------------------------------------------------------------------
    def play(self):
        """Run the interactive match. Returns the winner Player, or None."""
        self._ensure_record()
        self._log("battle started or resumed")
        print(f"\n=== 中国象棋 Xiangqi ===  红方(大写): {self.player1.name}"
              f"   黑方(小写): {self.player2.name}")
        print(HELP_TEXT)
        try:
            while not self.finished:
                print(self.board.render(self._style()))
                mover = self.current_player()
                side = "红方" if self.red_to_move else "黑方"
                if self._in_check(self.red_to_move):
                    print("当前处于被将军状态！")
                print(f"轮到 {mover.name} 执{side}  已走 {len(self.moves)} 步")
                text = input("请输入走法或命令: ").strip()
                command = text.lower()

                if command in ("save", "exit", "保存"):
                    self._suspend()
                    print("对局已保存，可通过「继续对局」恢复。")
                    return None
                if command in ("help", "?"):
                    print(HELP_TEXT)
                    continue
                if command in ("resign", "forfeit", "认输"):
                    self._finish(self._opponent_of(mover), "resign")
                    print(f"{mover.name} 认输，{self.winner.name} 获胜！")
                    break
                if command in ("tip", "提示"):
                    if len(self.moves) < TIP_MIN_MOVES:
                        print("提示功能需在对局至少走过10步之后使用（最后10步阶段）。")
                    else:
                        result = self.suggest_move()
                        if result is None:
                            print("当前无合法走法。")
                        else:
                            move, score = result
                            print(f"建议走法: {format_xiangqi_move(*move)} "
                                  f"(minimax评估 {score:+.0f}, 红方视角)")
                    continue

                move = parse_xiangqi_move(text)
                if move is None:
                    print("走法格式错误，请输入如 b2 b4 的起点与终点。")
                    continue
                if not self._is_valid_move(*move):
                    print("非法走法：棋子规则不允许、或会导致己方被将军/王见面。")
                    continue

                self._ensure_record()
                self.make_move(*move)
                self._log(f"move {format_xiangqi_move(*move)} by {mover.name}")

                outcome = self._outcome_after_move()
                if outcome is not None:
                    winner, reason = outcome
                    self._finish(winner, reason)
                    self._show_final()
                    label = "将死" if reason == "checkmate" else "困毙"
                    print(f"{label}！{winner.name} 获胜！")
                    break

                if len(self.moves) % SAVE_INTERVAL == 0:
                    self._save_progress()
                if self._in_check(self.red_to_move):
                    print("将军！")
        except (EOFError, KeyboardInterrupt):
            print("\n检测到异常退出，对局已自动保存。")
            self._suspend()
        return self.winner

    def _show_final(self):
        print(self.board.render(self._style()))
