"""Chinese chess (xiangqi) battle on a 9x10 board with a full move rule engine."""
import re

from game.base import BaseGame

ROWS = 10
COLS = 9
COL_LETTERS = "abcdefghi"
SEPARATORS = {"compact": "", "standard": " ", "expanded": "  "}
VALID_CODES = set("KAEHRCPkaehrcp")
PIECE_VALUES = {"A": 20, "E": 20, "H": 400, "R": 900, "C": 450, "P": 100}
MATE_SCORE = 100000
INF = float("inf")
MOVE_RE = re.compile(r"^\s*([a-i])(\d)\s*-?\s*([a-i])(\d)\s*$", re.IGNORECASE)

HELP_TEXT = (
    "命令说明:\n"
    "  走子: 输入如 'e3 e4' 或 'e3-e4'（列 a-i，行 0-9，0 为黑方底线，9 为红方底线）\n"
    "  undo:    撤销上一步（仅一步）\n"
    "  tip:     使用极小化极大搜索给出推荐走法（仅提示）\n"
    "  review:  查看最近 10 步的局面评估\n"
    "  forfeit: 认输\n"
    "  quit:    保存并返回主菜单\n"
    "  大写字母为红方，小写字母为黑方；K 将帅 A 士仕 E 象相 H 马 R 车 C 炮 P 兵"
)


# ---------------------------------------------------------------- rules
def is_red(piece):
    return piece.isupper()


def in_bounds(row, col):
    return 0 <= row < ROWS and 0 <= col < COLS


def in_palace(row, col, red):
    if not (3 <= col <= 5):
        return False
    return (7 <= row <= 9) if red else (0 <= row <= 2)


def count_between(grid, fr, fc, tr, tc):
    """Count pieces strictly between two squares on the same row or column."""
    count = 0
    if fr == tr:
        step = 1 if tc > fc else -1
        for c in range(fc + step, tc, step):
            if grid[fr][c] is not None:
                count += 1
    else:
        step = 1 if tr > fr else -1
        for r in range(fr + step, tr, step):
            if grid[r][fc] is not None:
                count += 1
    return count


def pattern_ok(grid, fr, fc, tr, tc):
    """Movement pattern check of the piece at (fr, fc) toward (tr, tc).
    Ignores own-colour occupation of the target and self-check."""
    piece = grid[fr][fc]
    red = is_red(piece)
    kind = piece.upper()
    dr = tr - fr
    dc = tc - fc
    adr, adc = abs(dr), abs(dc)

    if kind == "K":
        return adr + adc == 1 and in_palace(tr, tc, red)
    if kind == "A":
        return adr == 1 and adc == 1 and in_palace(tr, tc, red)
    if kind == "E":
        if adr != 2 or adc != 2:
            return False
        if red and tr < 5:
            return False
        if not red and tr > 4:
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
        if fr != tr and fc != tc:
            return False
        return count_between(grid, fr, fc, tr, tc) == 0
    if kind == "C":
        if fr != tr and fc != tc:
            return False
        between = count_between(grid, fr, fc, tr, tc)
        if grid[tr][tc] is None:
            return between == 0
        return between == 1
    if kind == "P":
        forward = -1 if red else 1
        crossed = (red and fr <= 4) or ((not red) and fr >= 5)
        if dr == forward and dc == 0:
            return True
        if crossed and dr == 0 and adc == 1:
            return True
        return False
    return False


def find_king(grid, red):
    target = "K" if red else "k"
    for r in range(ROWS):
        for c in range(COLS):
            if grid[r][c] == target:
                return r, c
    return None


def kings_face(grid):
    red_king = find_king(grid, True)
    black_king = find_king(grid, False)
    if red_king is None or black_king is None:
        return False
    if red_king[1] != black_king[1]:
        return False
    return count_between(grid, red_king[0], red_king[1], black_king[0], black_king[1]) == 0


def in_check(grid, red):
    king = find_king(grid, red)
    if king is None:
        # No king on the board: there is nothing to be checkmated or attacked.
        return False
    if kings_face(grid):
        return True
    kr, kc = king
    for r in range(ROWS):
        for c in range(COLS):
            piece = grid[r][c]
            if piece is not None and is_red(piece) != red and pattern_ok(grid, r, c, kr, kc):
                return True
    return False


def is_legal_move(grid, fr, fc, tr, tc):
    if not (in_bounds(fr, fc) and in_bounds(tr, tc)):
        return False
    if (fr, fc) == (tr, tc):
        return False
    piece = grid[fr][fc]
    if piece is None:
        return False
    red = is_red(piece)
    target = grid[tr][tc]
    if target is not None and is_red(target) == red:
        return False
    if not pattern_ok(grid, fr, fc, tr, tc):
        return False
    new_grid = [row[:] for row in grid]
    new_grid[tr][tc] = piece
    new_grid[fr][fc] = None
    return not in_check(new_grid, red)


def pseudo_moves(grid, red):
    moves = []
    for r in range(ROWS):
        for c in range(COLS):
            piece = grid[r][c]
            if piece is None or is_red(piece) != red:
                continue
            for tr in range(ROWS):
                for tc in range(COLS):
                    if (tr, tc) == (r, c):
                        continue
                    target = grid[tr][tc]
                    if target is not None and is_red(target) == red:
                        continue
                    if pattern_ok(grid, r, c, tr, tc):
                        moves.append((r, c, tr, tc))
    return moves


def legal_moves(grid, red):
    return [m for m in pseudo_moves(grid, red) if is_legal_move(grid, *m)]


def has_legal_moves(grid, red):
    return any(is_legal_move(grid, *m) for m in pseudo_moves(grid, red))


def apply_copy(grid, move):
    fr, fc, tr, tc = move
    new_grid = [row[:] for row in grid]
    new_grid[tr][tc] = new_grid[fr][fc]
    new_grid[fr][fc] = None
    return new_grid


def evaluate(grid):
    """Static evaluation from Red's perspective (positive favours Red)."""
    score = 0
    red_king = False
    black_king = False
    for r in range(ROWS):
        for c in range(COLS):
            piece = grid[r][c]
            if piece is None:
                continue
            kind = piece.upper()
            red = is_red(piece)
            if kind == "K":
                if red:
                    red_king = True
                else:
                    black_king = True
                continue
            value = PIECE_VALUES[kind]
            if kind == "P":
                if red and r <= 4:
                    value += 30
                if (not red) and r >= 5:
                    value += 30
            value += 3 * (4 - abs(c - 4))
            score += value if red else -value
    if not red_king:
        return -MATE_SCORE
    if not black_king:
        return MATE_SCORE
    return score


def minimax(grid, depth, red_to_move, alpha, beta):
    if depth == 0:
        return evaluate(grid)
    moves = pseudo_moves(grid, red_to_move)
    if not moves:
        return -MATE_SCORE if red_to_move else MATE_SCORE
    if red_to_move:
        best = -INF
        for move in moves:
            value = minimax(apply_copy(grid, move), depth - 1, False, alpha, beta)
            best = max(best, value)
            alpha = max(alpha, best)
            if alpha >= beta:
                break
        return best
    best = INF
    for move in moves:
        value = minimax(apply_copy(grid, move), depth - 1, True, alpha, beta)
        best = min(best, value)
        beta = min(beta, best)
        if alpha >= beta:
            break
    return best


# ---------------------------------------------------------------- board
class XiangqiBoard:
    def __init__(self, setup=True):
        self.grid = [[None] * COLS for _ in range(ROWS)]
        if setup:
            self.setup_initial()

    def setup_initial(self):
        back = ["R", "H", "E", "A", "K", "A", "E", "H", "R"]
        for c, code in enumerate(back):
            self.grid[0][c] = code.lower()
            self.grid[9][c] = code
        self.grid[2][1] = "c"
        self.grid[2][7] = "c"
        self.grid[7][1] = "C"
        self.grid[7][7] = "C"
        for c in (0, 2, 4, 6, 8):
            self.grid[3][c] = "p"
            self.grid[6][c] = "P"

    def get_piece(self, row, col):
        return self.grid[row][col]

    def place_piece(self, row, col, piece):
        if piece is not None and piece not in VALID_CODES:
            raise ValueError(f"invalid piece code: {piece}")
        self.grid[row][col] = piece

    def render(self, style="standard"):
        sep = SEPARATORS.get(style, " ")
        lines = ["   " + sep.join(COL_LETTERS)]
        for r in range(ROWS):
            cells = sep.join(self.grid[r][c] if self.grid[r][c] else "." for c in range(COLS))
            lines.append(f"{r:>2} {cells}")
            if style == "expanded" and r == 4:
                lines.append("   ~ 楚 河 ~ ~ 汉 界 ~")
        return "\n".join(lines)


# ----------------------------------------------------------------- game
class XiangqiGame(BaseGame):
    GAME_TYPE = "xiangqi"
    GAME_NAME = "中国象棋"

    def __init__(self, player1, player2, db_manager, config_manager):
        super().__init__(player1, player2, db_manager, config_manager)
        self.board = XiangqiBoard()

    # ----------------------------------------------------------- helpers
    def _is_red_player(self, player):
        return player.player_id == self.player1.player_id

    def _is_red_turn(self):
        return self._is_red_player(self.current_player)

    @staticmethod
    def _position_text(fr, fc, tr, tc):
        return f"{COL_LETTERS[fc]}{fr}-{COL_LETTERS[tc]}{tr}"

    @staticmethod
    def _parse_move(text):
        if not isinstance(text, str):
            return None
        match = MOVE_RE.match(text)
        if not match:
            return None
        fc = COL_LETTERS.index(match.group(1).lower())
        fr = int(match.group(2))
        tc = COL_LETTERS.index(match.group(3).lower())
        tr = int(match.group(4))
        return fr, fc, tr, tc

    def _is_valid_move(self, from_row, from_col, to_row, to_col):
        return is_legal_move(self.board.grid, from_row, from_col, to_row, to_col)

    def _apply(self, fr, fc, tr, tc):
        grid = self.board.grid
        piece = grid[fr][fc]
        captured = grid[tr][tc]
        self.board.place_piece(tr, tc, piece)
        self.board.place_piece(fr, fc, None)
        entry = {
            "player_id": self.current_player.player_id,
            "position": self._position_text(fr, fc, tr, tc),
            "from": (fr, fc),
            "to": (tr, tc),
            "piece": piece,
            "captured": captured,
            "score": evaluate(self.board.grid),
        }
        self.history.append(entry)
        return entry

    # ----------------------------------------------------------- actions
    def make_move(self, fr, fc, tr, tc):
        if self.finished:
            return "对局已结束。"
        piece = self.board.get_piece(fr, fc)
        if piece is None:
            return "起点没有棋子。"
        red_turn = self._is_red_turn()
        if is_red(piece) != red_turn:
            return f"这不是你的棋子（当前轮到{'红方' if red_turn else '黑方'}）。"
        if not self._is_valid_move(fr, fc, tr, tc):
            return "走法不符合该棋子的走子规则，或会导致己方将帅被将军。"
        mover = self.current_player
        pos = self._position_text(fr, fc, tr, tc)
        entry = self._apply(fr, fc, tr, tc)
        self.current_player = self._opponent(mover)
        self._undo_available = True
        self._record_operation(f"{mover.name} 走子 {pos}")
        messages = [f"{mover.name} 走子 {pos}"]
        next_red = not red_turn
        if entry["captured"] is not None and entry["captured"].upper() == "K":
            self._finish(mover, "吃掉对方将帅")
            messages.append(f"{mover.name} 获得胜利！")
        elif not has_legal_moves(self.board.grid, next_red):
            self._finish(mover, "对方困毙（无子可动）")
            messages.append(f"对方无子可动，{mover.name} 获得胜利！")
        elif in_check(self.board.grid, next_red):
            messages.append("将军！")
        self._after_change()
        self._sync_config()
        return "\n".join(messages)

    def _revert(self, entry):
        fr, fc = entry["from"]
        tr, tc = entry["to"]
        self.board.place_piece(fr, fc, entry["piece"])
        self.board.place_piece(tr, tc, entry["captured"])

    def _replay_move(self, player_id, position):
        parsed = self._parse_move(position)
        if parsed is None:
            return
        fr, fc, tr, tc = parsed
        if self.board.get_piece(fr, fc) is None:
            return
        self.current_player = self._player_by_id(player_id)
        self._apply(fr, fc, tr, tc)
        self.current_player = self._opponent(self.current_player)

    def tip(self):
        """Suggest a move with a 2-ply minimax search (advisory only)."""
        if self.finished:
            return "对局已结束。"
        red = self._is_red_turn()
        grid = self.board.grid
        moves = legal_moves(grid, red)
        if not moves:
            return "当前没有可用走法。"
        best_move = None
        best_score = None
        for move in moves:
            score = minimax(apply_copy(grid, move), 1, not red, -INF, INF)
            if best_move is None or (red and score > best_score) or ((not red) and score < best_score):
                best_move, best_score = move, score
        pos = self._position_text(*best_move)
        return f"推荐走法: {pos}（局面评估 {best_score:+.0f}，基于 2 层极小化极大搜索，仅供参考）"

    def review(self):
        """Show static evaluation of the last 10 moves."""
        if not self.history:
            return "暂无走子记录。"
        start = max(0, len(self.history) - 10)
        lines = ["最近走子评估（正值对红方有利）:"]
        for idx in range(start, len(self.history)):
            entry = self.history[idx]
            player = self._player_by_id(entry["player_id"])
            lines.append(f"  第{idx + 1:>3}步 {player.name:<10} {entry['position']}  评估 {entry['score']:+d}")
        return "\n".join(lines)

    # ----------------------------------------------------------- display
    def show(self):
        style = self.config.get_board_style()
        print()
        print(self.board.render(style))
        red_turn = self._is_red_turn()
        side = "红方" if red_turn else "黑方"
        print(f"第 {len(self.history) + 1} 手 | 当前回合: {self.current_player.name}（{side}）")
        if in_check(self.board.grid, red_turn):
            print("【提示】当前处于被将军状态。")

    def _prompt(self):
        return "走法 > "

    def handle_command(self, text):
        text = (text or "").strip()
        if not text:
            return ""
        lowered = text.lower()
        if lowered in ("quit", "q", "exit", "save"):
            self.suspended = True
            self._sync_config()
            return "对局已保存，返回主菜单。"
        if lowered in ("undo", "u"):
            return self.undo()
        if lowered in ("forfeit", "resign", "giveup"):
            return self.forfeit()
        if lowered in ("help", "h", "?"):
            return HELP_TEXT
        if lowered in ("tip", "t"):
            return self.tip()
        if lowered in ("review", "rv"):
            return self.review()
        parsed = self._parse_move(text)
        if parsed is None:
            return "输入无效：请使用如 'e3 e4' 的走法格式，或输入 help 查看命令。"
        return self.make_move(*parsed)
