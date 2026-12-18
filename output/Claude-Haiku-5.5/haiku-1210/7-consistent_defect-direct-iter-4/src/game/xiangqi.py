"""Chinese chess (xiangqi) battle module."""

import re
import time

ROWS = 10
COLS = 9
COLUMN_LETTERS = "abcdefghi"
RED_PALACE_ROWS = (7, 8, 9)
BLACK_PALACE_ROWS = (0, 1, 2)
PALACE_COLS = (3, 4, 5)
CACHE_INTERVAL = 5
MIN_TIP_MOVES = 10
MATE_SCORE = 100000
PIECE_NAMES = {
    "K": "帅", "A": "仕", "E": "相", "H": "马", "R": "车", "C": "炮", "P": "兵",
    "k": "将", "a": "士", "e": "象", "h": "马", "r": "车", "c": "炮", "p": "卒",
}
PIECE_VALUES = {"K": 10000, "A": 20, "E": 20, "H": 40, "R": 90, "C": 45, "P": 10}
MOVE_PATTERN = re.compile(r"^([a-iA-I])\s*([0-9])\s*-?\s*([a-iA-I])\s*([0-9])$")
STYLE_CELL_WIDTH = {"compact": 2, "standard": 3, "expanded": 4}


class XiangqiBoard:
    """10x9 board. grid[row][col] is a piece code or None.

    Row 0 is Black's back rank, row 9 is Red's back rank.
    Uppercase = Red, lowercase = Black.
    """

    def __init__(self):
        self.grid = [[None] * COLS for _ in range(ROWS)]
        self.setup_initial_layout()

    def setup_initial_layout(self):
        back_rank = "RHEAKAEHR"
        for col, piece in enumerate(back_rank):
            self.grid[0][col] = piece.lower()
            self.grid[9][col] = piece
        self.grid[2][1] = self.grid[2][7] = "c"
        self.grid[7][1] = self.grid[7][7] = "C"
        for col in (0, 2, 4, 6, 8):
            self.grid[3][col] = "p"
            self.grid[6][col] = "P"

    def place_piece(self, row, col, piece):
        self.grid[row][col] = piece

    def get_piece(self, row, col):
        return self.grid[row][col]

    @staticmethod
    def is_inside(row, col):
        return 0 <= row < ROWS and 0 <= col < COLS

    def find_king(self, red):
        target = "K" if red else "k"
        for row in range(ROWS):
            for col in range(COLS):
                if self.grid[row][col] == target:
                    return (row, col)
        return None

    def render(self, style="standard"):
        width = STYLE_CELL_WIDTH.get(style, 3)
        show_labels = style != "compact"
        lines = []
        if show_labels:
            lines.append(("    " + "".join(letter.center(width) for letter in COLUMN_LETTERS)).rstrip())
        for row in range(ROWS):
            cells = "".join((self.grid[row][col] or "+").center(width) for col in range(COLS))
            prefix = f"{row:>3} " if show_labels else ""
            lines.append((prefix + cells).rstrip())
            if row == 4:
                lines.append("   ~~~~~ 楚 河 ~~~~ 汉 界 ~~~~~")
        return "\n".join(lines)


class XiangqiGame:
    """A two-player xiangqi match. Player1 plays Red and moves first."""

    def __init__(self, player1, player2, db_manager, config_manager, game_id=None, move_sequence=""):
        self.player1 = player1
        self.player2 = player2
        self.db_manager = db_manager
        self.config_manager = config_manager
        self.board = XiangqiBoard()
        self.moves = []                 # list of (fr, fc, tr, tc, captured)
        self.red_to_move = True
        self.game_id = game_id
        self.start_time = None
        self.winner = None
        self.finished = False
        self.operation_log = []
        if game_id is not None:
            record = db_manager.get_game(game_id)
            if record is not None:
                self.start_time = record["start_time"]
            if move_sequence:
                self._load_sequence(move_sequence)

    # ----- state ---------------------------------------------------------
    def current_player(self):
        return self.player1 if self.red_to_move else self.player2

    def move_sequence_text(self):
        return ",".join(
            self._move_token(fr, fc, tr, tc) for fr, fc, tr, tc, _ in self.moves
        )

    @staticmethod
    def _move_token(fr, fc, tr, tc):
        return f"{COLUMN_LETTERS[fc]}{fr}{COLUMN_LETTERS[tc]}{tr}"

    @staticmethod
    def _parse_move(text):
        if not isinstance(text, str):
            return None
        match = MOVE_PATTERN.match(text.strip())
        if not match:
            return None
        fc = COLUMN_LETTERS.index(match.group(1).lower())
        fr = int(match.group(2))
        tc = COLUMN_LETTERS.index(match.group(3).lower())
        tr = int(match.group(4))
        return (fr, fc, tr, tc)

    # ----- rule engine ---------------------------------------------------
    @staticmethod
    def _in_palace(red, row, col):
        rows = RED_PALACE_ROWS if red else BLACK_PALACE_ROWS
        return row in rows and col in PALACE_COLS

    def _count_between(self, fr, fc, tr, tc):
        """Count pieces strictly between two squares on the same rank or file."""
        count = 0
        grid = self.board.grid
        if fr == tr:
            step = 1 if tc > fc else -1
            for col in range(fc + step, tc, step):
                if grid[fr][col] is not None:
                    count += 1
        elif fc == tc:
            step = 1 if tr > fr else -1
            for row in range(fr + step, tr, step):
                if grid[row][fc] is not None:
                    count += 1
        return count

    def _pattern_ok(self, fr, fc, tr, tc):
        """Movement pattern check for the piece at (fr, fc), ignoring self-check."""
        grid = self.board.grid
        piece = grid[fr][fc]
        if piece is None:
            return False
        target = grid[tr][tc]
        red = piece.isupper()
        if target is not None and target.isupper() == red:
            return False
        kind = piece.upper()
        dr = tr - fr
        dc = tc - fc
        adr = abs(dr)
        adc = abs(dc)

        if kind == "K":
            return adr + adc == 1 and self._in_palace(red, tr, tc)
        if kind == "A":
            return adr == 1 and adc == 1 and self._in_palace(red, tr, tc)
        if kind == "E":
            if adr != 2 or adc != 2:
                return False
            if grid[fr + dr // 2][fc + dc // 2] is not None:
                return False
            return tr >= 5 if red else tr <= 4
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
            return self._count_between(fr, fc, tr, tc) == 0
        if kind == "C":
            if dr != 0 and dc != 0:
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
            return dr == 0 and adc == 1 and crossed
        return False

    def is_in_check(self, red):
        """True if the given side's king is attacked, including the flying-general rule."""
        king = self.board.find_king(red)
        if king is None:
            return False
        kr, kc = king
        grid = self.board.grid
        for row in range(ROWS):
            for col in range(COLS):
                piece = grid[row][col]
                if piece is not None and piece.isupper() != red:
                    if self._pattern_ok(row, col, kr, kc):
                        return True
        enemy_king = self.board.find_king(not red)
        if enemy_king is not None and enemy_king[1] == kc:
            if self._count_between(enemy_king[0], enemy_king[1], kr, kc) == 0:
                return True
        return False

    def _leaves_king_in_check(self, fr, fc, tr, tc, red):
        grid = self.board.grid
        piece = grid[fr][fc]
        captured = grid[tr][tc]
        grid[tr][tc] = piece
        grid[fr][fc] = None
        try:
            return self.is_in_check(red)
        finally:
            grid[fr][fc] = piece
            grid[tr][tc] = captured

    def _is_valid_move(self, from_row, from_col, to_row, to_col):
        """Full legality check: bounds, piece pattern, and no self-check / king facing."""
        if not (self.board.is_inside(from_row, from_col) and self.board.is_inside(to_row, to_col)):
            return False
        if (from_row, from_col) == (to_row, to_col):
            return False
        piece = self.board.get_piece(from_row, from_col)
        if piece is None:
            return False
        if not self._pattern_ok(from_row, from_col, to_row, to_col):
            return False
        red = piece.isupper()
        return not self._leaves_king_in_check(from_row, from_col, to_row, to_col, red)

    def _generate_legal_moves(self, red):
        moves = []
        grid = self.board.grid
        for fr in range(ROWS):
            for fc in range(COLS):
                piece = grid[fr][fc]
                if piece is None or piece.isupper() != red:
                    continue
                for tr in range(ROWS):
                    for tc in range(COLS):
                        if self._is_valid_move(fr, fc, tr, tc):
                            moves.append((fr, fc, tr, tc))
        return moves

    # ----- applying moves ------------------------------------------------
    def _apply_raw(self, fr, fc, tr, tc):
        grid = self.board.grid
        captured = grid[tr][tc]
        grid[tr][tc] = grid[fr][fc]
        grid[fr][fc] = None
        return captured

    def _undo_raw(self, fr, fc, tr, tc, captured):
        grid = self.board.grid
        grid[fr][fc] = grid[tr][tc]
        grid[tr][tc] = captured

    def _apply_move(self, fr, fc, tr, tc):
        captured = self._apply_raw(fr, fc, tr, tc)
        self.moves.append((fr, fc, tr, tc, captured))
        self.red_to_move = not self.red_to_move

    def _load_sequence(self, sequence_text):
        tokens = [token.strip() for token in sequence_text.split(",") if token.strip()]
        for token in tokens:
            move = self._parse_move(token)
            if move is None or not self._is_valid_move(*move):
                raise ValueError(f"invalid move in record: {token}")
            self._apply_move(*move)

    # ----- evaluation (minimax, used only for tips) ----------------------
    def evaluate(self):
        """Material score from Red's perspective."""
        score = 0
        for row in self.board.grid:
            for piece in row:
                if piece is not None:
                    value = PIECE_VALUES[piece.upper()]
                    score += value if piece.isupper() else -value
        return score

    def _minimax(self, depth, alpha, beta, red_to_move):
        if depth == 0:
            return self.evaluate()
        moves = self._generate_legal_moves(red_to_move)
        if not moves:
            return -MATE_SCORE if red_to_move else MATE_SCORE
        if red_to_move:
            best = float("-inf")
            for move in moves:
                captured = self._apply_raw(*move)
                score = self._minimax(depth - 1, alpha, beta, False)
                self._undo_raw(*move, captured)
                best = max(best, score)
                alpha = max(alpha, best)
                if beta <= alpha:
                    break
        else:
            best = float("inf")
            for move in moves:
                captured = self._apply_raw(*move)
                score = self._minimax(depth - 1, alpha, beta, True)
                self._undo_raw(*move, captured)
                best = min(best, score)
                beta = min(beta, best)
                if beta <= alpha:
                    break
        return best

    def best_move(self, depth=2):
        """Return (move, score) for the side to move using minimax, or (None, None)."""
        red = self.red_to_move
        best = None
        best_score = None
        for move in self._generate_legal_moves(red):
            captured = self._apply_raw(*move)
            score = self._minimax(depth - 1, float("-inf"), float("inf"), not red)
            self._undo_raw(*move, captured)
            if best_score is None or (red and score > best_score) or (not red and score < best_score):
                best = move
                best_score = score
        return best, best_score

    # ----- persistence ---------------------------------------------------
    def _create_record(self):
        self.start_time = time.time()
        self.game_id = self.db_manager.create_game_record(
            "xiangqi", self.player1.player_id, self.player2.player_id, self.start_time
        )

    def _persist(self):
        if self.game_id is not None:
            self.db_manager.update_game_progress(
                self.game_id, self.move_sequence_text(), len(self.moves)
            )

    def _finish(self, winner):
        self.finished = True
        self.winner = winner
        if self.game_id is not None:
            self.db_manager.finish_game(
                self.game_id,
                winner.player_id if winner is not None else None,
                time.time(),
                len(self.moves),
                self.move_sequence_text(),
            )

    def _suspend(self):
        self._persist()
        print("对局已保存，可稍后通过【继续对局】恢复。")

    # ----- interaction ---------------------------------------------------
    def _display_style(self):
        return self.config_manager.get_display_style()

    def _print_help(self):
        print("走法格式：起点列行 + 终点列行，如 b7b4 或 b7 b4（列a-i，行0-9）")
        print("  forfeit / 认输   认输")
        print("  tip / 提示       获取走法建议（对局至少进行10步后可用）")
        print("  save / 退出      保存并返回主菜单")

    def _show_tip(self):
        if len(self.moves) < MIN_TIP_MOVES:
            print(f"提示功能需在对局进行到第{MIN_TIP_MOVES}步后使用。")
            return
        move, score = self.best_move(depth=2)
        if move is None:
            print("当前无可行走法。")
            return
        fr, fc, tr, tc = move
        print(f"建议走法: {self._move_token(fr, fc, tr, tc)}（评估分数 {score}，红方视角）")

    def _handle_move(self, text):
        move = self._parse_move(text)
        if move is None:
            print("走法格式错误，请使用如 b7b4 或 b7 b4 的格式（列a-i，行0-9）。")
            return
        fr, fc, tr, tc = move
        piece = self.board.get_piece(fr, fc)
        if piece is None:
            print("起点没有棋子。")
            return
        if piece.isupper() != self.red_to_move:
            print("这不是你的棋子。")
            return
        if not self._is_valid_move(fr, fc, tr, tc):
            print("该走法不符合棋子走法规则，或会导致己方将帅被攻击 / 将帅照面。")
            return

        mover = self.current_player()
        self._apply_move(fr, fc, tr, tc)
        self.operation_log.append(f"{mover.name} 走 {self._move_token(fr, fc, tr, tc)}")
        opponent_red = self.red_to_move
        if not self._generate_legal_moves(opponent_red):
            if self.is_in_check(opponent_red):
                print("将死！")
            else:
                print("无子可动（困毙）！")
            self._finish(mover)
            return
        if self.is_in_check(opponent_red):
            print("将军！")
        if len(self.moves) % CACHE_INTERVAL == 0:
            self._persist()

    def run(self):
        """Interactive game loop."""
        if self.finished:
            return
        if self.game_id is None:
            self._create_record()
        print("=== 中国象棋对局开始 ===")
        print(f"红方: {self.player1.name}    黑方: {self.player2.name}")
        print("输入 help 查看命令。")
        style = self._display_style()
        while not self.finished:
            print(self.board.render(style))
            side = "红方" if self.red_to_move else "黑方"
            print(f"当前回合: {self.current_player().name} ({side})")
            try:
                text = input("请输入走法或命令: ").strip()
            except (EOFError, KeyboardInterrupt):
                print()
                self._suspend()
                return
            if not text:
                print("输入不能为空，请重新输入。")
                continue
            command = text.lower()
            if command in ("forfeit", "认输"):
                loser = self.current_player()
                winner = self.player2 if loser is self.player1 else self.player1
                print(f"{loser.name} 认输，{winner.name} 获胜。")
                self._finish(winner)
            elif command in ("save", "exit", "quit", "退出", "保存"):
                self._suspend()
                return
            elif command in ("help", "帮助", "?"):
                self._print_help()
            elif command in ("tip", "提示"):
                self._show_tip()
            else:
                self._handle_move(text)
        print(self.board.render(style))
        if self.winner is not None:
            print(f"对局结束：{self.winner.name} 获胜。")
