"""Chinese Chess (Xiangqi) battle module with rule engine and minimax tips."""

import re
import time

from game.common import BattleRecorder, GAME_NAMES, SEPARATORS, normalize_style, read_input

ROWS = 10
COLS = 9
RED = "red"
BLACK = "black"
COLUMN_LETTERS = "abcdefghi"
MOVE_PATTERN = re.compile(r"^([a-iA-I])(\d)\s*-?\s*([a-iA-I])(\d)$")
RED_CODES = "KAEHRCP"
BLACK_CODES = "kaehrcp"
ALL_CODES = RED_CODES + BLACK_CODES
PIECE_SYMBOLS = {
    "K": "帅", "A": "仕", "E": "相", "H": "马", "R": "车", "C": "炮", "P": "兵",
    "k": "将", "a": "士", "e": "象", "h": "马", "r": "车", "c": "炮", "p": "卒",
}
PIECE_VALUES = {"K": 10000, "A": 200, "E": 200, "H": 420, "R": 900, "C": 450, "P": 100}
MATE_SCORE = 100000
INFINITY = MATE_SCORE * 10


def piece_color(piece):
    if piece is None:
        return None
    return RED if piece.isupper() else BLACK


def opposite(color):
    return BLACK if color == RED else RED


def in_palace(row, col, color):
    if not 3 <= col <= 5:
        return False
    if color == RED:
        return 7 <= row <= 9
    return 0 <= row <= 2


def crossed_river(row, color):
    """True if a soldier at `row` has crossed the river."""
    return row <= 4 if color == RED else row >= 5


def on_own_side(row, color):
    """True if the row lies on the piece's own half of the board (elephants cannot cross)."""
    return row >= 5 if color == RED else row <= 4


class XiangqiBoard:
    """10x9 board. grid[row][col]; row 0 = Black's back rank, row 9 = Red's back rank."""

    def __init__(self, empty=False):
        self.grid = [[None] * COLS for _ in range(ROWS)]
        if not empty:
            self.setup_initial_position()

    def setup_initial_position(self):
        back_rank = ["R", "H", "E", "A", "K", "A", "E", "H", "R"]
        for col, code in enumerate(back_rank):
            self.grid[9][col] = code
            self.grid[0][col] = code.lower()
        for col in (1, 7):
            self.grid[7][col] = "C"
            self.grid[2][col] = "c"
        for col in (0, 2, 4, 6, 8):
            self.grid[6][col] = "P"
            self.grid[3][col] = "p"

    @staticmethod
    def in_bounds(row, col):
        return 0 <= row < ROWS and 0 <= col < COLS

    def get(self, row, col):
        return self.grid[row][col]

    def place_piece(self, row, col, piece):
        if not self.in_bounds(row, col):
            raise ValueError("position out of board")
        if piece is not None and piece not in ALL_CODES:
            raise ValueError(f"unknown piece code: {piece}")
        self.grid[row][col] = piece

    def find_king(self, color):
        code = "K" if color == RED else "k"
        for r in range(ROWS):
            for c in range(COLS):
                if self.grid[r][c] == code:
                    return r, c
        return None

    def pieces(self, color=None):
        result = []
        for r in range(ROWS):
            for c in range(COLS):
                piece = self.grid[r][c]
                if piece is None:
                    continue
                if color is None or piece_color(piece) == color:
                    result.append((r, c, piece))
        return result

    def count_between(self, fr, fc, tr, tc):
        """Number of pieces strictly between two squares on the same row or column (-1 if not aligned)."""
        if fr == tr:
            lo, hi = sorted((fc, tc))
            return sum(1 for c in range(lo + 1, hi) if self.grid[fr][c] is not None)
        if fc == tc:
            lo, hi = sorted((fr, tr))
            return sum(1 for r in range(lo + 1, hi) if self.grid[r][fc] is not None)
        return -1

    def copy(self):
        board = XiangqiBoard(empty=True)
        board.grid = [row[:] for row in self.grid]
        return board

    def render(self, style):
        style = normalize_style(style)
        sep = SEPARATORS[style]
        lines = ["  " + sep.join(list(COLUMN_LETTERS))]
        for r in range(ROWS):
            cells = []
            for c in range(COLS):
                piece = self.grid[r][c]
                cells.append("+" if piece is None else PIECE_SYMBOLS[piece])
            lines.append(f"{r} " + sep.join(cells))
            if r == 4:
                lines.append("  ~~~~~~~ 楚 河 ~~~~~~~ 汉 界 ~~~~~~~")
            if style == "expanded" and r < ROWS - 1:
                lines.append("")
        return "\n".join(lines)


class XiangqiGame:
    GAME_TYPE = "xiangqi"

    def __init__(self, player1, player2, db_manager, config_manager):
        self.player1 = player1  # Red, moves first
        self.player2 = player2  # Black
        self.db = db_manager
        self.config = config_manager
        self.board = XiangqiBoard()
        self.to_move = RED
        self.history = []
        self.game_id = None
        self.recorder = None
        self.finished = False
        self.winner = None

    # ----------------------------------------------------------- helpers
    def _style(self):
        style = self.config.get("display_style", "standard") if self.config else "standard"
        return normalize_style(style)

    def player_for_color(self, color):
        return self.player1 if color == RED else self.player2

    @staticmethod
    def _token(fr, fc, tr, tc):
        return f"{COLUMN_LETTERS[fc]}{fr}{COLUMN_LETTERS[tc]}{tr}"

    @staticmethod
    def _parse_move(text):
        match = MOVE_PATTERN.match(str(text).strip())
        if not match:
            return None
        fc = COLUMN_LETTERS.index(match.group(1).lower())
        fr = int(match.group(2))
        tc = COLUMN_LETTERS.index(match.group(3).lower())
        tr = int(match.group(4))
        return fr, fc, tr, tc

    def entries(self):
        return [(h["player_id"], h["token"]) for h in self.history]

    # ------------------------------------------------------- move rules
    def _pattern_ok(self, fr, fc, tr, tc):
        """Movement pattern check for the piece at (fr, fc), ignoring check safety."""
        board = self.board
        piece = board.get(fr, fc)
        if piece is None or not board.in_bounds(tr, tc):
            return False
        color = piece_color(piece)
        kind = piece.upper()
        dr, dc = tr - fr, tc - fc
        adr, adc = abs(dr), abs(dc)
        if dr == 0 and dc == 0:
            return False
        if kind == "K":
            return in_palace(tr, tc, color) and adr + adc == 1
        if kind == "A":
            return in_palace(tr, tc, color) and adr == 1 and adc == 1
        if kind == "E":
            if adr != 2 or adc != 2:
                return False
            if not on_own_side(tr, color):
                return False
            return board.get(fr + dr // 2, fc + dc // 2) is None
        if kind == "H":
            if not ((adr == 2 and adc == 1) or (adr == 1 and adc == 2)):
                return False
            if adr == 2:
                leg = (fr + dr // 2, fc)
            else:
                leg = (fr, fc + dc // 2)
            return board.get(leg[0], leg[1]) is None
        if kind == "R":
            if dr != 0 and dc != 0:
                return False
            return board.count_between(fr, fc, tr, tc) == 0
        if kind == "C":
            if dr != 0 and dc != 0:
                return False
            between = board.count_between(fr, fc, tr, tc)
            target = board.get(tr, tc)
            if target is None:
                return between == 0
            return between == 1
        if kind == "P":
            forward = -1 if color == RED else 1
            if dr == forward and dc == 0:
                return True
            if crossed_river(fr, color) and dr == 0 and adc == 1:
                return True
            return False
        return False

    def _is_attacked_king(self, color):
        """True if the king of `color` is attacked by an enemy piece."""
        king = self.board.find_king(color)
        if king is None:
            return False
        for r, c, _ in self.board.pieces(opposite(color)):
            if self._pattern_ok(r, c, king[0], king[1]):
                return True
        return False

    def in_check(self, color):
        return self._is_attacked_king(color)

    def kings_face(self):
        red_king = self.board.find_king(RED)
        black_king = self.board.find_king(BLACK)
        if red_king is None or black_king is None:
            return False
        if red_king[1] != black_king[1]:
            return False
        return self.board.count_between(red_king[0], red_king[1], black_king[0], black_king[1]) == 0

    def _is_valid_move(self, from_row, from_col, to_row, to_col):
        board = self.board
        if not board.in_bounds(from_row, from_col) or not board.in_bounds(to_row, to_col):
            return False
        piece = board.get(from_row, from_col)
        if piece is None:
            return False
        if from_row == to_row and from_col == to_col:
            return False
        target = board.get(to_row, to_col)
        color = piece_color(piece)
        if target is not None and piece_color(target) == color:
            return False
        if not self._pattern_ok(from_row, from_col, to_row, to_col):
            return False
        # Simulate the move and verify own king safety and the flying-general rule.
        board.grid[to_row][to_col] = piece
        board.grid[from_row][from_col] = None
        try:
            legal = not self.in_check(color) and not self.kings_face()
        finally:
            board.grid[from_row][from_col] = piece
            board.grid[to_row][to_col] = target
        return legal

    def legal_moves(self, color):
        moves = []
        for r, c, _ in self.board.pieces(color):
            for tr in range(ROWS):
                for tc in range(COLS):
                    if self._is_valid_move(r, c, tr, tc):
                        moves.append((r, c, tr, tc))
        return moves

    # ------------------------------------------------------- search / tips
    def _apply_raw(self, fr, fc, tr, tc):
        captured = self.board.grid[tr][tc]
        self.board.grid[tr][tc] = self.board.grid[fr][fc]
        self.board.grid[fr][fc] = None
        return captured

    def _undo_raw(self, fr, fc, tr, tc, captured):
        self.board.grid[fr][fc] = self.board.grid[tr][tc]
        self.board.grid[tr][tc] = captured

    def evaluate(self):
        """Material evaluation from Red's perspective (positive favours Red)."""
        score = 0
        for r, _, piece in self.board.pieces():
            kind = piece.upper()
            color = piece_color(piece)
            value = PIECE_VALUES[kind]
            if kind == "P" and crossed_river(r, color):
                value += 60
            score += value if color == RED else -value
        return score

    def _minimax(self, depth, color, alpha, beta):
        if depth == 0:
            return self.evaluate()
        moves = self.legal_moves(color)
        if not moves:
            # No legal move (checkmate or stalemate): the side to move loses.
            return -MATE_SCORE if color == RED else MATE_SCORE
        if color == RED:
            best = -INFINITY
            for fr, fc, tr, tc in moves:
                captured = self._apply_raw(fr, fc, tr, tc)
                score = self._minimax(depth - 1, BLACK, alpha, beta)
                self._undo_raw(fr, fc, tr, tc, captured)
                best = max(best, score)
                alpha = max(alpha, best)
                if beta <= alpha:
                    break
            return best
        best = INFINITY
        for fr, fc, tr, tc in moves:
            captured = self._apply_raw(fr, fc, tr, tc)
            score = self._minimax(depth - 1, RED, alpha, beta)
            self._undo_raw(fr, fc, tr, tc, captured)
            best = min(best, score)
            beta = min(beta, best)
            if beta <= alpha:
                break
        return best

    def suggest_tip(self, color=None, depth=2):
        """Minimax-based tip for the side to move. Used only for hints, never for AI moves."""
        color = color or self.to_move
        moves = self.legal_moves(color)
        if not moves:
            return None
        best_move = None
        best_score = None
        for fr, fc, tr, tc in moves:
            captured = self._apply_raw(fr, fc, tr, tc)
            score = self._minimax(depth - 1, opposite(color), -INFINITY, INFINITY)
            self._undo_raw(fr, fc, tr, tc, captured)
            better = best_score is None or (color == RED and score > best_score) or \
                (color == BLACK and score < best_score)
            if better:
                best_move, best_score = (fr, fc, tr, tc), score
        return best_move, best_score

    # ------------------------------------------------------- life cycle
    def _make_move(self, fr, fc, tr, tc):
        mover = self.to_move
        piece = self.board.get(fr, fc)
        captured = self.board.get(tr, tc)
        self.board.place_piece(tr, tc, piece)
        self.board.place_piece(fr, fc, None)
        token = self._token(fr, fc, tr, tc)
        self.history.append({
            "color": mover,
            "token": token,
            "player_id": self.player_for_color(mover).player_id,
            "captured": captured,
        })
        self.to_move = opposite(mover)
        return token, captured

    def replay(self, entries):
        self.board = XiangqiBoard()
        self.to_move = RED
        self.history = []
        for _, token in entries:
            parsed = self._parse_move(token)
            if parsed is None or not self._is_valid_move(*parsed):
                raise ValueError(f"invalid stored move: {token}")
            self._make_move(*parsed)

    def start_new(self):
        self.game_id = self.db.create_game_record(
            self.GAME_TYPE, self.player1.player_id, self.player2.player_id, time.time()
        )
        self.recorder = BattleRecorder(self.db, self.game_id)
        self.db.log_operation(self.game_id, "start", f"红方 {self.player1.name} vs 黑方 {self.player2.name}")
        return self.play()

    def resume(self, game_id, entries):
        self.replay(entries)
        self.game_id = game_id
        self.recorder = BattleRecorder(self.db, game_id)
        self.recorder.flushed_count = len(entries)
        self.db.log_operation(game_id, "resume", f"restored {len(entries)} moves")
        return self.play()

    def _sync(self, force=False):
        if self.recorder is not None:
            self.recorder.sync(self.entries(), force=force)

    def _save_progress(self, reason):
        if self.finished or self.recorder is None:
            return
        self._sync(force=True)
        self.db.log_operation(self.game_id, "save", reason)

    def _finish(self, winner, reason):
        if self.finished:
            return
        self.finished = True
        self.winner = winner
        entries = self.entries()
        self.recorder.sync(entries, force=True)
        winner_id = winner.player_id if winner else None
        move_sequence = " ".join(token for _, token in entries)
        self.db.finish_game(self.game_id, winner_id, time.time(), len(entries), move_sequence)
        self.db.log_operation(self.game_id, "finish", reason)
        if winner:
            print(f"\n对局结束：{winner.name} 获胜！（{reason}）")
        else:
            print("\n对局结束：平局。")

    def _terminal_check(self):
        """Check whether the side to move has no legal moves (checkmate or stalemate)."""
        if self.finished:
            return True
        side = self.to_move
        if not self.legal_moves(side):
            reason = "checkmate" if self.in_check(side) else "stalemate (no legal move)"
            self._finish(self.player_for_color(opposite(side)), reason)
            return True
        return False

    def _print_help(self):
        print("走法格式：起点列行 + 终点列行，例如 b2e2（列 a-i，行 0-9，行 0 为黑方底线）。")
        print("命令：tip（提示，基于极小极大搜索）、forfeit（认输）、exit（保存并返回主菜单）、help")

    def play(self):
        """Interactive loop. Returns True if finished, False if suspended."""
        print(f"\n===== 中国象棋对局 {self.game_id} =====")
        print(f"红方 {self.player1.name}  vs  黑方 {self.player2.name}")
        try:
            if self._terminal_check():
                return True
            while not self.finished:
                print()
                print(self.board.render(self._style()))
                print()
                color = self.to_move
                player = self.player_for_color(color)
                side = "红方" if color == RED else "黑方"
                if self.in_check(color):
                    print("⚠ 将军！")
                text = read_input(f"[{player.name} {side}] 请输入走法（如 b2e2），或输入 tip/forfeit/exit/help: ")
                command = text.lower()
                if command in ("exit", "退出"):
                    self._save_progress("exit")
                    print("对局已保存，可在主菜单选择“Continue Battle”继续。")
                    return False
                if command in ("forfeit", "认输"):
                    self._finish(self.player_for_color(opposite(color)), "forfeit")
                    break
                if command in ("help", "帮助"):
                    self._print_help()
                    continue
                if command in ("tip", "提示"):
                    tip = self.suggest_tip(color)
                    if tip is None:
                        print("没有可行走法。")
                    else:
                        (fr, fc, tr, tc), score = tip
                        print(f"提示：{self._token(fr, fc, tr, tc)}（评估值 {score}）")
                    continue
                parsed = self._parse_move(text)
                if parsed is None:
                    print("走法格式错误，请输入如 b2e2 的格式。")
                    continue
                fr, fc, tr, tc = parsed
                piece = self.board.get(fr, fc)
                if piece is None or piece_color(piece) != color:
                    print("起点没有你的棋子。")
                    continue
                if not self._is_valid_move(fr, fc, tr, tc):
                    print("该走法不合法（棋子走法、阻挡、将帅安全或将帅照面规则）。")
                    continue
                token, captured = self._make_move(fr, fc, tr, tc)
                self.db.log_operation(self.game_id, "move", f"{token} by {player.player_id}")
                self._sync()
                if captured is not None and captured.upper() == "K":
                    self._finish(player, "king captured")
                    break
                if self._terminal_check():
                    break
        except (EOFError, KeyboardInterrupt):
            self._save_progress("interrupted")
            raise
        return self.finished

    def result_text(self):
        if not self.finished:
            return "进行中"
        return f"{self.winner.name} 获胜" if self.winner else "平局"

    @staticmethod
    def game_name():
        return GAME_NAMES[XiangqiGame.GAME_TYPE]
