"""Gomoku (five-in-a-row) battle module."""

import json
import re
import time

BOARD_SIZE = 15
BLACK = "B"
WHITE = "W"
PIECE_SYMBOLS = {None: "+", BLACK: "●", WHITE: "○"}
COLUMN_LETTERS = "ABCDEFGHIJKLMNO"
DIRECTIONS = ((0, 1), (1, 0), (1, 1), (1, -1))
GAP_BY_STYLE = {"compact": 0, "standard": 1, "expanded": 2}
POSITION_PATTERN = re.compile(r"^([A-Za-z])\s*(\d{1,2})$")
SNAPSHOT_INTERVAL = 5
WIN_LENGTH = 5
PRE_WARNING_LENGTH = 4
RESULT_TEXT = {"five_in_a_row": "五连获胜", "forfeit": "认输", "draw": "和棋"}


class GomokuBoard:
    """15x15 board. grid[row][col] holds BLACK, WHITE or None."""

    def __init__(self, size=BOARD_SIZE):
        self.rows = size
        self.columns = size
        self.grid = [[None] * size for _ in range(size)]

    def place_piece(self, row, col, piece):
        self.grid[row][col] = piece

    def get_piece(self, row, col):
        return self.grid[row][col]

    def is_full(self):
        return all(cell is not None for line in self.grid for cell in line)

    def render(self, style="standard"):
        gap = " " * GAP_BY_STYLE.get(style, 1)
        lines = ["    " + gap.join(COLUMN_LETTERS[:self.columns])]
        for r in range(self.rows):
            cells = gap.join(PIECE_SYMBOLS[self.grid[r][c]] for c in range(self.columns))
            lines.append(f"{r + 1:>3} {cells}")
        return "\n".join(lines)


class GomokuGame:
    """Two-player Gomoku match. Constructing the object does not start or read input."""

    GAME_TYPE = "gomoku"

    def __init__(self, player1, player2, db_manager, config_manager):
        self.player1 = player1          # black ●
        self.player2 = player2          # white ○
        self.db = db_manager
        self.config = config_manager
        self.board = GomokuBoard(BOARD_SIZE)
        self.moves = []
        self.current_side = BLACK
        self.battle_id = None
        self.start_time = None
        self.undo_available = False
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
        self._log("start", f"黑方 {self.player1.name} vs 白方 {self.player2.name}")
        self._save_snapshot()
        self._update_progress()
        return self.battle_id

    def resume(self, battle_id, move_strings, start_time=None):
        """Rebuild the board from a recorded list of coordinates such as ['H8', 'I9']."""
        if self.battle_id is not None:
            raise RuntimeError("对局已经初始化")
        self.battle_id = battle_id
        self.start_time = start_time if start_time is not None else int(time.time())
        for text in move_strings:
            pos = self._parse_position(text)
            if pos is None or not self._is_valid_move(*pos):
                raise ValueError(f"非法的历史落子: {text}")
            self._apply_move(*pos)
            if self.finished:
                break
        self._log("resume", f"从第 {len(self.moves)} 手恢复对局")
        return len(self.moves)

    def current_player(self):
        return self._player_of(self.current_side)

    def _player_of(self, piece):
        return self.player1 if piece == BLACK else self.player2

    # ----- rules ---------------------------------------------------------
    def _parse_position(self, text):
        """Parse 'A10' into 0-based (row, col); return None for invalid input."""
        match = POSITION_PATTERN.match((text or "").strip())
        if not match:
            return None
        col = COLUMN_LETTERS.find(match.group(1).upper())
        row = int(match.group(2)) - 1
        if col < 0 or not (0 <= row < BOARD_SIZE):
            return None
        return row, col

    @staticmethod
    def _format_position(row, col):
        return f"{COLUMN_LETTERS[col]}{row + 1}"

    def _is_valid_move(self, row, col):
        if self.finished:
            return False
        if not (0 <= row < BOARD_SIZE and 0 <= col < BOARD_SIZE):
            return False
        return self.board.get_piece(row, col) is None

    def _dfs_count(self, row, col, dr, dc, piece):
        """Depth-first walk counting consecutive stones of `piece` in one direction."""
        nr, nc = row + dr, col + dc
        if not (0 <= nr < BOARD_SIZE and 0 <= nc < BOARD_SIZE):
            return 0
        if self.board.get_piece(nr, nc) != piece:
            return 0
        return 1 + self._dfs_count(nr, nc, dr, dc, piece)

    def _line_length(self, row, col, dr, dc):
        piece = self.board.get_piece(row, col)
        return 1 + self._dfs_count(row, col, dr, dc, piece) + self._dfs_count(row, col, -dr, -dc, piece)

    def _check_win(self, row, col):
        if self.board.get_piece(row, col) is None:
            return False
        for dr, dc in DIRECTIONS:
            if self._line_length(row, col, dr, dc) >= WIN_LENGTH:
                return True
        return False

    def _pre_check(self, row, col):
        """Advance warning when the last stone forms a four (one move from five)."""
        for dr, dc in DIRECTIONS:
            if self._line_length(row, col, dr, dc) == PRE_WARNING_LENGTH:
                return "警告：出现四连，下一步可能形成五连！"
        return ""

    # ----- actions -------------------------------------------------------
    def _apply_move(self, row, col):
        piece = self.current_side
        self.board.place_piece(row, col, piece)
        self.moves.append({
            "row": row,
            "col": col,
            "piece": piece,
            "coord": self._format_position(row, col),
            "timestamp": int(time.time()),
        })
        self.undo_available = True
        self.warning = ""
        if self._check_win(row, col):
            self._finish(self._player_of(piece), "five_in_a_row")
            return
        if self.board.is_full():
            self._finish(None, "draw")
            return
        self.current_side = WHITE if piece == BLACK else BLACK
        self.warning = self._pre_check(row, col)

    def make_move(self, text):
        if self.finished:
            return False, "对局已结束。"
        pos = self._parse_position(text)
        if pos is None:
            return False, "坐标格式错误，请输入如 A10 的坐标（列 A-O，行 1-15）。"
        row, col = pos
        if not self._is_valid_move(row, col):
            return False, "该位置已有棋子或超出棋盘范围，请重新输入。"
        mover = self.current_player().name
        self._apply_move(row, col)
        coord = self.moves[-1]["coord"]
        self._log("move", f"{mover} 落子 {coord}")
        if len(self.moves) % SNAPSHOT_INTERVAL == 0 or self.finished:
            self._save_snapshot()
        self._update_progress()
        message = f"{mover} 落子 {coord}"
        if self.finished:
            message += f"。{self.result_text}"
        return True, message

    def undo(self):
        if self.finished:
            return False, "对局已结束，无法撤销。"
        if not self.undo_available or not self.moves:
            return False, "只能撤销上一步，且撤销后不能连续撤销。"
        last = self.moves.pop()
        self.board.place_piece(last["row"], last["col"], None)
        self.current_side = last["piece"]
        self.undo_available = False
        self.warning = ""
        self._log("undo", f"撤销 {last['coord']}")
        self._save_snapshot()
        self._update_progress()
        return True, f"已撤销上一步 {last['coord']}。"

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
        """Save the current state and remember it as the last unfinished battle."""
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
    def _sequence_text(self):
        return ",".join(m["coord"] for m in self.moves)

    def _save_snapshot(self):
        if self.battle_id is None:
            return
        state = json.dumps({"game_type": self.GAME_TYPE,
                            "moves": [m["coord"] for m in self.moves]}, ensure_ascii=False)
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
            symbol = "●" if self.current_side == BLACK else "○"
            print(f"第 {len(self.moves) + 1} 手 | 轮到 {self.current_player().name}（{symbol}）")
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
        print(f"\n五子棋对局 #{self.battle_id} 开始")
        while not self.finished:
            self._show_state()
            raw = self._read("输入坐标（如 H8）| u 撤销 | f 认输 | s 保存并返回: ")
            if raw is None:
                self.suspend()
                print("对局已保存，可通过“继续对局”恢复。")
                return
            command = raw.lower()
            if command == "s":
                self.suspend()
                print("对局已保存，可通过“继续对局”恢复。")
                return
            if command == "u":
                _, message = self.undo()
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
