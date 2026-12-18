"""Chinese Chess (Xiangqi) battle module on a 10x9 board."""
import re
import time

from game.base import BaseGame

ROWS = 10
COLS = 9
RED = "red"
BLACK = "black"
WIN_SCORE = 100000
PIECE_NAMES = {
    "K": "帅", "A": "仕", "E": "相", "H": "马", "R": "车", "C": "炮", "P": "兵",
    "k": "将", "a": "士", "e": "象", "h": "马", "r": "车", "c": "炮", "p": "卒",
}
PIECE_VALUES = {"K": 10000, "A": 200, "E": 200, "H": 400, "R": 900, "C": 450, "P": 100}
SEPARATORS = {"compact": "", "standard": " ", "expanded": "  "}
HELP_TEXT = (
    "命令说明:\n"
    "  走法      输入 起点-终点，例如 e3-e4（列a-i，行0-9）\n"
    "  tip       给出一步参考走法（基于极小极大搜索的局面评估）\n"
    "  forfeit   认输\n"
    "  quit      保存并返回主菜单\n"
    "  help      显示帮助"
)


def piece_color(piece):
    if piece is None:
        return None
    return RED if piece.isupper() else BLACK


def opposite(color):
    return BLACK if color == RED else RED


def in_palace(row, col, color):
    if not (3 <= col <= 5):
        return False
    if color == RED:
        return 7 <= row <= 9
    return 0 <= row <= 2


class XiangqiBoard:
    """10x9 board. grid[row][col] holds piece codes or None.

    Row 0 is Black's back rank, row 9 is Red's back rank.
    Uppercase codes are Red, lowercase are Black.
    """

    def __init__(self, setup=True):
        self.grid = [[None] * COLS for _ in range(ROWS)]
        if setup:
            self.setup_initial()

    def setup_initial(self):
        back_rank = ["R", "H", "E", "A", "K", "A", "E", "H", "R"]
        for col, piece in enumerate(back_rank):
            self.grid[9][col] = piece
            self.grid[0][col] = piece.lower()
        self.grid[7][1] = self.grid[7][7] = "C"
        self.grid[2][1] = self.grid[2][7] = "c"
        for col in (0, 2, 4, 6, 8):
            self.grid[6][col] = "P"
            self.grid[3][col] = "p"

    def place_piece(self, row, col, piece):
        self.grid[row][col] = piece

    def get_piece(self, row, col):
        return self.grid[row][col]

    def is_inside(self, row, col):
        return 0 <= row < ROWS and 0 <= col < COLS

    def render(self, style="standard"):
        sep = SEPARATORS.get(style, " ")
        lines = ["   " + sep.join(chr(ord("a") + c) for c in range(COLS))]
        for r in range(ROWS):
            cells = sep.join(PIECE_NAMES.get(self.grid[r][c], "·") for c in range(COLS))
            lines.append(f"{r:>2} {cells}")
            if r == 4:
                lines.append("   ~~~~~~~~ 楚 河 ～ 汉 界 ~~~~~~~~")
        return "\n".join(lines)


class XiangqiGame(BaseGame):
    """Two-player Xiangqi battle. Player1 plays Red (moves first), player2 plays Black."""

    GAME_TYPE = "xiangqi"
    MOVE_RE = re.compile(r"^([a-i])(\d)\s*-?\s*([a-i])(\d)$")

    def __init__(self, player1, player2, db_manager, config_manager):
        super().__init__(player1, player2, db_manager, config_manager)
        self.board = XiangqiBoard()

    # ----- turn helpers -----
    def current_color(self):
        return RED if len(self.move_tokens) % 2 == 0 else BLACK

    def current_player(self):
        return self.player1 if self.current_color() == RED else self.player2

    @staticmethod
    def _move_text(fr, fc, tr, tc):
        return f"{chr(ord('a') + fc)}{fr}-{chr(ord('a') + tc)}{tr}"

    def _parse_move(self, text):
        if not isinstance(text, str):
            return None
        match = self.MOVE_RE.match(text.strip().lower())
        if not match:
            return None
        fc = ord(match.group(1)) - ord("a")
        fr = int(match.group(2))
        tc = ord(match.group(3)) - ord("a")
        tr = int(match.group(4))
        if not (0 <= fr < ROWS and 0 <= tr < ROWS and 0 <= fc < COLS and 0 <= tc < COLS):
            return None
        return fr, fc, tr, tc

    # ----- movement rules -----
    def _count_between(self, fr, fc, tr, tc):
        count = 0
        if fr == tr:
            step = 1 if tc > fc else -1
            for c in range(fc + step, tc, step):
                if self.board.get_piece(fr, c) is not None:
                    count += 1
        else:
            step = 1 if tr > fr else -1
            for r in range(fr + step, tr, step):
                if self.board.get_piece(r, fc) is not None:
                    count += 1
        return count

    def _is_pattern_move(self, fr, fc, tr, tc):
        """Movement-pattern check only (no check, king-facing or turn rules)."""
        if not (self.board.is_inside(fr, fc) and self.board.is_inside(tr, tc)):
            return False
        if (fr, fc) == (tr, tc):
            return False
        piece = self.board.get_piece(fr, fc)
        if piece is None:
            return False
        target = self.board.get_piece(tr, tc)
        color = piece_color(piece)
        if target is not None and piece_color(target) == color:
            return False

        dr = tr - fr
        dc = tc - fc
        adr = abs(dr)
        adc = abs(dc)
        kind = piece.upper()

        if kind == "K":
            return in_palace(tr, tc, color) and adr + adc == 1
        if kind == "A":
            return in_palace(tr, tc, color) and adr == 1 and adc == 1
        if kind == "E":
            if adr != 2 or adc != 2:
                return False
            if (color == RED and tr < 5) or (color == BLACK and tr > 4):
                return False
            return self.board.get_piece(fr + dr // 2, fc + dc // 2) is None
        if kind == "H":
            if adr == 2 and adc == 1:
                leg = (fr + dr // 2, fc)
            elif adr == 1 and adc == 2:
                leg = (fr, fc + dc // 2)
            else:
                return False
            return self.board.get_piece(leg[0], leg[1]) is None
        if kind == "R":
            if dr != 0 and dc != 0:
                return False
            return self._count_between(fr, fc, tr, tc) == 0
        if kind == "C":
            if dr != 0 and dc != 0:
                return False
            between = self._count_between(fr, fc, tr, tc)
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

    # ----- check and king-facing rules -----
    def _find_king(self, color):
        letter = "K" if color == RED else "k"
        for r in range(ROWS):
            for c in range(COLS):
                if self.board.get_piece(r, c) == letter:
                    return r, c
        return None

    def _kings_face(self):
        red = self._find_king(RED)
        black = self._find_king(BLACK)
        if red is None or black is None or red[1] != black[1]:
            return False
        return self._count_between(red[0], red[1], black[0], black[1]) == 0

    def _is_attacked(self, row, col, by_color):
        for r in range(ROWS):
            for c in range(COLS):
                piece = self.board.get_piece(r, c)
                if piece is not None and piece_color(piece) == by_color:
                    if self._is_pattern_move(r, c, row, col):
                        return True
        return False

    def _own_king_exposed(self, color):
        king = self._find_king(color)
        if king is None:
            return False
        if self._kings_face():
            return True
        return self._is_attacked(king[0], king[1], opposite(color))

    def _simulate(self, move):
        fr, fc, tr, tc = move
        piece = self.board.get_piece(fr, fc)
        captured = self.board.get_piece(tr, tc)
        self.board.place_piece(tr, tc, piece)
        self.board.place_piece(fr, fc, None)
        return piece, captured

    def _unsimulate(self, move, piece, captured):
        fr, fc, tr, tc = move
        self.board.place_piece(fr, fc, piece)
        self.board.place_piece(tr, tc, captured)

    def _is_valid_move(self, fr, fc, tr, tc):
        """Full move validity: movement pattern plus king-facing and self-check rules."""
        if not self._is_pattern_move(fr, fc, tr, tc):
            return False
        move = (fr, fc, tr, tc)
        piece, captured = self._simulate(move)
        try:
            return not self._own_king_exposed(piece_color(piece))
        finally:
            self._unsimulate(move, piece, captured)

    def _is_legal_move(self, fr, fc, tr, tc):
        return self._is_valid_move(fr, fc, tr, tc)

    def _legal_moves(self, color):
        moves = []
        for r in range(ROWS):
            for c in range(COLS):
                piece = self.board.get_piece(r, c)
                if piece is None or piece_color(piece) != color:
                    continue
                for tr in range(ROWS):
                    for tc in range(COLS):
                        if self._is_legal_move(r, c, tr, tc):
                            moves.append((r, c, tr, tc))
        return moves

    def has_legal_moves(self, color):
        for r in range(ROWS):
            for c in range(COLS):
                piece = self.board.get_piece(r, c)
                if piece is None or piece_color(piece) != color:
                    continue
                for tr in range(ROWS):
                    for tc in range(COLS):
                        if self._is_legal_move(r, c, tr, tc):
                            return True
        return False

    # ----- applying moves -----
    def _apply(self, fr, fc, tr, tc, record=True):
        if not self._is_legal_move(fr, fc, tr, tc):
            return False
        mover = self.current_player()
        mover_color = self.current_color()
        _piece, captured = self._simulate((fr, fc, tr, tc))
        self.move_tokens.append(self._move_text(fr, fc, tr, tc))
        if captured in ("K", "k"):
            self._finish(mover, "擒获对方主帅")
            return True
        if not self.has_legal_moves(opposite(mover_color)):
            self._finish(mover, "对方无子可动（困毙）")
            return True
        if record:
            self._cache_if_due()
        return True

    # ----- minimax tips (advisory only; never used for AI play) -----
    def _evaluate(self, root_color):
        score = 0
        for r in range(ROWS):
            for c in range(COLS):
                piece = self.board.get_piece(r, c)
                if piece is None:
                    continue
                value = PIECE_VALUES[piece.upper()]
                if piece.upper() == "P":
                    crossed = r <= 4 if piece.isupper() else r >= 5
                    if crossed:
                        value += 50
                score += value if piece_color(piece) == root_color else -value
        return score

    def _minimax(self, depth, root_color, to_move):
        moves = self._legal_moves(to_move)
        if not moves:
            return -WIN_SCORE if to_move == root_color else WIN_SCORE
        if depth == 0:
            return self._evaluate(root_color)
        scores = []
        for move in moves:
            piece, captured = self._simulate(move)
            if captured in ("K", "k"):
                score = WIN_SCORE if to_move == root_color else -WIN_SCORE
            else:
                score = self._minimax(depth - 1, root_color, opposite(to_move))
            self._unsimulate(move, piece, captured)
            scores.append(score)
        return max(scores) if to_move == root_color else min(scores)

    def suggest_move(self, depth=2):
        """Return an EvaluationResult-like dict with the best advisory move, or None."""
        color = self.current_color()
        best_move = None
        best_score = None
        for move in self._legal_moves(color):
            piece, captured = self._simulate(move)
            if captured in ("K", "k"):
                score = WIN_SCORE
            else:
                score = self._minimax(depth - 1, color, opposite(color))
            self._unsimulate(move, piece, captured)
            if best_score is None or score > best_score:
                best_score = score
                best_move = move
        if best_move is None:
            return None
        fr, fc, tr, tc = best_move
        return {
            "score": float(best_score),
            "suggestedMove": self._move_text(fr, fc, tr, tc),
            "evaluatedAt": time.time(),
        }

    # ----- game flow -----
    def start(self):
        self._start_record()
        return self._run()

    def resume(self, game_id, move_tokens):
        self.game_id = game_id
        for token in move_tokens:
            parsed = self._parse_move(token)
            if parsed is None or not self._apply(*parsed, record=False):
                raise ValueError(f"无法恢复对局，非法走法: {token}")
        self._log("resume", "对局已恢复")
        return self._run()

    def _run(self):
        result = self._play_loop()
        if result == "finished":
            print(self.board.render(self._display_style()))
            self._announce_winner()
        return result

    def _play_loop(self):
        while not self.finished:
            print(self.board.render(self._display_style()))
            color = self.current_color()
            label = "红方" if color == RED else "黑方"
            print(f"第 {len(self.move_tokens) + 1} 手  {label}  {self.current_player().name}")
            text = input("请输入走法(如 e3-e4)，或输入 help 查看命令: ").strip()
            if self._handle_command(text) == "suspend":
                return "suspended"
        return "finished"

    def _handle_command(self, text):
        lowered = text.lower()
        if lowered in ("q", "quit", "exit", "save"):
            self._cache()
            self._log("suspend", "玩家暂停对局")
            print("对局已保存，可通过「继续对局」恢复。")
            return "suspend"
        if lowered in ("f", "forfeit", "resign"):
            loser = self.current_player()
            self._log("forfeit", f"{loser.name} 认输")
            self._finish(self.opponent_of(loser), "认输")
            return None
        if lowered in ("h", "help"):
            print(HELP_TEXT)
            return None
        if lowered == "tip":
            suggestion = self.suggest_move()
            if suggestion is None:
                print("当前没有可用的走法提示。")
            else:
                print(f"参考走法：{suggestion['suggestedMove']}（评估分 {suggestion['score']:.0f}）")
            return None
        if lowered in ("u", "undo"):
            print("象棋不支持悔棋。")
            return None

        parsed = self._parse_move(text)
        if parsed is None:
            print("走法格式错误：请输入如 e3-e4 的走法（列a-i，行0-9）。")
            return None
        fr, fc, tr, tc = parsed
        piece = self.board.get_piece(fr, fc)
        if piece is None or piece_color(piece) != self.current_color():
            print("起点没有属于你的棋子。")
            return None
        if not self._is_pattern_move(fr, fc, tr, tc):
            print(f"该走法不符合「{PIECE_NAMES[piece]}」的走子规则。")
            return None
        if not self._is_valid_move(fr, fc, tr, tc):
            print("该走法会导致己方将帅被将军或双方王见面。")
            return None

        mover_color = self.current_color()
        self._apply(fr, fc, tr, tc)
        if not self.finished:
            king = self._find_king(opposite(mover_color))
            if king is not None and self._is_attacked(king[0], king[1], mover_color):
                print("将军！")
        return None
