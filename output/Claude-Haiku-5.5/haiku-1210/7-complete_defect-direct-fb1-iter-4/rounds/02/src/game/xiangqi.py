"""Chinese Chess (Xiangqi) battle module."""

import re
import time

ROWS = 10
COLS = 9
COL_LABELS = "abcdefghi"
MOVE_PATTERN = re.compile(r"^\s*([a-iA-I])(\d)\s*[-\s]?\s*([a-iA-I])(\d)\s*$")
TOKEN_PATTERN = re.compile(r"^([a-i])(\d)([a-i])(\d)$")
PIECE_NAMES = {
    "K": "帅", "A": "仕", "E": "相", "H": "马", "R": "车", "C": "炮", "P": "兵",
    "k": "将", "a": "士", "e": "象", "h": "马", "r": "车", "c": "炮", "p": "卒",
}
PIECE_VALUES = {"K": 10000, "A": 200, "E": 200, "H": 400, "R": 900, "C": 450, "P": 100}
MATE_SCORE = 100000
INFINITY = 10 ** 9
TIP_MIN_MOVES = 10
TIP_DEPTH = 2
SAVE_INTERVAL = 5
REASON_TEXT = {
    "king_captured": "将帅被吃",
    "checkmate": "无子可动，被将死",
    "forfeit": "认输",
}
HELP_TEXT = (
    "命令说明：\n"
    "  走法：起点+终点，如 h9g7 或 h9 g7（列a-i，行0-9）\n"
    "  f / 认输     当前玩家认输\n"
    "  t / 提示     极小极大算法给出提示（对局至少进行10手后可用）\n"
    "  s / 存档退出 保存进度并返回主菜单\n"
    "  h / 帮助     显示本说明\n"
    "行0为黑方底线，行9为红方底线；楚河汉界位于行4与行5之间。"
)


class XiangqiBoard:
    """10x9 board. grid[row][col] is None or a piece code (uppercase Red, lowercase Black)."""

    def __init__(self):
        self.grid = [[None] * COLS for _ in range(ROWS)]
        self.setup_initial()

    def setup_initial(self):
        self.grid = [[None] * COLS for _ in range(ROWS)]
        back_rank = "RHEAKAEHR"
        for col, code in enumerate(back_rank):
            self.place_piece(0, col, code.lower())
            self.place_piece(9, col, code)
        for col in (1, 7):
            self.place_piece(2, col, "c")
            self.place_piece(7, col, "C")
        for col in (0, 2, 4, 6, 8):
            self.place_piece(3, col, "p")
            self.place_piece(6, col, "P")

    def in_bounds(self, row, col):
        return 0 <= row < ROWS and 0 <= col < COLS

    def place_piece(self, row, col, piece):
        """Place a piece code; None clears the cell."""
        self.grid[row][col] = piece

    def get_piece(self, row, col):
        return self.grid[row][col]

    def move_piece(self, fr, fc, tr, tc):
        """Move a piece without validation. Returns the captured piece (or None)."""
        captured = self.grid[tr][tc]
        self.grid[tr][tc] = self.grid[fr][fc]
        self.grid[fr][fc] = None
        return captured

    def unmove_piece(self, fr, fc, tr, tc, captured):
        self.grid[fr][fc] = self.grid[tr][tc]
        self.grid[tr][tc] = captured

    def find_king(self, red):
        target = "K" if red else "k"
        for r in range(ROWS):
            for c in range(COLS):
                if self.grid[r][c] == target:
                    return r, c
        return None

    def render(self, style="standard"):
        extra = {"compact": 0, "standard": 1, "expanded": 2}.get(style, 1)
        sep = " " * extra
        lines = ["  " + "".join(label + " " + sep for label in COL_LABELS).rstrip()]
        for r in range(ROWS):
            if r == 5:
                width = COLS * (2 + extra)
                lines.append("  " + "楚河" + " " * (width - 8) + "汉界")
            cells = []
            for c in range(COLS):
                piece = self.grid[r][c]
                text = PIECE_NAMES[piece] if piece else "＋"
                cells.append(text + sep)
            lines.append(("%d " % r + "".join(cells)).rstrip())
        return "\n".join(lines)


class XiangqiGame:
    """A two-player Xiangqi battle. Player1 plays Red and moves first."""

    def __init__(self, player1, player2, db_manager, config_manager):
        self.player1 = player1
        self.player2 = player2
        self.db = db_manager
        self.config = config_manager
        self.board = XiangqiBoard()
        self.history = []   # list of (fr, fc, tr, tc, piece, captured)
        self.game_id = None
        self.start_time = None
        self.finished = False
        self.winner = None
        self.result_reason = None
        self.last_message = ""

    # ----- turn and player helpers -----
    @staticmethod
    def is_red(piece):
        return piece is not None and piece.isupper()

    def red_to_move(self):
        return len(self.history) % 2 == 0

    def _player_for_red(self, red):
        return self.player1 if red else self.player2

    def current_player(self):
        return self._player_for_red(self.red_to_move())

    # ----- coordinates -----
    def _parse_move(self, text):
        if not isinstance(text, str):
            return None
        match = MOVE_PATTERN.match(text)
        if not match:
            return None
        fc = COL_LABELS.index(match.group(1).lower())
        fr = int(match.group(2))
        tc = COL_LABELS.index(match.group(3).lower())
        tr = int(match.group(4))
        return fr, fc, tr, tc

    @staticmethod
    def _format_square(row, col):
        return "%s%d" % (COL_LABELS[col], row)

    def _format_move(self, fr, fc, tr, tc):
        return self._format_square(fr, fc) + self._format_square(tr, tc)

    # ----- movement rules -----
    @staticmethod
    def _in_palace(row, col, red):
        rows = range(7, 10) if red else range(0, 3)
        return row in rows and 3 <= col <= 5

    @staticmethod
    def _on_own_side(row, red):
        return row >= 5 if red else row <= 4

    def _count_between(self, fr, fc, tr, tc):
        """Count pieces strictly between two aligned squares (same row or same column)."""
        count = 0
        if fr == tr:
            for c in range(min(fc, tc) + 1, max(fc, tc)):
                if self.board.get_piece(fr, c) is not None:
                    count += 1
        elif fc == tc:
            for r in range(min(fr, tr) + 1, max(fr, tr)):
                if self.board.get_piece(r, fc) is not None:
                    count += 1
        return count

    def _is_pseudo_legal(self, fr, fc, tr, tc):
        """Movement-rule check only (does not consider leaving one's own king in check)."""
        board = self.board
        if not (board.in_bounds(fr, fc) and board.in_bounds(tr, tc)):
            return False
        if fr == tr and fc == tc:
            return False
        piece = board.get_piece(fr, fc)
        if piece is None:
            return False
        target = board.get_piece(tr, tc)
        red = piece.isupper()
        if target is not None and target.isupper() == red:
            return False
        dr, dc = tr - fr, tc - fc
        adr, adc = abs(dr), abs(dc)
        kind = piece.upper()

        if kind == "K":
            if target is not None and target.upper() == "K" and fc == tc:
                return self._count_between(fr, fc, tr, tc) == 0   # flying general capture
            return self._in_palace(tr, tc, red) and adr + adc == 1
        if kind == "A":
            return self._in_palace(tr, tc, red) and adr == 1 and adc == 1
        if kind == "E":
            if adr != 2 or adc != 2 or not self._on_own_side(tr, red):
                return False
            return board.get_piece(fr + dr // 2, fc + dc // 2) is None
        if kind == "H":
            if not ((adr == 2 and adc == 1) or (adr == 1 and adc == 2)):
                return False
            if adr == 2:
                leg = (fr + dr // 2, fc)
            else:
                leg = (fr, fc + dc // 2)
            return board.get_piece(leg[0], leg[1]) is None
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
            crossed = fr <= 4 if red else fr >= 5
            if dr == forward and dc == 0:
                return True
            if crossed and dr == 0 and adc == 1:
                return True
            return False
        return False

    def _is_in_check(self, red):
        """True if the king of the given colour is attacked (including flying generals).
        A side without a general on the board cannot be in check."""
        king = self.board.find_king(red)
        if king is None:
            return False
        kr, kc = king
        enemy_king = self.board.find_king(not red)
        if enemy_king is not None and enemy_king[1] == kc:
            if self._count_between(kr, kc, enemy_king[0], enemy_king[1]) == 0:
                return True
        for r in range(ROWS):
            for c in range(COLS):
                piece = self.board.get_piece(r, c)
                if piece is None or piece.isupper() == red:
                    continue
                if self._is_pseudo_legal(r, c, kr, kc):
                    return True
        return False

    def _is_valid_move(self, from_row, from_col, to_row, to_col):
        """Full legality: movement rules plus not leaving one's own general in check."""
        if not self._is_pseudo_legal(from_row, from_col, to_row, to_col):
            return False
        piece = self.board.get_piece(from_row, from_col)
        red = piece.isupper()
        captured = self.board.move_piece(from_row, from_col, to_row, to_col)
        try:
            in_check = self._is_in_check(red)
        finally:
            self.board.unmove_piece(from_row, from_col, to_row, to_col, captured)
        return not in_check

    def _legal_moves(self, red):
        moves = []
        for fr in range(ROWS):
            for fc in range(COLS):
                piece = self.board.get_piece(fr, fc)
                if piece is None or piece.isupper() != red:
                    continue
                for tr in range(ROWS):
                    for tc in range(COLS):
                        if self._is_valid_move(fr, fc, tr, tc):
                            moves.append((fr, fc, tr, tc))
        return moves

    def _has_legal_move(self, red):
        return bool(self._legal_moves(red))

    # ----- evaluation and minimax tips -----
    def evaluate(self):
        """Material-based evaluation from Red's perspective."""
        score = 0
        for r in range(ROWS):
            for c in range(COLS):
                piece = self.board.get_piece(r, c)
                if piece is None:
                    continue
                kind = piece.upper()
                value = PIECE_VALUES[kind]
                if kind == "P":
                    crossed = r <= 4 if piece.isupper() else r >= 5
                    if crossed:
                        value += 100
                score += value if piece.isupper() else -value
        return score

    def _minimax(self, depth, red, alpha, beta):
        if self.board.find_king(True) is None:
            return -MATE_SCORE
        if self.board.find_king(False) is None:
            return MATE_SCORE
        if depth == 0:
            return self.evaluate()
        moves = self._legal_moves(red)
        if not moves:
            return -MATE_SCORE if red else MATE_SCORE
        if red:
            value = -INFINITY
            for fr, fc, tr, tc in moves:
                captured = self.board.move_piece(fr, fc, tr, tc)
                score = self._minimax(depth - 1, False, alpha, beta)
                self.board.unmove_piece(fr, fc, tr, tc, captured)
                value = max(value, score)
                alpha = max(alpha, value)
                if alpha >= beta:
                    break
            return value
        value = INFINITY
        for fr, fc, tr, tc in moves:
            captured = self.board.move_piece(fr, fc, tr, tc)
            score = self._minimax(depth - 1, True, alpha, beta)
            self.board.unmove_piece(fr, fc, tr, tc, captured)
            value = min(value, score)
            beta = min(beta, value)
            if alpha >= beta:
                break
        return value

    def get_tip(self):
        """Minimax suggestion for the side to move. Only available once TIP_MIN_MOVES moves
        have been played; used for advice only, never to play automatically."""
        if self.finished or len(self.history) < TIP_MIN_MOVES:
            return None
        red = self.red_to_move()
        best_move = None
        best_score = -INFINITY if red else INFINITY
        for fr, fc, tr, tc in self._legal_moves(red):
            captured = self.board.move_piece(fr, fc, tr, tc)
            score = self._minimax(TIP_DEPTH - 1, not red, -INFINITY, INFINITY)
            self.board.unmove_piece(fr, fc, tr, tc, captured)
            if (red and score > best_score) or (not red and score < best_score):
                best_move, best_score = (fr, fc, tr, tc), score
        if best_move is None:
            return "当前没有可行走法。"
        fr, fc, tr, tc = best_move
        return "提示走法：%s（评估分 %d，极小极大搜索深度 %d）" % (
            self._format_move(fr, fc, tr, tc), best_score, TIP_DEPTH)

    # ----- battle operations -----
    def _log(self, operation, detail=""):
        if self.game_id is not None:
            self.db.add_log(self.game_id, operation, detail)

    def move_sequence(self):
        return ",".join(self._format_move(fr, fc, tr, tc)
                        for fr, fc, tr, tc, _, _ in self.history)

    def _save_progress(self):
        if self.game_id is not None and not self.finished:
            self.db.save_progress(self.game_id, len(self.history), self.move_sequence(),
                                  int(time.time()))

    def start_new(self):
        self.start_time = int(time.time())
        self.game_id = self.db.create_game_record(
            "xiangqi", self.player1.player_id, self.player2.player_id, self.start_time)
        self._log("start", "%s(红) vs %s(黑)" % (self.player1.name, self.player2.name))

    def resume(self, game_id):
        """Restore an unfinished battle by replaying its cached move sequence."""
        record = self.db.get_game(game_id)
        if (not record or record["game_type"] != "xiangqi" or record["status"] != "ongoing"
                or record["player1_id"] != self.player1.player_id
                or record["player2_id"] != self.player2.player_id):
            return False
        tokens = [t for t in record["move_sequence"].split(",") if t]
        self.board = XiangqiBoard()
        self.history = []
        self.finished = False
        for token in tokens:
            match = TOKEN_PATTERN.match(token)
            if not match:
                return False
            fc = COL_LABELS.index(match.group(1))
            fr = int(match.group(2))
            tc = COL_LABELS.index(match.group(3))
            tr = int(match.group(4))
            piece = self.board.get_piece(fr, fc)
            if piece is None or piece.isupper() != self.red_to_move():
                return False
            if not self._is_valid_move(fr, fc, tr, tc):
                return False
            captured = self.board.move_piece(fr, fc, tr, tc)
            self.history.append((fr, fc, tr, tc, piece, captured))
        self.game_id = game_id
        self.start_time = record["start_time"]
        self._log("resume", "从第 %d 手恢复对局" % len(self.history))
        return True

    def make_move(self, from_row, from_col, to_row, to_col):
        """Execute a move for the side to move. Returns True if accepted."""
        if self.finished:
            return False
        if not (self.board.in_bounds(from_row, from_col) and self.board.in_bounds(to_row, to_col)):
            return False
        piece = self.board.get_piece(from_row, from_col)
        if piece is None or piece.isupper() != self.red_to_move():
            return False
        if not self._is_valid_move(from_row, from_col, to_row, to_col):
            return False
        mover_red = piece.isupper()
        captured = self.board.move_piece(from_row, from_col, to_row, to_col)
        self.history.append((from_row, from_col, to_row, to_col, piece, captured))
        self.last_message = ""
        self._log("move", "%s 走棋 %s" % (self._player_for_red(mover_red).name,
                                       self._format_move(from_row, from_col, to_row, to_col)))
        if self.board.find_king(not mover_red) is None:
            self._finish(self._player_for_red(mover_red), "king_captured")
        elif not self._has_legal_move(not mover_red):
            self._finish(self._player_for_red(mover_red), "checkmate")
        else:
            if self._is_in_check(not mover_red):
                self.last_message = "将军！"
            if len(self.history) % SAVE_INTERVAL == 0:
                self._save_progress()
        return True

    def forfeit(self, player):
        if self.finished:
            return False
        winner = self.player2 if player.player_id == self.player1.player_id else self.player1
        self._log("forfeit", "%s 认输" % player.name)
        self._finish(winner, "forfeit")
        return True

    def _finish(self, winner, reason):
        self.finished = True
        self.winner = winner
        self.result_reason = reason
        end_time = int(time.time())
        if self.game_id is not None:
            self.db.finish_game(self.game_id, winner.player_id, end_time, len(self.history),
                                self.move_sequence(), reason)
            self._log("finish", "结束原因: %s" % reason)

    # ----- interaction -----
    def _show_status(self):
        print(self.board.render(self.config.get_board_style()))
        side = "红方" if self.red_to_move() else "黑方"
        print("第 %d 手 | 轮到：%s %s" % (len(self.history) + 1, side, self.current_player().name))
        if self.last_message:
            print(self.last_message)

    def _show_result(self):
        print(self.board.render(self.config.get_board_style()))
        print("对局结束！%s 获胜。（%s）" % (self.winner.name,
                                      REASON_TEXT.get(self.result_reason, "")))

    def _handle_input(self, text):
        cmd = text.strip().lower()
        if cmd in ("f", "forfeit", "认输"):
            self.forfeit(self.current_player())
        elif cmd in ("t", "tip", "提示"):
            tip = self.get_tip()
            print(tip if tip else "提示功能需在对局进行至少 %d 手后使用。" % TIP_MIN_MOVES)
        elif cmd in ("s", "save", "存档退出"):
            return "suspend"
        elif cmd in ("h", "help", "帮助"):
            print(HELP_TEXT)
        else:
            move = self._parse_move(text)
            if move is None:
                print("走法格式错误：请输入如 h9g7 的起点+终点坐标（列a-i，行0-9）。")
                return None
            if not self.make_move(*move):
                print("走法不合法：请检查棋子归属、走子规则，或是否会导致己方被将军。")
                return None
        return None

    def run(self):
        """Interactive battle loop. Returns 'finished' or 'suspended'."""
        if self.game_id is None:
            self.start_new()
        print(HELP_TEXT)
        try:
            while not self.finished:
                self._show_status()
                text = input("[%s] 走法或命令: " % self.current_player().name).strip()
                if not text:
                    continue
                if self._handle_input(text) == "suspend":
                    self._save_progress()
                    print("对局进度已保存，可通过'继续对局'恢复。")
                    return "suspended"
            self._show_result()
            return "finished"
        except (KeyboardInterrupt, EOFError):
            print("\n检测到异常中断，已自动保存对局进度。")
            self._save_progress()
            return "suspended"
        except Exception:
            self._save_progress()
            raise
