"""Chinese chess (xiangqi) battle module."""

import json
import math
import re
import time

RED = "red"
BLACK = "black"
ROWS = 10
COLS = 9
PIECE_DISPLAY = {
    "K": "帥", "A": "仕", "E": "相", "H": "傌", "R": "俥", "C": "炮", "P": "兵",
    "k": "將", "a": "士", "e": "象", "h": "馬", "r": "車", "c": "砲", "p": "卒",
}
PIECE_VALUES = {"K": 10000, "A": 20, "E": 20, "H": 40, "R": 90, "C": 45, "P": 10}
GAP_BY_STYLE = {"compact": 0, "standard": 1, "expanded": 2}
MOVE_PATTERN = re.compile(r"^([a-iA-I])(\d)\s*-?\s*([a-iA-I])(\d)$")
HINT_DEPTH = 2
HINT_PIECE_LIMIT = 10
MATE_SCORE = 100000
SNAPSHOT_INTERVAL = 5
RESULT_TEXT = {
    "checkmate": "将死",
    "no_legal_moves": "无子可动",
    "forfeit": "认输",
    "king_captured": "吃将",
}


# ----- pure rule helpers (operate on a grid) ---------------------------------
def side_of(piece):
    return RED if piece.isupper() else BLACK


def other_side(side):
    return BLACK if side == RED else RED


def in_board(row, col):
    return 0 <= row < ROWS and 0 <= col < COLS


def in_palace(row, col, side):
    if not (3 <= col <= 5):
        return False
    return 7 <= row <= 9 if side == RED else 0 <= row <= 2


def on_own_half(row, side):
    return row >= 5 if side == RED else row <= 4


def count_between(grid, fr, fc, tr, tc):
    """Count pieces strictly between two squares on the same row or column."""
    count = 0
    if fr == tr:
        step = 1 if tc > fc else -1
        for c in range(fc + step, tc, step):
            if grid[fr][c] is not None:
                count += 1
    elif fc == tc:
        step = 1 if tr > fr else -1
        for r in range(fr + step, tr, step):
            if grid[r][fc] is not None:
                count += 1
    return count


def pseudo_legal(grid, fr, fc, tr, tc):
    """Movement rule check for one piece, ignoring whether the own king is left in check."""
    if not (in_board(fr, fc) and in_board(tr, tc)):
        return False
    if (fr, fc) == (tr, tc):
        return False
    piece = grid[fr][fc]
    if piece is None:
        return False
    side = side_of(piece)
    target = grid[tr][tc]
    if target is not None and side_of(target) == side:
        return False
    dr, dc = tr - fr, tc - fc
    adr, adc = abs(dr), abs(dc)
    kind = piece.upper()
    if kind == "K":
        return adr + adc == 1 and in_palace(tr, tc, side)
    if kind == "A":
        return adr == 1 and adc == 1 and in_palace(tr, tc, side)
    if kind == "E":
        if adr != 2 or adc != 2 or not on_own_half(tr, side):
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
        if dr != 0 and dc != 0:
            return False
        return count_between(grid, fr, fc, tr, tc) == 0
    if kind == "C":
        if dr != 0 and dc != 0:
            return False
        between = count_between(grid, fr, fc, tr, tc)
        return between == 0 if target is None else between == 1
    if kind == "P":
        forward = -1 if side == RED else 1
        if dr == forward and dc == 0:
            return True
        crossed = fr <= 4 if side == RED else fr >= 5
        return crossed and dr == 0 and adc == 1
    return False


def find_king(grid, side):
    king = "K" if side == RED else "k"
    for r in range(ROWS):
        for c in range(COLS):
            if grid[r][c] == king:
                return r, c
    return None


def flying_general(grid):
    red_king = find_king(grid, RED)
    black_king = find_king(grid, BLACK)
    if red_king is None or black_king is None:
        return False
    if red_king[1] != black_king[1]:
        return False
    return count_between(grid, red_king[0], red_king[1], black_king[0], black_king[1]) == 0


def is_in_check(grid, side):
    king = find_king(grid, side)
    if king is None:
        return True
    kr, kc = king
    enemy = other_side(side)
    for r in range(ROWS):
        for c in range(COLS):
            piece = grid[r][c]
            if piece is not None and side_of(piece) == enemy and pseudo_legal(grid, r, c, kr, kc):
                return True
    return flying_general(grid)


def copy_grid(grid):
    return [row[:] for row in grid]


def apply_move(grid, fr, fc, tr, tc):
    captured = grid[tr][tc]
    grid[tr][tc] = grid[fr][fc]
    grid[fr][fc] = None
    return captured


def leaves_in_check(grid, fr, fc, tr, tc, side):
    child = copy_grid(grid)
    apply_move(child, fr, fc, tr, tc)
    return is_in_check(child, side)


def legal_moves(grid, side):
    moves = []
    for fr in range(ROWS):
        for fc in range(COLS):
            piece = grid[fr][fc]
            if piece is None or side_of(piece) != side:
                continue
            for tr in range(ROWS):
                for tc in range(COLS):
                    if pseudo_legal(grid, fr, fc, tr, tc) and not leaves_in_check(
                            grid, fr, fc, tr, tc, side):
                        moves.append((fr, fc, tr, tc))
    return moves


def evaluate(grid):
    """Material evaluation from Red's point of view (positive favours Red)."""
    score = 0
    for r in range(ROWS):
        for c in range(COLS):
            piece = grid[r][c]
            if piece is None:
                continue
            kind = piece.upper()
            value = PIECE_VALUES[kind]
            side = side_of(piece)
            if kind == "P" and (r <= 4 if side == RED else r >= 5):
                value += 10
            score += value if side == RED else -value
    return score


def minimax(grid, side, depth, alpha, beta):
    if depth == 0:
        return evaluate(grid)
    moves = legal_moves(grid, side)
    if not moves:
        return -MATE_SCORE if side == RED else MATE_SCORE
    if side == RED:
        best = -math.inf
        for fr, fc, tr, tc in moves:
            child = copy_grid(grid)
            apply_move(child, fr, fc, tr, tc)
            best = max(best, minimax(child, BLACK, depth - 1, alpha, beta))
            alpha = max(alpha, best)
            if alpha >= beta:
                break
        return best
    best = math.inf
    for fr, fc, tr, tc in moves:
        child = copy_grid(grid)
        apply_move(child, fr, fc, tr, tc)
        best = min(best, minimax(child, RED, depth - 1, alpha, beta))
        beta = min(beta, best)
        if alpha >= beta:
            break
    return best


# ----- board and game ---------------------------------------------------------
class XiangqiBoard:
    """9x10 board. grid[row][col]; row 0 = Black's back rank, row 9 = Red's back rank."""

    rows = ROWS
    columns = COLS

    def __init__(self):
        self.grid = [[None] * COLS for _ in range(ROWS)]
        self.setup_initial()

    def setup_initial(self):
        back_rank = ["R", "H", "E", "A", "K", "A", "E", "H", "R"]
        for c, piece in enumerate(back_rank):
            self.grid[0][c] = piece.lower()
            self.grid[9][c] = piece
        self.grid[2][1] = self.grid[2][7] = "c"
        self.grid[7][1] = self.grid[7][7] = "C"
        for c in (0, 2, 4, 6, 8):
            self.grid[3][c] = "p"
            self.grid[6][c] = "P"

    def place_piece(self, row, col, piece):
        self.grid[row][col] = piece

    def get_piece(self, row, col):
        return self.grid[row][col]

    def piece_count(self):
        return sum(1 for row in self.grid for cell in row if cell is not None)

    def render(self, style="standard"):
        gap = " " * GAP_BY_STYLE.get(style, 1)
        lines = ["   " + gap.join("abcdefghi")]
        for r in range(ROWS):
            cells = gap.join(PIECE_DISPLAY[p] if p else "+" for p in self.grid[r])
            lines.append(f"{r:>2} {cells}")
            if r == 4:
                lines.append("   ═══════ 楚河        漢界 ═══════")
        return "\n".join(lines)


class XiangqiGame:
    """Two-player xiangqi match. Constructing the object does not start or read input."""

    GAME_TYPE = "xiangqi"

    def __init__(self, player1, player2, db_manager, config_manager):
        self.player1 = player1          # Red, moves first
        self.player2 = player2          # Black
        self.db = db_manager
        self.config = config_manager
        self.board = XiangqiBoard()
        self.moves = []
        self.current_side = RED
        self.battle_id = None
        self.start_time = None
        self.hint_enabled = True
        self.check_state = "none"
        self.forfeited_by = None
        self.finished = False
        self.winner = None
        self.warning = ""
        self.result_text = ""

    # ----- lifecycle -----------------------------------------------------
    def start(self):
        self.start_time = int(time.time())
        self.battle_id = self.db.create_game_record(
            self.GAME_TYPE, self.player1.player_id, self.player2.player_id, self.start_time
        )
        self._log("start", f"红方 {self.player1.name} vs 黑方 {self.player2.name}")
        self._save_snapshot()
        self._update_progress()
        return self.battle_id

    def resume(self, battle_id, move_strings, start_time=None):
        """Rebuild the position by replaying moves such as ['b9b7', 'h0g2']."""
        if self.battle_id is not None:
            raise RuntimeError("对局已经初始化")
        self.battle_id = battle_id
        self.start_time = start_time if start_time is not None else int(time.time())
        for text in move_strings:
            parsed = self._parse_move(text)
            if parsed is None or not self._is_valid_move(*parsed):
                raise ValueError(f"非法的历史走法: {text}")
            self._apply(*parsed)
            if self.finished:
                break
        self._log("resume", f"从第 {len(self.moves)} 手恢复对局")
        return len(self.moves)

    def current_player(self):
        return self._player_of(self.current_side)

    def _player_of(self, side):
        return self.player1 if side == RED else self.player2

    # ----- rules ---------------------------------------------------------
    @staticmethod
    def _parse_move(text):
        match = MOVE_PATTERN.match((text or "").strip())
        if not match:
            return None
        fc = ord(match.group(1).lower()) - ord("a")
        fr = int(match.group(2))
        tc = ord(match.group(3).lower()) - ord("a")
        tr = int(match.group(4))
        return fr, fc, tr, tc

    @staticmethod
    def _format_move(fr, fc, tr, tc):
        return f"{chr(ord('a') + fc)}{fr}{chr(ord('a') + tc)}{tr}"

    def _is_valid_move(self, from_row, from_col, to_row, to_col):
        grid = self.board.grid
        if not pseudo_legal(grid, from_row, from_col, to_row, to_col):
            return False
        side = side_of(grid[from_row][from_col])
        return not leaves_in_check(grid, from_row, from_col, to_row, to_col, side)

    def hint_available(self):
        return self.hint_enabled and self.board.piece_count() <= HINT_PIECE_LIMIT

    def best_move(self):
        """Minimax search (used only for hints). Returns ((fr, fc, tr, tc), score) or None."""
        side = self.current_side
        grid = self.board.grid
        moves = legal_moves(grid, side)
        if not moves:
            return None
        best_mv, best_score = None, None
        for mv in moves:
            child = copy_grid(grid)
            apply_move(child, *mv)
            score = minimax(child, other_side(side), HINT_DEPTH - 1, -math.inf, math.inf)
            if best_score is None or (side == RED and score > best_score) or (
                    side == BLACK and score < best_score):
                best_mv, best_score = mv, score
        return best_mv, best_score

    # ----- actions -------------------------------------------------------
    def _apply(self, fr, fc, tr, tc):
        mover = self.current_side
        moved = self.board.grid[fr][fc]
        captured = apply_move(self.board.grid, fr, fc, tr, tc)
        self.moves.append({
            "text": self._format_move(fr, fc, tr, tc),
            "piece": moved,
            "captured": captured,
            "timestamp": int(time.time()),
        })
        self.warning = ""
        if captured is not None and captured.upper() == "K":
            self._finish(self._player_of(mover), "king_captured")
            return
        self.current_side = other_side(mover)
        in_check = is_in_check(self.board.grid, self.current_side)
        self.check_state = "check" if in_check else "none"
        if not legal_moves(self.board.grid, self.current_side):
            reason = "checkmate" if in_check else "no_legal_moves"
            self._finish(self._player_of(mover), reason)
            return
        if in_check:
            self.warning = "将军！"

    def make_move(self, text):
        if self.finished:
            return False, "对局已结束。"
        parsed = self._parse_move(text)
        if parsed is None:
            return False, "走法格式错误，请输入如 b9b7 的走法（列 a-i，行 0-9）。"
        fr, fc, tr, tc = parsed
        piece = self.board.get_piece(fr, fc)
        if piece is None:
            return False, "起点没有棋子。"
        if side_of(piece) != self.current_side:
            return False, f"这是对方的棋子，当前轮到{self._side_name(self.current_side)}方走棋。"
        if not self._is_valid_move(fr, fc, tr, tc):
            return False, "该走法不符合规则，或会使己方王被将军。"
        mover = self.current_player().name
        self._apply(fr, fc, tr, tc)
        text_move = self.moves[-1]["text"]
        self._log("move", f"{mover} 走棋 {text_move}")
        if len(self.moves) % SNAPSHOT_INTERVAL == 0 or self.finished:
            self._save_snapshot()
        self._update_progress()
        message = f"{mover} 走棋 {text_move}"
        if self.finished:
            message += f"。{self.result_text}"
        elif self.warning:
            message += f"。{self.warning}"
        return True, message

    def hint(self):
        if self.finished:
            return "对局已结束。"
        if not self.hint_available():
            return f"提示功能仅在残局阶段（棋子数不超过 {HINT_PIECE_LIMIT}）开放。"
        result = self.best_move()
        if result is None:
            return "当前无合法走法。"
        (fr, fc, tr, tc), score = result
        text_move = self._format_move(fr, fc, tr, tc)
        self._log("hint", f"提示 {text_move}, 评估 {score:.0f}")
        return f"建议走法: {text_move}（评估分 {score:.0f}，红方视角）"

    def forfeit(self, player_id):
        if self.finished:
            return False, "对局已结束。"
        if player_id == self.player1.player_id:
            loser, winner = self.player1, self.player2
        elif player_id == self.player2.player_id:
            loser, winner = self.player2, self.player1
        else:
            return False, "该玩家不在本局中。"
        self.forfeited_by = loser.player_id
        self._log("forfeit", f"{loser.name} 认输")
        self._finish(winner, "forfeit")
        return True, f"{loser.name} 认输。"

    def suspend(self):
        if self.battle_id is None or self.finished:
            return
        self._save_snapshot()
        self._log("suspend", f"第 {len(self.moves)} 手时保存退出")
        self.config.set_last_exit_battle_id(self.battle_id)

    def _finish(self, winner, reason):
        self.finished = True
        self.winner = winner
        self.warning = ""
        winner_id = winner.player_id if winner is not None else None
        end_time = int(time.time())
        self.db.finish_game(self.battle_id, winner_id, end_time, len(self.moves), self._sequence_text())
        self.db.set_victory_result(self.battle_id, reason)
        if winner is None:
            self.result_text = "对局结束：和棋。"
        else:
            self.result_text = f"对局结束：{winner.name} 获胜（{RESULT_TEXT.get(reason, reason)}）。"
        self._log("finish", reason)
        if self.config.get_last_exit_battle_id() == self.battle_id:
            self.config.set_last_exit_battle_id(None)

    # ----- persistence helpers -------------------------------------------
    @staticmethod
    def _side_name(side):
        return "红" if side == RED else "黑"

    def _sequence_text(self):
        return ",".join(m["text"] for m in self.moves)

    def _save_snapshot(self):
        if self.battle_id is None:
            return
        state = json.dumps({"game_type": self.GAME_TYPE,
                            "moves": [m["text"] for m in self.moves]}, ensure_ascii=False)
        self.db.save_snapshot(self.battle_id, len(self.moves), state, int(time.time()))

    def _update_progress(self):
        if self.battle_id is None:
            return
        turn = None if self.finished else self.current_player().player_id
        self.db.update_progress(self.battle_id, len(self.moves), turn)

    def _log(self, operation, details):
        if self.battle_id is None:
            return
        self.db.add_operation_log(self.battle_id, operation, int(time.time()), details)

    # ----- console -------------------------------------------------------
    def _show_state(self):
        print(self.board.render(self.config.get_display_style()))
        if not self.finished:
            print(f"第 {len(self.moves) + 1} 手 | 轮到 {self.current_player().name}"
                  f"（{self._side_name(self.current_side)}方）")
        if self.warning:
            print(self.warning)

    @staticmethod
    def _read(prompt):
        try:
            return input(prompt).strip()
        except (EOFError, KeyboardInterrupt):
            print()
            return None

    def run(self):
        """Interactive loop. Returns when the game ends or the player saves and leaves."""
        if self.battle_id is None:
            raise RuntimeError("请先调用 start() 或 resume()")
        print(f"\n中国象棋对局 #{self.battle_id} 开始")
        while not self.finished:
            self._show_state()
            raw = self._read("输入走法（如 b9b7）| h 提示 | f 认输 | s 保存并返回: ")
            if raw is None:
                self.suspend()
                print("对局已保存，可通过“继续对局”恢复。")
                return
            command = raw.lower()
            if command == "s":
                self.suspend()
                print("对局已保存，可通过“继续对局”恢复。")
                return
            if command == "h":
                message = self.hint()
            elif command == "f":
                answer = self._read(f"{self.current_player().name} 确认认输？(y/n): ")
                if answer is None or answer.lower() != "y":
                    message = "已取消认输。"
                else:
                    _, message = self.forfeit(self.current_player().player_id)
            elif not raw:
                message = "输入不能为空，请重新输入。"
            else:
                _, message = self.make_move(raw)
            print(message)
        self._show_state()
        print(self.result_text)
