"""Data analysis center: activity ranking, win rates, sequence mining, heatmap and CSV export."""

import csv
import time
from collections import Counter, deque

from game.gomoku import BOARD_SIZE, COLUMN_LETTERS, parse_gomoku_position
from game.xiangqi import COL_LETTERS, COLS, ROWS, parse_xiangqi_move
from ui.display import render_board

DAY_SECONDS = 86400
HEAT_LEVELS = ":-=+*#%@"
GAME_DIMENSIONS = {"gomoku": (BOARD_SIZE, BOARD_SIZE), "xiangqi": (ROWS, COLS)}


def _opponent_level(rate):
    if rate >= 0.6:
        return "strong"
    if rate >= 0.4:
        return "medium"
    return "weak"


class AnalyticsCenter:
    """Statistical analysis over stored battle records."""

    def __init__(self, db_manager):
        self.db_manager = db_manager

    # ------------------------------------------------------------------
    # helpers
    # ------------------------------------------------------------------
    def _player_name(self, player_id):
        name = self.db_manager.get_player_name(player_id)
        return name if name is not None else f"Player{player_id}"

    def _record(self, player_id, game_type=None):
        """Return (wins, total finished games) for a player."""
        games = self.db_manager.query_games(
            game_type=game_type, finished_only=True, player_id=player_id
        )
        wins = sum(1 for game in games if game["winner_id"] == player_id)
        return wins, len(games)

    @staticmethod
    def _tokens(game):
        return (game.get("move_sequence") or "").split()

    @staticmethod
    def _destination(game_type, token):
        if game_type == "gomoku":
            return parse_gomoku_position(token)
        parsed = parse_xiangqi_move(token)
        if parsed is None:
            return None
        return parsed[2], parsed[3]

    # ------------------------------------------------------------------
    # Player activity (RFM-style frequency via sliding window)
    # ------------------------------------------------------------------
    def get_activity_ranking(self, days=7, now=None):
        """Return [(player name, battle count)] for battles in the last `days` days."""
        if days <= 0:
            return []
        now_ts = int(time.time()) if now is None else int(now)
        window_start = now_ts - days * DAY_SECONDS

        games = self.db_manager.query_games()  # ascending by start_time
        window = deque()
        counts = Counter()
        for game in games:
            ts = game["start_time"]
            if ts > now_ts:
                break
            window.append(game)
            counts[game["player1_id"]] += 1
            counts[game["player2_id"]] += 1
            # slide the window: evict battles that fell out of the time range
            while window and window[0]["start_time"] < window_start:
                old = window.popleft()
                counts[old["player1_id"]] -= 1
                counts[old["player2_id"]] -= 1
        while window and window[0]["start_time"] < window_start:
            old = window.popleft()
            counts[old["player1_id"]] -= 1
            counts[old["player2_id"]] -= 1

        ranking = [(pid, cnt) for pid, cnt in counts.items() if cnt > 0]
        ranking.sort(key=lambda item: (-item[1], self._player_name(item[0])))
        return [(self._player_name(pid), cnt) for pid, cnt in ranking]

    # ------------------------------------------------------------------
    # Win rates
    # ------------------------------------------------------------------
    def get_win_rate(self, player_id, game_type=None):
        """Wins divided by finished games for the player (0.0 when no games)."""
        wins, total = self._record(player_id, game_type)
        return wins / total if total else 0.0

    def get_win_rate_by_period(self, player_id, period="monthly", game_type=None):
        """Return {period_key: win_rate} for 'weekly' or 'monthly' periods."""
        if period == "weekly":
            fmt = "%G-W%V"
        elif period == "monthly":
            fmt = "%Y-%m"
        else:
            raise ValueError("period must be 'weekly' or 'monthly'")
        games = self.db_manager.query_games(
            game_type=game_type, finished_only=True, player_id=player_id
        )
        buckets = {}
        for game in games:
            key = time.strftime(fmt, time.localtime(game["start_time"]))
            wins, total = buckets.get(key, (0, 0))
            won = 1 if game["winner_id"] == player_id else 0
            buckets[key] = (wins + won, total + 1)
        return {key: wins / total for key, (wins, total) in sorted(buckets.items())}

    def get_win_rate_by_opponent_level(self, player_id, game_type=None):
        """Return {'strong'|'medium'|'weak': win_rate} based on opponents' overall win rates."""
        games = self.db_manager.query_games(
            game_type=game_type, finished_only=True, player_id=player_id
        )
        level_cache = {}
        buckets = {"strong": [0, 0], "medium": [0, 0], "weak": [0, 0]}
        for game in games:
            if game["player1_id"] == player_id:
                opponent = game["player2_id"]
            else:
                opponent = game["player1_id"]
            if opponent not in level_cache:
                level_cache[opponent] = self.get_win_rate(opponent, game_type)
            level = _opponent_level(level_cache[opponent])
            buckets[level][1] += 1
            if game["winner_id"] == player_id:
                buckets[level][0] += 1
        return {
            level: wins / total
            for level, (wins, total) in buckets.items()
            if total > 0
        }

    # ------------------------------------------------------------------
    # Game behaviour analysis
    # ------------------------------------------------------------------
    def mine_frequent_sequences(self, game_type, min_support=2, max_length=3,
                                prefix_len=10, top_n=10):
        """Mine frequent contiguous move patterns (SPMF-style support counting).

        Only the opening (first `prefix_len` moves) of each game is considered.
        Returns a list of (tuple_of_moves, support_count) sorted by support.
        """
        counter = Counter()
        for game in self.db_manager.query_games(game_type=game_type):
            tokens = self._tokens(game)[:prefix_len]
            seen = set()
            for length in range(1, max_length + 1):
                for start in range(len(tokens) - length + 1):
                    seen.add(tuple(tokens[start:start + length]))
            counter.update(seen)
        patterns = [(seq, cnt) for seq, cnt in counter.items() if cnt >= min_support]
        patterns.sort(key=lambda item: (-item[1], -len(item[0]), item[0]))
        return patterns[:top_n]

    def build_opening_heatmap(self, game_type, prefix_len=10):
        """Count how often each square is reached within the opening moves."""
        if game_type not in GAME_DIMENSIONS:
            raise ValueError(f"unsupported game type: {game_type}")
        rows, cols = GAME_DIMENSIONS[game_type]
        grid = [[0] * cols for _ in range(rows)]
        for game in self.db_manager.query_games(game_type=game_type):
            for token in self._tokens(game)[:prefix_len]:
                dest = self._destination(game_type, token)
                if dest is None:
                    continue
                r, c = dest
                if 0 <= r < rows and 0 <= c < cols:
                    grid[r][c] += 1
        return grid

    def render_opening_heatmap(self, game_type, prefix_len=10):
        """Return an ASCII heatmap of opening move frequencies."""
        grid = self.build_opening_heatmap(game_type, prefix_len)
        peak = max((value for row in grid for value in row), default=0)
        if peak == 0:
            return "暂无可用于生成热力图的开局数据。"
        cells = []
        for row in grid:
            line = []
            for value in row:
                if value == 0:
                    line.append(".")
                else:
                    idx = min(len(HEAT_LEVELS) - 1, value * len(HEAT_LEVELS) // (peak + 1))
                    line.append(HEAT_LEVELS[idx])
            cells.append(line)
        if game_type == "gomoku":
            row_labels = [str(i + 1) for i in range(BOARD_SIZE)]
            col_labels = list(COLUMN_LETTERS)
        else:
            row_labels = [str(i) for i in range(ROWS)]
            col_labels = list(COL_LETTERS)
        board_text = render_board(cells, row_labels, col_labels, "standard")
        legend = f"图例: '.'=0次; 字符越密集表示开局阶段落点越频繁; 峰值次数={peak}"
        return board_text + "\n" + legend

    # ------------------------------------------------------------------
    # CSV export
    # ------------------------------------------------------------------
    @staticmethod
    def _write_csv(filepath, title, header, rows, descriptions):
        with open(filepath, "w", newline="", encoding="utf-8") as handle:
            writer = csv.writer(handle)
            writer.writerow([f"# {title}"])
            for field, description in descriptions:
                writer.writerow([f"# field: {field}", description])
            writer.writerow(header)
            writer.writerows(rows)
        return len(rows)

    def export_activity_csv(self, filepath, days=7):
        ranking = self.get_activity_ranking(days)
        rows = [(idx, name, count) for idx, (name, count) in enumerate(ranking, 1)]
        descriptions = [
            ("rank", "Position in the battle frequency ranking (1 = most battles)"),
            ("player_name", "Name of the player"),
            ("battle_count", f"Number of battles in the last {days} days (sliding window)"),
        ]
        return self._write_csv(
            filepath,
            f"Battle frequency ranking ({days} days)",
            ["rank", "player_name", "battle_count"],
            rows,
            descriptions,
        )

    def export_win_rate_csv(self, filepath, game_type=None):
        rows = []
        for player in self.db_manager.get_players():
            wins, total = self._record(player["player_id"], game_type)
            rate = wins / total if total else 0.0
            rows.append((player["player_id"], player["name"], total, wins, f"{rate:.4f}"))
        descriptions = [
            ("player_id", "Unique identifier of the player"),
            ("player_name", "Name of the player"),
            ("games_played", "Number of finished games"),
            ("wins", "Number of games won"),
            ("win_rate", "Wins divided by games played (0.0000 when no games)"),
        ]
        scope = game_type if game_type else "all"
        return self._write_csv(
            filepath,
            f"Win rate statistics ({scope})",
            ["player_id", "player_name", "games_played", "wins", "win_rate"],
            rows,
            descriptions,
        )
