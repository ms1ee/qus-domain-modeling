"""Xiangqi (Chinese chess) board, piece movement rules, endgame rules and session."""
from __future__ import annotations

import re

from game.recorder import BattleRecorder

ROWS = 10
COLS = 9
RED = "red"
BLACK = "black"
COL_LETTERS = "abcdefghi"
PIECE_NAMES = {
    "K": "帅", "A": "仕", "E": "相", "H": "马", "R": "车", "C": "炮", "P": "兵",
    "k": "将", "a": "士", "e": "象", "h": "马", "r": "车", "c": "炮", "p": "卒",
}
PIECE_VALUE = {"K": 10000, "A": 200, "E": 200, "H": 400, "R": 900, "C": 450, "P": 100}
DISPLAY_SEPARATORS = {"compact": "", "standard": " ", "expanded": "  "}
MATE_SCORE = 100000

HELP_TEXT = "命令: 走法(如 b2-b3) | tip 提示 | undo 悔棋 | resign 认输 | quit 保存并返回菜单"


def _is_red(piece):
    return piece.isupper()


def _in_palace(red, row, col):
    if not (3 <= col <= 5):
        return False
    return (7 <= row <= 9) if red else (0 <= row <= 2)


def _crossed_river(red, row):
    return row <= 4 if red else row >= 5


def _count_between(grid, fr, fc, tr, tc):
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


def _pattern_ok(grid, fr, fc, tr, tc):
    """Check whether the piece at (fr, fc) may move to (tr, tc) under its own movement pattern."""
    piece = grid[fr][fc]
    red = _is_red(piece)
    kind = piece.upper()
    dr = tr - fr
    dc = tc - fc
    adr = abs(dr)
    adc = abs(dc)
    if kind == "K":
        return adr + adc == 1 and _in_palace(red, tr, tc)
    if kind == "A":
        return adr == 1 and adc == 1 and _in_palace(red, tr, tc)
    if kind == "E":
        if adr != 2 or adc != 2:
            return False
        if (red and tr < 5) or ((not red) and tr > 4):
            return False
        return grid[fr + dr // 2][fc + dc // 2] is None
    if kind == "H":
        if (adr, adc) not in ((2, 1), (1, 2)):
            return False
        if adr == 2:
            leg_r, leg_c = fr + dr // 2, fc
        else:
            leg_r, leg_c = fr, fc + dc // 2
        return grid[leg_r][leg_c] is None
    if kind == "R":
        if dr != 0 and dc != 0:
            return False
        return _count_between(grid, fr, fc, tr, tc) == 0
    if kind == "C":
        if dr != 0 and dc != 0:
            return False
        between = _count_between(grid, fr, fc, tr, tc)
        target = grid[tr][tc]
        return between == 0 if target is None else between == 1
    if kind == "P":
        forward = -1 if red else 1
        if dr == forward and dc == 0:
            return True
        if dr == 0 and adc == 1 and _crossed_river(red, fr):
            return True
        return False
    return False


def _find_king(grid, red):
    target = "K" if red else "k"
    for r in range(ROWS):
        for c in range(COLS):
            if grid[r][c] == target:
                return r, c
    return None


def _kings_face(grid):
    red_king = _find_king(grid, True)
    black_king = _find_king(grid, False)
    if red_king is None or black_king is None:
        return False
    if red_king[1] != black_king[1]:
        return False
    col = red_king[1]
    low, high = sorted((red_king[0], black_king[0]))
    return all(grid[r][col] is None for r in range(low + 1, high))


def _copy_with_move(grid, fr, fc, tr, tc):
    new_grid = [row[:] for row in grid]
    new_grid[tr][tc] = new_grid[fr][fc]
    new_grid[fr][fc] = None
    return new_grid


def _is_legal_on_grid(grid, fr, fc, tr, tc):
    if not all(0 <= v < lim for v, lim in ((fr, ROWS), (tr, ROWS), (fc, COLS), (tc, COLS))):
        return False
    if fr == tr and fc == tc:
        return False
    piece = grid[fr][fc]
    if piece is None:
        return False
    target = grid[tr][tc]
    if target is not None and _is_red(target) == _is_red(piece):
        return False
    if not _pattern_ok(grid, fr, fc, tr, tc):
        return False
    return not _kings_face(_copy_with_move(grid, fr, fc, tr, tc))


def _generate_moves(grid, red):
    moves = []
    for r in range(ROWS):
        for c in range(COLS):
            piece = grid[r][c]
            if piece is None or _is_red(piece) != red:
                continue
            for tr in range(ROWS):
                for tc in range(COLS):
                    if _is_legal_on_grid(grid, r, c, tr, tc):
                        moves.append((r, c, tr, tc))
    return moves


def _evaluate(grid):
    """Material plus simple advancement bonus, from Red's point of view."""
    score = 0
    for r in range(ROWS):
        for c in range(COLS):
            piece = grid[r][c]
            if piece is None:
                continue
            kind = piece.upper()
            value = PIECE_VALUE[kind]
            if kind == "P" and _crossed_river(_is_red(piece), r):
                value += 50
            score += value if _is_red(piece) else -value
    return score


def _minimax(grid, depth, red_to_move):
    """Return (score from Red's view, best move) using minimax search."""
    if depth == 0:
        return _evaluate(grid), None
    moves = _generate_moves(grid, red_to_move)
    if not moves:
        return (-MATE_SCORE if red_to_move else MATE_SCORE), None
    best_move = None
    if red_to_move:
        best = float("-inf")
        for move in moves:
            child = _copy_with_move(grid, *move)
            score, _ = _minimax(child, depth - 1, False)
            if score > best:
                best, best_move = score, move
    else:
        best = float("inf")
        for move in moves:
            child = _copy_with_move(grid, *move)
            score, _ = _minimax(child, depth - 1, True)
            if score < best:
                best, best_move = score, move
    return best, best_move


class XiangqiBoard:
    """10x9 board. grid[row][col]; row 0 = Black's back rank, row 9 = Red's back rank.
    Uppercase = Red, lowercase = Black, None = empty."""

    def __init__(self, empty=False):
        self.grid = [[None] * COLS for _ in range(ROWS)]
        if not empty:
            self.setup_initial()

    def setup_initial(self):
        back = "RHEAKAEHR"
        for c, kind in enumerate(back):
            self.grid[9][c] = kind
            self.grid[0][c] = kind.lower()
        for c in (1, 7):
            self.grid[7][c] = "C"
            self.grid[2][c] = "c"
        for c in (0, 2, 4, 6, 8):
            self.grid[6][c] = "P"
            self.grid[3][c] = "p"

    def in_bounds(self, row, col):
        return 0 <= row < ROWS and 0 <= col < COLS

    def get_piece(self, row, col):
        return self.grid[row][col]

    def place_piece(self, row, col, piece):
        if not self.in_bounds(row, col):
            raise IndexError("position out of board")
        if piece is not None and piece not in PIECE_NAMES:
            raise ValueError(f"unknown piece code: {piece}")
        self.grid[row][col] = piece

    def render(self, style="standard"):
        sep = DISPLAY_SEPARATORS.get(style, " ")
        lines = ["   " + sep.join(f"{ch} " for ch in COL_LETTERS)]
        for r in range(ROWS):
            cells = []
            for c in range(COLS):
                piece = self.grid[r][c]
                cells.append("+ " if piece is None else PIECE_NAMES[piece])
            lines.append(f"{r:>2} " + sep.join(cells))
            if r == 4:
                lines.append("    楚河" + " " * 10 + "汉界")
        return "\n".join(lines)


class XiangqiGame:
    """Xiangqi battle. player1 plays Red (moves first), player2 plays Black."""

    def __init__(self, player1, player2, db_manager, config_manager):
        self.player1 = player1
        self.player2 = player2
        self.db_manager = db_manager
        self.config_manager = config_manager
        self.board = XiangqiBoard()
        self.recorder = BattleRecorder(db_manager)
        self.moves = []
        self.game_id = None
        self.started = False
        self.finished = False
        self.winner = None
        self.result_label = None
        self.turn = RED

    # ----- lifecycle -----
    def _style(self):
        if self.config_manager is None:
            return "standard"
        return self.config_manager.get_display_style()

    def start(self):
        if not self.started:
            self.game_id = self.recorder.create("xiangqi", self.player1.player_id, self.player2.player_id)
            self.started = True
        return self.game_id

    def restore(self, game_id):
        entries = self.recorder.load(game_id)
        self.game_id = game_id
        self.started = True
        for token, _ in entries:
            parsed = self.parse_move(token)
            if parsed is None:
                raise ValueError(f"unrecoverable move: {token}")
            record = self._execute(*parsed)
            if record["captured"] is not None and record["captured"].upper() == "K":
                self.finished = True
                self.winner = self.player1 if _is_red(record["piece"]) else self.player2
                self.result_label = "win"
                break
        return self

    # ----- coordinates and validation -----
    @staticmethod
    def parse_move(text):
        if not isinstance(text, str):
            return None
        cleaned = text.strip().lower().replace(" ", "").replace("-", "").replace(",", "")
        match = re.fullmatch(r"([a-i])(\d)([a-i])(\d)", cleaned)
        if not match:
            return None
        fc = COL_LETTERS.index(match.group(1))
        fr = int(match.group(2))
        tc = COL_LETTERS.index(match.group(3))
        tr = int(match.group(4))
        return fr, fc, tr, tc

    @staticmethod
    def _format_move(fr, fc, tr, tc):
        return f"{COL_LETTERS[fc]}{fr}-{COL_LETTERS[tc]}{tr}"

    def _is_valid_move(self, from_row, from_col, to_row, to_col):
        if self.finished:
            return False
        return _is_legal_on_grid(self.board.grid, from_row, from_col, to_row, to_col)

    def _player_for(self, red):
        return self.player1 if red else self.player2

    # ----- move execution -----
    def _execute(self, fr, fc, tr, tc):
        grid = self.board.grid
        piece = grid[fr][fc]
        captured = grid[tr][tc]
        grid[tr][tc] = piece
        grid[fr][fc] = None
        record = {"fr": fr, "fc": fc, "tr": tr, "tc": tc, "piece": piece, "captured": captured}
        self.moves.append(record)
        self.turn = BLACK if self.turn == RED else RED
        return record

    def make_move(self, from_row, from_col, to_row, to_col):
        if self.finished:
            return False, "对局已结束。"
        if not self.started:
            self.start()
        grid = self.board.grid
        if not (self.board.in_bounds(from_row, from_col) and self.board.in_bounds(to_row, to_col)):
            return False, "坐标超出棋盘范围。"
        piece = grid[from_row][from_col]
        if piece is None:
            return False, "起点没有棋子。"
        mover_color = RED if _is_red(piece) else BLACK
        if mover_color != self.turn:
            return False, "这不是当前走棋方的棋子。"
        if not self._is_valid_move(from_row, from_col, to_row, to_col):
            return False, "走法不符合该棋子的走法规则（或会导致双将照面）。"
        record = self._execute(from_row, from_col, to_row, to_col)
        token = self._format_move(from_row, from_col, to_row, to_col)
        self.recorder.record(token, mover_color)
        message = f"{mover_color} 走 {token}"
        if record["captured"] is not None:
            message += f"，吃掉 {PIECE_NAMES[record['captured']]}"
        if record["captured"] is not None and record["captured"].upper() == "K":
            self._finish(mover_color, "win")
            message += "，将帅被吃，对局结束！"
        elif not _generate_moves(self.board.grid, self.turn == RED):
            self._finish(mover_color, "stalemate")
            message += "，对方无子可动（困毙），对局结束！"
        return True, message

    def undo(self):
        if self.finished:
            return False, "对局已结束，无法悔棋。"
        if not self.moves:
            return False, "没有可以撤销的走法。"
        record = self.moves.pop()
        grid = self.board.grid
        grid[record["fr"]][record["fc"]] = record["piece"]
        grid[record["tr"]][record["tc"]] = record["captured"]
        self.turn = RED if _is_red(record["piece"]) else BLACK
        token = self._format_move(record["fr"], record["fc"], record["tr"], record["tc"])
        self.recorder.retract()
        self.recorder.log_operation("undo", f"悔棋 {token}")
        return True, f"已撤销 {token}。"

    def forfeit(self):
        if self.finished:
            return False, "对局已结束。"
        if not self.started:
            self.start()
        loser = RED if self.turn == RED else BLACK
        winner = BLACK if loser == RED else RED
        self.recorder.log_operation("forfeit", f"{loser} 认输")
        self._finish(winner, "forfeit")
        return True, "已认输。"

    def suggest_move(self, depth=2):
        """Minimax-based tip for the side to move. Returns (move_token, score) or None."""
        _, move = _minimax(self.board.grid, depth, self.turn == RED)
        if move is None:
            return None
        score, _ = _minimax(_copy_with_move(self.board.grid, *move), depth - 1, self.turn != RED)
        return self._format_move(*move), score

    def _finish(self, winner_color, label):
        self.finished = True
        self.result_label = label
        self.winner = self._player_for(winner_color == RED)
        self.recorder.finish(self.winner.player_id if self.winner else None, label)

    def suspend(self):
        if self.started and not self.finished:
            self.recorder.suspend()

    # ----- interactive session -----
    def run(self):
        if not self.started:
            self.start()
        print(f"对局开始：红方（先手）{self.player1.name}  黑方 {self.player2.name}")
        print(HELP_TEXT)
        while not self.finished:
            print(self.board.render(self._style()))
            side = "红方" if self.turn == RED else "黑方"
            mover = self._player_for(self.turn == RED)
            try:
                raw = input(f"[{side} {mover.name}] 请输入走法或命令: ")
            except EOFError:
                return "suspended"
            command = raw.strip().lower()
            if not command:
                continue
            if command in ("q", "quit", "exit", "退出", "save"):
                return "suspended"
            if command in ("undo", "u", "悔棋"):
                _, message = self.undo()
                print(message)
                continue
            if command in ("tip", "提示"):
                suggestion = self.suggest_move()
                if suggestion is None:
                    print("当前没有可用走法。")
                else:
                    token, score = suggestion
                    print(f"AI 提示（仅供参考）: {token}，局面评估 {score}")
                continue
            if command in ("resign", "r", "认输"):
                answer = input("确认认输？(y/n): ").strip().lower()
                if answer in ("y", "yes", "是"):
                    self.forfeit()
                continue
            if command in ("h", "help", "帮助"):
                print(HELP_TEXT)
                continue
            parsed = self.parse_move(raw)
            if parsed is None:
                print("走法格式错误，请输入类似 b2-b3 的走法（列 a-i，行 0-9）。")
                continue
            _, message = self.make_move(*parsed)
            print(message)

        print(self.board.render(self._style()))
        if self.result_label == "forfeit" and self.winner is not None:
            print(f"{self.winner.name} 获胜（对手认输）。")
        elif self.result_label == "win" and self.winner is not None:
            print(f"{self.winner.name} 获胜！")
        elif self.result_label == "stalemate" and self.winner is not None:
            print(f"对方无子可动，{self.winner.name} 获胜（困毙规则）。")
        return "finished"
