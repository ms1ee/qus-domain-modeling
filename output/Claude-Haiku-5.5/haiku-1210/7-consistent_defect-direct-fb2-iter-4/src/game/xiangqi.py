"""Chinese Chess (Xiangqi) battle module: board, move rules and play loop.

Coordinates: columns are letters a-i (left to right), rows are digits 0-9
(row 0 is Black's back rank at the top, row 9 is Red's back rank at the bottom).
Uppercase piece codes are Red, lowercase are Black.
"""

import re

ROWS = 10
COLS = 9
PIECE_CODES = "KAEHRCP"
INITIAL_LAYOUT = (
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
)
RED_NAMES = {"K": "帅", "A": "仕", "E": "相", "H": "马", "R": "车", "C": "炮", "P": "兵"}
BLACK_NAMES = {"K": "将", "A": "士", "E": "象", "H": "马", "R": "车", "C": "炮", "P": "卒"}
PIECE_VALUES = {"K": 0, "A": 20, "E": 20, "H": 40, "R": 90, "C": 45, "P": 10}
SOLDIER_RIVER_BONUS = 15
WIN_SCORE = 100000
DEFAULT_SEARCH_DEPTH = 2
RECENT_MOVE_WINDOW = 10
FLUSH_INTERVAL = 5
UNDO_COMMANDS = ("undo", "悔棋")
FORFEIT_COMMANDS = ("forfeit", "认输")
PAUSE_COMMANDS = ("quit", "exit", "pause", "暂停")
TIP_COMMANDS = ("tip", "提示")
REVIEW_COMMANDS = ("review", "回顾")
HELP_COMMANDS = ("help", "?", "帮助")
SPACING = {"compact": "", "standard": " ", "expanded": "   "}
_POSITION_RE = re.compile(r"^\s*([a-iA-I])(\d)\s*$")
_MOVE_RE = re.compile(r"^\s*([a-iA-I])(\d)\s*[-\s]?\s*([a-iA-I])(\d)\s*$")


def normalize_piece(piece):
    """Accept None or a single valid piece code (uppercase Red, lowercase Black)."""
    if piece is None:
        return None
    if not isinstance(piece, str):
        raise ValueError(f"invalid piece: {piece!r}")
    text = piece.strip()
    if text == "":
        return None
    if len(text) == 1 and text.upper() in PIECE_CODES:
        return text
    raise ValueError(f"invalid piece: {piece!r}")


def _name_of(piece):
    names = RED_NAMES if piece.isupper() else BLACK_NAMES
    return names[piece.upper()]


class XiangqiBoard:
    """10x9 board. grid[row][col] is None or a piece code."""

    def __init__(self):
        self.grid = [[None] * COLS for _ in range(ROWS)]
        self.setup_initial()

    def setup_initial(self):
        for r, line in enumerate(INITIAL_LAYOUT):
            for c, ch in enumerate(line):
                self.grid[r][c] = None if ch == "." else ch

    def clear(self):
        self.grid = [[None] * COLS for _ in range(ROWS)]

    @staticmethod
    def in_bounds(row, col):
        return 0 <= row < ROWS and 0 <= col < COLS

    def get(self, row, col):
        return self.grid[row][col]

    def place_piece(self, row, col, piece):
        if not self.in_bounds(row, col):
            raise IndexError(f"position out of board: ({row}, {col})")
        self.grid[row][col] = normalize_piece(piece)

    def copy_grid_from(self, other):
        self.grid = [row[:] for row in other.grid]

    def find_king(self, red):
        target = "K" if red else "k"
        for r in range(ROWS):
            for c in range(COLS):
                if self.grid[r][c] == target:
                    return (r, c)
        return None

    def in_palace(self, row, col, red):
        rows = range(7, 10) if red else range(0, 3)
        return row in rows and 3 <= col <= 5

    def _on_own_side(self, row, red):
        return row >= 5 if red else row <= 4

    def _crossed_river(self, row, red):
        return row <= 4 if red else row >= 5

    def count_between(self, fr, fc, tr, tc):
        """Number of pieces strictly between two points on a straight line."""
        count = 0
        if fr == tr:
            step = 1 if tc > fc else -1
            for c in range(fc + step, tc, step):
                if self.grid[fr][c] is not None:
                    count += 1
        elif fc == tc:
            step = 1 if tr > fr else -1
            for r in range(fr + step, tr, step):
                if self.grid[r][fc] is not None:
                    count += 1
        return count

    def pattern_ok(self, fr, fc, tr, tc):
        """Check whether the piece on (fr, fc) may move to (tr, tc) by its own pattern."""
        if not (self.in_bounds(fr, fc) and self.in_bounds(tr, tc)):
            return False
        if (fr, fc) == (tr, tc):
            return False
        piece = self.grid[fr][fc]
        if piece is None:
            return False
        target = self.grid[tr][tc]
        red = piece.isupper()
        if target is not None and target.isupper() == red:
            return False
        dr, dc = tr - fr, tc - fc
        adr, adc = abs(dr), abs(dc)
        kind = piece.upper()

        if kind == "K":
            return self.in_palace(tr, tc, red) and adr + adc == 1
        if kind == "A":
            return self.in_palace(tr, tc, red) and adr == 1 and adc == 1
        if kind == "E":
            if not self._on_own_side(tr, red):
                return False
            if adr == 2 and adc == 2:
                return self.grid[fr + dr // 2][fc + dc // 2] is None
            return False
        if kind == "H":
            if adr == 2 and adc == 1:
                leg_r, leg_c = fr + dr // 2, fc
            elif adr == 1 and adc == 2:
                leg_r, leg_c = fr, fc + dc // 2
            else:
                return False
            return self.grid[leg_r][leg_c] is None
        if kind == "R":
            if dr and dc:
                return False
            return self.count_between(fr, fc, tr, tc) == 0
        if kind == "C":
            if dr and dc:
                return False
            between = self.count_between(fr, fc, tr, tc)
            return between == 0 if target is None else between == 1
        if kind == "P":
            forward = -1 if red else 1
            if dr == forward and dc == 0:
                return True
            if dr == 0 and adc == 1:
                return self._crossed_river(fr, red)
            return False
        return False

    def kings_face(self):
        red_king = self.find_king(True)
        black_king = self.find_king(False)
        if red_king is None or black_king is None:
            return False
        if red_king[1] != black_king[1]:
            return False
        return self.count_between(red_king[0], red_king[1], black_king[0], black_king[1]) == 0

    def is_legal(self, fr, fc, tr, tc):
        """Pattern check plus the rule that kings may not face each other."""
        if not self.pattern_ok(fr, fc, tr, tc):
            return False
        piece = self.grid[fr][fc]
        captured = self.grid[tr][tc]
        self.grid[tr][tc] = piece
        self.grid[fr][fc] = None
        try:
            legal = not self.kings_face()
        finally:
            self.grid[fr][fc] = piece
            self.grid[tr][tc] = captured
        return legal

    def legal_moves(self, red):
        moves = []
        for fr in range(ROWS):
            for fc in range(COLS):
                piece = self.grid[fr][fc]
                if piece is None or piece.isupper() != red:
                    continue
                for tr in range(ROWS):
                    for tc in range(COLS):
                        if self.is_legal(fr, fc, tr, tc):
                            moves.append((fr, fc, tr, tc))
        return moves

    def is_attacked(self, row, col, by_red):
        for r in range(ROWS):
            for c in range(COLS):
                piece = self.grid[r][c]
                if piece is not None and piece.isupper() == by_red:
                    if self.pattern_ok(r, c, row, col):
                        return True
        return False

    def king_in_check(self, red):
        king = self.find_king(red)
        if king is None:
            return False
        return self.is_attacked(king[0], king[1], not red)

    def apply_move(self, move):
        fr, fc, tr, tc = move
        captured = self.grid[tr][tc]
        self.grid[tr][tc] = self.grid[fr][fc]
        self.grid[fr][fc] = None
        return captured

    def undo_move(self, move, captured):
        fr, fc, tr, tc = move
        self.grid[fr][fc] = self.grid[tr][tc]
        self.grid[tr][tc] = captured

    def evaluate(self):
        """Material evaluation from Red's perspective (positive favours Red)."""
        if self.find_king(True) is None:
            return -WIN_SCORE
        if self.find_king(False) is None:
            return WIN_SCORE
        score = 0
        for r in range(ROWS):
            for c in range(COLS):
                piece = self.grid[r][c]
                if piece is None:
                    continue
                red = piece.isupper()
                kind = piece.upper()
                value = PIECE_VALUES[kind]
                if kind == "P" and self._crossed_river(r, red):
                    value += SOLDIER_RIVER_BONUS
                score += value if red else -value
        return score

    def render(self, style="standard"):
        spacing = SPACING.get(style, SPACING["standard"])
        lines = ["   " + spacing.join("abcdefghi")]
        for r in range(ROWS):
            cells = []
            for c in range(COLS):
                piece = self.grid[r][c]
                if piece is None:
                    cells.append("+")
                else:
                    cells.append(_name_of(piece))
            lines.append(f"{r:>2} " + spacing.join(cells))
            if r == 4:
                lines.append("   ───── 楚 河 ───────── 汉 界 ─────")
            elif style == "expanded" and r < ROWS - 1:
                lines.append("")
        return "\n".join(lines)


def minimax(board, red_to_move, depth):
    """Plain minimax over legal moves. A side with no legal move loses (stalemate rule)."""
    if depth <= 0 or board.find_king(True) is None or board.find_king(False) is None:
        return board.evaluate()
    moves = board.legal_moves(red_to_move)
    if not moves:
        return -WIN_SCORE if red_to_move else WIN_SCORE
    best = None
    for move in moves:
        captured = board.apply_move(move)
        score = minimax(board, not red_to_move, depth - 1)
        board.undo_move(move, captured)
        if best is None or (red_to_move and score > best) or (not red_to_move and score < best):
            best = score
    return best


def _best_move_on(board, red, depth):
    best_move, best_score = None, None
    for move in board.legal_moves(red):
        captured = board.apply_move(move)
        score = minimax(board, not red, depth - 1)
        board.undo_move(move, captured)
        if best_score is None or (red and score > best_score) or (not red and score < best_score):
            best_move, best_score = move, score
    return best_move, best_score


def _coord(row, col):
    return f"{chr(ord('a') + col)}{row}"


def _move_text(move):
    fr, fc, tr, tc = move
    return f"{_coord(fr, fc)}-{_coord(tr, tc)}"


class XiangqiGame:
    """One xiangqi match. Player1 plays Red and moves first."""

    def __init__(self, player1, player2, db_manager, config_manager):
        self.player1 = player1
        self.player2 = player2
        self.db = db_manager
        self.config = config_manager
        self.board = XiangqiBoard()
        self.moves = []        # list of (fr, fc, tr, tc)
        self._history = []     # aligned with moves: (piece, captured, mover_red)
        self.current_red = True
        self.game_id = None
        self.finished = False
        self.winner = None
        self.operation_log = []
        self._last_warning = ""
        self._unsaved_moves = 0

    # ----- helpers -----
    def player_for_side(self, red):
        return self.player1 if red else self.player2

    def move_sequence(self):
        return ";".join(f"{fr},{fc},{tr},{tc}" for fr, fc, tr, tc in self.moves)

    def _style(self):
        if self.config is None:
            return "standard"
        return self.config.get_board_style()

    def _log(self, action, detail, persist=True):
        self.operation_log.append(f"第{len(self.moves)}手 {action}: {detail}")
        if persist and self.game_id is not None:
            self.db.log_operation(self.game_id, len(self.moves), f"{action}: {detail}")

    # ----- lifecycle -----
    def start(self):
        if self.game_id is None:
            self.game_id = self.db.create_game_record(
                "xiangqi", self.player1.player_id, self.player2.player_id, int(__import__("time").time())
            )
            self._log("开局", "对局开始")
        return self.game_id

    def resume(self, game_id, move_sequence):
        """Rebuild the position from a stored move sequence (crash recovery)."""
        self.game_id = game_id
        for token in [t for t in (move_sequence or "").split(";") if t]:
            try:
                fr, fc, tr, tc = (int(value) for value in token.split(","))
            except ValueError as exc:
                raise ValueError(f"无法解析的走法记录: {token}") from exc
            if not self.make_move(fr, fc, tr, tc, persist=False):
                raise ValueError(f"走法记录不合法: {token}")
        self._unsaved_moves = 0
        self._log("恢复", "对局从存档恢复", persist=False)

    def save_progress(self):
        if self.game_id is None or self.finished:
            return
        self.db.save_progress(self.game_id, len(self.moves), self.move_sequence())
        self._unsaved_moves = 0

    def _after_move_persist(self):
        self._unsaved_moves += 1
        if self._unsaved_moves >= FLUSH_INTERVAL:
            self.save_progress()

    def _finish(self, winner, persist=True):
        self.finished = True
        self.winner = winner
        if persist and self.game_id is not None:
            self.db.finish_game(
                self.game_id,
                winner.player_id if winner is not None else None,
                int(__import__("time").time()),
                len(self.moves),
                self.move_sequence(),
            )
            self._unsaved_moves = 0

    # ----- rules -----
    def _parse_position(self, text):
        if text is None:
            return None
        match = _POSITION_RE.match(text)
        if not match:
            return None
        col = ord(match.group(1).lower()) - ord("a")
        row = int(match.group(2))
        if not XiangqiBoard.in_bounds(row, col):
            return None
        return (row, col)

    def _parse_move(self, text):
        match = _MOVE_RE.match(text or "")
        if not match:
            return None
        fc = ord(match.group(1).lower()) - ord("a")
        fr = int(match.group(2))
        tc = ord(match.group(3).lower()) - ord("a")
        tr = int(match.group(4))
        if not (XiangqiBoard.in_bounds(fr, fc) and XiangqiBoard.in_bounds(tr, tc)):
            return None
        return (fr, fc, tr, tc)

    def _is_valid_move(self, from_row, from_col, to_row, to_col):
        if self.finished:
            return False
        return self.board.is_legal(from_row, from_col, to_row, to_col)

    def make_move(self, from_row, from_col, to_row, to_col, persist=True):
        if not (XiangqiBoard.in_bounds(from_row, from_col) and XiangqiBoard.in_bounds(to_row, to_col)):
            return False
        piece = self.board.get(from_row, from_col)
        if piece is None or piece.isupper() != self.current_red:
            return False
        if not self._is_valid_move(from_row, from_col, to_row, to_col):
            return False
        mover_red = self.current_red
        move = (from_row, from_col, to_row, to_col)
        captured = self.board.apply_move(move)
        self.moves.append(move)
        self._history.append((piece, captured, mover_red))
        side = "红方" if mover_red else "黑方"
        self._log("走子", f"{side} {_name_of(piece)} {_move_text(move)}", persist)
        self.current_red = not mover_red
        self._last_warning = ""
        if self.board.king_in_check(self.current_red):
            self._last_warning = "将军！"
        if captured is not None and captured.upper() == "K":
            self._finish(self.player_for_side(mover_red), persist)
        elif not self.board.legal_moves(self.current_red):
            # Stalemate (困毙): the side that cannot move loses.
            self._log("困毙", "无子可动，判负")
            self._finish(self.player_for_side(mover_red), persist)
        elif persist:
            self._after_move_persist()
        return True

    def undo(self):
        """Undo only the last move."""
        if self.finished or not self.moves:
            return False
        move = self.moves.pop()
        _piece, captured, mover_red = self._history.pop()
        self.board.undo_move(move, captured)
        self.current_red = mover_red
        self._last_warning = ""
        self._log("悔棋", f"撤销 {_move_text(move)}")
        self.save_progress()
        return True

    def forfeit(self):
        if self.finished:
            return False
        loser_red = self.current_red
        self._log("认输", f"{self.player_for_side(loser_red).name}认输")
        self._finish(self.player_for_side(not loser_red), True)
        return True

    # ----- analysis -----
    def suggest_move(self, depth=DEFAULT_SEARCH_DEPTH):
        """Best move for the side to move using minimax. Returns (move, score) or None."""
        if self.finished:
            return None
        return _best_move_on(self.board, self.current_red, depth)

    def review_recent_moves(self, window=RECENT_MOVE_WINDOW, depth=DEFAULT_SEARCH_DEPTH):
        """Give tips for the most recent moves by comparing each played move with the best move."""
        results = []
        if not self.moves:
            return results
        board = XiangqiBoard()
        board.copy_grid_from(self.board)
        start = max(0, len(self.moves) - window)
        for index in range(len(self.moves) - 1, start - 1, -1):
            move = self.moves[index]
            _piece, captured, mover_red = self._history[index]
            board.undo_move(move, captured)  # position before this move
            played_captured = board.apply_move(move)
            played_score = minimax(board, not mover_red, depth - 1)
            board.undo_move(move, played_captured)
            best_move, best_score = _best_move_on(board, mover_red, depth)
            if best_score is None:
                loss = 0
            else:
                loss = (best_score - played_score) if mover_red else (played_score - best_score)
            results.append({
                "move_no": index + 1,
                "side": "红方" if mover_red else "黑方",
                "played": _move_text(move),
                "best": _move_text(best_move) if best_move else "-",
                "loss": loss,
            })
            board.apply_move(move)  # restore board state for next iteration
            board.undo_move(move, captured)
            board.apply_move(move)
        results.reverse()
        return results

    # ----- interaction -----
    def play(self):
        """Run the interactive loop. Returns the winner, or None if paused."""
        self.start()
        style = self._style()
        print(f"中国象棋对局：红 {self.player1.name}（先手） vs 黑 {self.player2.name}")
        print("输入走法如 b2 b4（列 a-i，行 0-9）；undo 悔棋（仅一步），forfeit 认输，"
              "tip 走子提示，review 回顾最近10步，quit 暂停保存，help 帮助。")
        try:
            while not self.finished:
                print(self.board.render(style))
                side_name = "红方" if self.current_red else "黑方"
                print(f"当前回合：{self.player_for_side(self.current_red).name}（{side_name}）")
                if self._last_warning:
                    print(self._last_warning)
                raw = input("请输入走法，或命令: ").strip()
                command = raw.lower()
                if command in PAUSE_COMMANDS:
                    self.save_progress()
                    print("对局已暂停，进度已保存。")
                    return None
                if command in UNDO_COMMANDS:
                    if not self.undo():
                        print("当前无法悔棋（只能撤销上一步）。")
                    continue
                if command in FORFEIT_COMMANDS:
                    self.forfeit()
                    continue
                if command in TIP_COMMANDS:
                    suggestion = self.suggest_move()
                    if suggestion is None or suggestion[0] is None:
                        print("当前没有可用提示。")
                    else:
                        print(f"提示：建议走 {_move_text(suggestion[0])}（评估分 {suggestion[1]}）")
                    continue
                if command in REVIEW_COMMANDS:
                    reviews = self.review_recent_moves()
                    if not reviews:
                        print("暂无走棋记录可回顾。")
                    for item in reviews:
                        tip = "" if item["loss"] <= 0 else f"，较优应为 {item['best']}"
                        print(f"第{item['move_no']}手 {item['side']} {item['played']}"
                              f"（损失评分 {item['loss']}）{tip}")
                    continue
                if command in HELP_COMMANDS:
                    print("走法示例：b2 b4 或 b2b4；列为 a-i，行为 0-9。")
                    continue
                move = self._parse_move(raw)
                if move is None:
                    print("走法格式错误，请输入如 b2 b4 的走法。")
                    continue
                if not self.make_move(*move):
                    print("走法不合法：该棋子不能这样走、目标位置有己方棋子、"
                          "不是当前回合的棋子，或会导致将帅照面。")
        except (EOFError, KeyboardInterrupt):
            self.save_progress()
            print("\n输入中断，对局已暂停保存。")
            return None
        print(self.board.render(self._style()))
        if self.winner is not None:
            print(f"对局结束！胜者：{self.winner.name}")
        return self.winner
