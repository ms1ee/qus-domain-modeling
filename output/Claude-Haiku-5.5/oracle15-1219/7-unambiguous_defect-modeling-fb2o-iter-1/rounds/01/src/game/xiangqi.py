"""Chinese chess (xiangqi) rules engine, minimax tips and battle interaction."""

import time

from data.cache import BattleCache
from game.move_codec import (
    COL_LETTERS_XIANGQI,
    XIANGQI_COLS,
    XIANGQI_ROWS,
    parse_xiangqi_move_text,
    parse_xiangqi_token,
    xiangqi_move_text,
    xiangqi_token,
)
from utils.config import DEFAULT_DISPLAY_STYLE, DISPLAY_SEPARATORS

GAME_TYPE = "xiangqi"
ROWS = XIANGQI_ROWS
COLS = XIANGQI_COLS
EMPTY_SYMBOL = "+"
VALID_PIECE_CODES = frozenset("KAEHRCPkaehrcp")
RED_NAMES = {"K": "帅", "A": "仕", "E": "相", "H": "马", "R": "车", "C": "炮", "P": "兵"}
BLACK_NAMES = {"K": "将", "A": "士", "E": "象", "H": "马", "R": "车", "C": "炮", "P": "卒"}
PIECE_VALUES = {"K": 5000, "A": 20, "E": 20, "H": 40, "R": 90, "C": 45, "P": 10}
CROSSED_RIVER_BONUS = 15
INF = 10 ** 9
ENDGAME_PIECE_LIMIT = 10
TIP_SEARCH_DEPTH = 2

HELP_TEXT = (
    "可用指令:\n"
    "  走法    : 起点列字母+行号+终点列字母+行号，例如 b2e2（列A-I，行0-9，0为黑方底线）\n"
    "  提示    : 残局阶段(棋子数<=10)使用极小化极大算法给出走法建议\n"
    "  求和    : 向对方提出和棋\n"
    "  认输    : 当前行动方认输\n"
    "  保存退出: 保存当前进度并返回主菜单\n"
)


def is_red(piece):
    return piece is not None and piece.isupper()


def is_black(piece):
    return piece is not None and piece.islower()


def in_palace(row, col, red):
    if not 3 <= col <= 5:
        return False
    return 7 <= row <= 9 if red else 0 <= row <= 2


def piece_name(piece):
    if piece is None:
        return ""
    names = RED_NAMES if is_red(piece) else BLACK_NAMES
    return names[piece.upper()]


class XiangqiBoard:
    """10x9 board. grid[row][col] holds a piece code or None.

    Row 0 is Black's back rank, row 9 is Red's back rank.
    Uppercase codes are Red, lowercase are Black.
    """

    def __init__(self, display_style=DEFAULT_DISPLAY_STYLE):
        self.rows = ROWS
        self.columns = COLS
        self.display_style = display_style
        self.grid = [[None] * COLS for _ in range(ROWS)]
        self.setup_initial_layout()

    def setup_initial_layout(self):
        self.grid = [[None] * COLS for _ in range(ROWS)]
        back_rank = "RHEAKAEHR"
        for col, code in enumerate(back_rank):
            self.grid[0][col] = code.lower()
            self.grid[9][col] = code
        for col in (1, 7):
            self.grid[2][col] = "c"
            self.grid[7][col] = "C"
        for col in (0, 2, 4, 6, 8):
            self.grid[3][col] = "p"
            self.grid[6][col] = "P"

    def in_bounds(self, row, col):
        return 0 <= row < ROWS and 0 <= col < COLS

    def get_piece(self, row, col):
        return self.grid[row][col]

    def place_piece(self, row, col, piece):
        """Place a piece code; piece None clears the cell."""
        if not self.in_bounds(row, col):
            raise ValueError(f"position out of bounds: ({row}, {col})")
        if piece is None:
            self.grid[row][col] = None
            return
        if not isinstance(piece, str) or len(piece) != 1 or piece not in VALID_PIECE_CODES:
            raise ValueError(f"unknown piece code: {piece!r}")
        self.grid[row][col] = piece

    def find_king(self, red):
        code = "K" if red else "k"
        for r in range(ROWS):
            for c in range(COLS):
                if self.grid[r][c] == code:
                    return r, c
        return None

    def render(self):
        separator = DISPLAY_SEPARATORS.get(self.display_style, " ")
        lines = ["   " + separator.join(COL_LETTERS_XIANGQI)]
        for r in range(ROWS):
            cells = [self.grid[r][c] or EMPTY_SYMBOL for c in range(COLS)]
            lines.append(f"{r:>2} " + separator.join(cells))
            if r == 4:
                lines.append("   ~~~~~~~~ 楚 河 ~~~~ 汉 界 ~~~~~~~~")
        return "\n".join(lines)


def _find_king_in(grid, red):
    code = "K" if red else "k"
    for r in range(ROWS):
        for c in range(COLS):
            if grid[r][c] == code:
                return r, c
    return None


class XiangqiGame:
    """A two-player xiangqi battle. Player1 plays Red and moves first."""

    GAME_TYPE = GAME_TYPE

    def __init__(self, player1, player2, db_manager, config_manager):
        self.player1 = player1
        self.player2 = player2
        self.players = (player1, player2)
        self.db_manager = db_manager
        self.config_manager = config_manager
        style = getattr(config_manager, "display_style", DEFAULT_DISPLAY_STYLE)
        self.board = XiangqiBoard(display_style=style)
        self.current_index = 0          # 0 -> player1 (Red), 1 -> player2 (Black)
        self.move_history = []          # dicts: from_row, from_col, to_row, to_col, player_index, captured
        self.game_id = None
        self.cache = None
        self.started_at = None
        self.finished = False
        self.winner_index = None
        self.result_detail = ""
        self.forfeited = False

    # ----- state helpers -----
    def current_is_red(self):
        return self.current_index == 0

    def sequence_string(self):
        return " ".join(
            xiangqi_token(m["from_row"], m["from_col"], m["to_row"], m["to_col"])
            for m in self.move_history
        )

    def _log(self, action, description):
        if self.game_id is not None:
            self.db_manager.add_operation_log(self.game_id, action, description)

    # ----- lifecycle -----
    def start(self):
        if self.game_id is not None:
            return
        self.started_at = time.time()
        self.game_id = self.db_manager.create_game_record(
            GAME_TYPE, self.player1.player_id, self.player2.player_id, self.started_at
        )
        self.cache = BattleCache(self.db_manager, self.game_id)
        self._log("start", f"对局开始：{self.player1.name}(红) vs {self.player2.name}(黑)")

    def resume(self, game_id, move_tokens):
        if self.game_id is not None:
            raise RuntimeError("game already started")
        self.game_id = game_id
        self.started_at = time.time()
        self.cache = BattleCache(self.db_manager, game_id)
        for token in move_tokens:
            parsed = parse_xiangqi_token(token)
            if parsed is None or not self._is_valid_move(*parsed):
                raise ValueError(f"非法的历史走法记录: {token}")
            self._apply_move(*parsed)
        self._log("resume", f"从缓存恢复对局，已走 {len(self.move_history)} 手")

    def suspend(self):
        if self.cache is not None and not self.finished:
            self.cache.flush(len(self.move_history), self.sequence_string())

    # ----- rule engine -----
    @staticmethod
    def _count_between(grid, fr, fc, tr, tc):
        """Count pieces strictly between two squares on the same rank or file."""
        sr = (tr > fr) - (tr < fr)
        sc = (tc > fc) - (tc < fc)
        r, c = fr + sr, fc + sc
        count = 0
        while (r, c) != (tr, tc):
            if grid[r][c] is not None:
                count += 1
            r += sr
            c += sc
        return count

    def _piece_move_ok(self, grid, fr, fc, tr, tc):
        """Movement and capture pattern of a piece, ignoring self-check."""
        if not (0 <= fr < ROWS and 0 <= fc < COLS and 0 <= tr < ROWS and 0 <= tc < COLS):
            return False
        piece = grid[fr][fc]
        if piece is None or (fr, fc) == (tr, tc):
            return False
        target = grid[tr][tc]
        red = is_red(piece)
        if target is not None and is_red(target) == red:
            return False

        dr, dc = tr - fr, tc - fc
        adr, adc = abs(dr), abs(dc)
        kind = piece.upper()

        if kind == "K":
            return in_palace(tr, tc, red) and adr + adc == 1
        if kind == "A":
            return in_palace(tr, tc, red) and adr == 1 and adc == 1
        if kind == "E":
            if adr != 2 or adc != 2:
                return False
            if (red and tr < 5) or (not red and tr > 4):
                return False  # elephants may not cross the river
            return grid[fr + dr // 2][fc + dc // 2] is None  # blocked eye
        if kind == "H":
            if (adr, adc) == (2, 1):
                leg_r, leg_c = fr + dr // 2, fc
            elif (adr, adc) == (1, 2):
                leg_r, leg_c = fr, fc + dc // 2
            else:
                return False
            return grid[leg_r][leg_c] is None  # hobbled horse
        if kind == "R":
            if dr and dc:
                return False
            return self._count_between(grid, fr, fc, tr, tc) == 0
        if kind == "C":
            if dr and dc:
                return False
            between = self._count_between(grid, fr, fc, tr, tc)
            if target is None:
                return between == 0
            return between == 1  # cannon capture needs a screen
        if kind == "P":
            if adr + adc != 1:
                return False
            forward = -1 if red else 1
            if dr == forward and dc == 0:
                return True
            crossed = (red and fr <= 4) or (not red and fr >= 5)
            return crossed and dr == 0 and adc == 1
        return False

    def _kings_face(self, grid):
        """Flying-general rule: the two kings may not face each other on an open file."""
        red_king = _find_king_in(grid, True)
        black_king = _find_king_in(grid, False)
        if red_king is None or black_king is None:
            return False
        if red_king[1] != black_king[1]:
            return False
        low, high = sorted((red_king[0], black_king[0]))
        for r in range(low + 1, high):
            if grid[r][red_king[1]] is not None:
                return False
        return True

    def _is_in_check(self, grid, red):
        king = _find_king_in(grid, red)
        if king is None:
            return True
        kr, kc = king
        for r in range(ROWS):
            for c in range(COLS):
                piece = grid[r][c]
                if piece is None or is_red(piece) == red:
                    continue
                if self._piece_move_ok(grid, r, c, kr, kc):
                    return True
        return False

    def _is_legal_on(self, grid, fr, fc, tr, tc):
        if not self._piece_move_ok(grid, fr, fc, tr, tc):
            return False
        piece = grid[fr][fc]
        red = is_red(piece)
        simulated = [row[:] for row in grid]
        simulated[tr][tc] = piece
        simulated[fr][fc] = None
        if self._kings_face(simulated):
            return False
        return not self._is_in_check(simulated, red)

    def _is_valid_move(self, from_row, from_col, to_row, to_col):
        return self._is_legal_on(self.board.grid, from_row, from_col, to_row, to_col)

    def _legal_moves_on(self, grid, red):
        moves = []
        for r in range(ROWS):
            for c in range(COLS):
                piece = grid[r][c]
                if piece is None or is_red(piece) != red:
                    continue
                for tr in range(ROWS):
                    for tc in range(COLS):
                        if self._is_legal_on(grid, r, c, tr, tc):
                            moves.append((r, c, tr, tc))
        return moves

    def get_legal_moves(self, red=None):
        if red is None:
            red = self.current_is_red()
        return self._legal_moves_on(self.board.grid, red)

    # ----- minimax tips -----
    def _evaluate(self, grid):
        """Material plus crossed-river soldier bonus; positive favours Red."""
        score = 0
        for r in range(ROWS):
            for c in range(COLS):
                piece = grid[r][c]
                if piece is None:
                    continue
                kind = piece.upper()
                value = PIECE_VALUES[kind]
                red = is_red(piece)
                if kind == "P" and ((red and r <= 4) or (not red and r >= 5)):
                    value += CROSSED_RIVER_BONUS
                score += value if red else -value
        return score

    @staticmethod
    def _apply_on_copy(grid, fr, fc, tr, tc):
        child = [row[:] for row in grid]
        child[tr][tc] = child[fr][fc]
        child[fr][fc] = None
        return child

    def _minimax(self, grid, depth, red_to_move):
        if depth == 0:
            return self._evaluate(grid)
        moves = self._legal_moves_on(grid, red_to_move)
        if not moves:
            # No legal move: the side to move is checkmated or stalemated and loses.
            return -INF if red_to_move else INF
        if red_to_move:
            best = -INF
            for fr, fc, tr, tc in moves:
                child = self._apply_on_copy(grid, fr, fc, tr, tc)
                best = max(best, self._minimax(child, depth - 1, False))
            return best
        best = INF
        for fr, fc, tr, tc in moves:
            child = self._apply_on_copy(grid, fr, fc, tr, tc)
            best = min(best, self._minimax(child, depth - 1, True))
        return best

    def get_tip(self):
        """Minimax suggestion, only offered in the endgame phase. Returns (move or None, text)."""
        grid = self.board.grid
        piece_total = sum(1 for row in grid for piece in row if piece is not None)
        if piece_total > ENDGAME_PIECE_LIMIT:
            return None, f"提示功能仅在残局阶段开放（棋盘棋子数不超过 {ENDGAME_PIECE_LIMIT} 枚，当前 {piece_total} 枚）。"
        red = self.current_is_red()
        moves = self._legal_moves_on(grid, red)
        if not moves:
            return None, "当前没有合法走法。"
        best_move = None
        best_score = None
        for fr, fc, tr, tc in moves:
            child = self._apply_on_copy(grid, fr, fc, tr, tc)
            score = self._minimax(child, TIP_SEARCH_DEPTH - 1, not red)
            if best_move is None or (red and score > best_score) or (not red and score < best_score):
                best_move = (fr, fc, tr, tc)
                best_score = score
        text = f"建议走法: {xiangqi_move_text(*best_move)}（评估分 {best_score}，正值有利红方）"
        return best_move, text

    # ----- moves -----
    def _apply_move(self, fr, fc, tr, tc):
        mover = self.current_index
        piece = self.board.get_piece(fr, fc)
        captured = self.board.get_piece(tr, tc)
        self.board.place_piece(tr, tc, piece)
        self.board.place_piece(fr, fc, None)
        self.move_history.append({
            "from_row": fr, "from_col": fc, "to_row": tr, "to_col": tc,
            "player_index": mover, "captured": captured,
        })
        self.current_index = 1 - mover
        return mover, piece, captured

    def play_move(self, from_row, from_col, to_row, to_col):
        """Play a move for the side to move. Returns (success, message)."""
        if self.finished:
            return False, "对局已经结束。"
        if not (self.board.in_bounds(from_row, from_col) and self.board.in_bounds(to_row, to_col)):
            return False, "坐标超出棋盘范围。"
        piece = self.board.get_piece(from_row, from_col)
        if piece is None:
            return False, "起点没有棋子。"
        if is_red(piece) != self.current_is_red():
            side = "红方" if self.current_is_red() else "黑方"
            return False, f"这不是你的棋子（当前轮到{side}）。"
        if not self._is_valid_move(from_row, from_col, to_row, to_col):
            return False, "走法不合规（违反棋子走法、被将军或王见王）。"

        mover, piece, captured = self._apply_move(from_row, from_col, to_row, to_col)
        token = xiangqi_move_text(from_row, from_col, to_row, to_col)
        self._log("move", f"{self.players[mover].name} 走棋 {token}")
        self.cache.record_move(len(self.move_history), self.sequence_string())

        message = f"{self.players[mover].name} 走棋 {token}"
        if captured:
            message += f"，吃掉{piece_name(captured)}"

        red_next = self.current_is_red()
        if not self._legal_moves_on(self.board.grid, red_next):
            in_check = self._is_in_check(self.board.grid, red_next)
            detail = "将死获胜" if in_check else "困毙获胜（无子可动）"
            self._finish(mover, detail)
            return True, message + f"。{detail}，{self.players[mover].name} 获胜。"
        if self._is_in_check(self.board.grid, red_next):
            message += "，将军！"
        return True, message

    def forfeit(self, player_index=None):
        if self.finished:
            return False, "对局已结束。"
        if player_index is None:
            player_index = self.current_index
        winner = 1 - player_index
        self._finish(winner, "认输", forfeited=True)
        return True, f"{self.players[player_index].name} 认输，{self.players[winner].name} 获胜。"

    def _finish(self, winner_index, detail, forfeited=False):
        if self.finished:
            return
        self.finished = True
        self.winner_index = winner_index
        self.result_detail = detail
        self.forfeited = forfeited
        winner_id = self.players[winner_index].player_id if winner_index is not None else None
        self.db_manager.finish_game(
            self.game_id, winner_id, time.time(), len(self.move_history), self.sequence_string()
        )
        self.db_manager.set_victory_detail(self.game_id, detail, forfeited)
        self._log("finish", f"对局结束：{detail}")

    # ----- interaction -----
    def _offer_draw(self):
        opponent = self.players[1 - self.current_index]
        answer = input(f"{opponent.name} 是否同意和棋？(y/n): ").strip().lower()
        if answer in ("y", "yes", "是"):
            self._finish(None, "双方议和")
            print("双方同意和棋，对局结束。")
        else:
            print("对方拒绝和棋，对局继续。")

    def _handle_command(self, raw):
        cmd = raw.strip().lower()
        if not cmd:
            return None
        if cmd in ("保存退出", "save", "exit", "quit", "退出"):
            return "suspend"
        if cmd in ("帮助", "help", "?"):
            print(HELP_TEXT)
            return None
        if cmd in ("认输", "resign", "forfeit"):
            _, message = self.forfeit()
            print(message)
            return None
        if cmd in ("求和", "draw"):
            self._offer_draw()
            return None
        if cmd in ("提示", "tip"):
            _, text = self.get_tip()
            print(text)
            return None
        move = parse_xiangqi_move_text(raw)
        if move is None:
            print("走法格式错误：请输入如 b2e2 的格式（列 A-I，行 0-9）。")
            return None
        _, message = self.play_move(*move)
        print(message)
        return None

    def run(self):
        """Interactive battle loop. Returns 'finished' or 'suspended'."""
        if self.game_id is None:
            self.start()
        print(f"\n=== 中国象棋对局 #{self.game_id} ===")
        print(f"红方: {self.player1.name}    黑方: {self.player2.name}")
        print("输入走法(如 b2e2)，或输入: 提示 / 求和 / 认输 / 帮助 / 保存退出")
        try:
            while not self.finished:
                print(self.board.render())
                player = self.players[self.current_index]
                side = "红方" if self.current_is_red() else "黑方"
                if self._is_in_check(self.board.grid, self.current_is_red()):
                    print("（你的将帅正被将军）")
                raw = input(f"[{player.name} {side}] 请输入走法: ").strip()
                if self._handle_command(raw) == "suspend":
                    self.suspend()
                    print("对局进度已保存，可在【继续对局】中恢复。")
                    return "suspended"
            print(self.board.render())
            winner = self.players[self.winner_index] if self.winner_index is not None else None
            print(f"对局结束：{self.result_detail}" + (f"，获胜者：{winner.name}" if winner else ""))
        except KeyboardInterrupt:
            self.suspend()
            raise
        except EOFError:
            self.suspend()
            return "suspended"
        return "finished"
