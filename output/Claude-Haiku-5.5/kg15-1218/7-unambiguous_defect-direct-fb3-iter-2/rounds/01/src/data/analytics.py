"""Data analysis center: activity ranking, win rates, opening patterns, CSV export."""

import csv
import time
from collections import Counter

from game.gomoku import BOARD_SIZE, COLUMN_LABELS, parse_gomoku_position

SECONDS_PER_DAY = 86400
HEAT_RAMP = " .:-=+*#%@"


class AnalyticsCenter:
    """Statistics built on top of DatabaseManager queries."""

    def __init__(self, db_manager):
        self.db = db_manager

    # ------------------------------------------------------------------
    # player activity (sliding window frequency, RFM "F" dimension)
    # ------------------------------------------------------------------
    def get_activity_ranking(self, days=7, now=None):
        """Return [(player name, battle count)] for games in the last `days` days.

        The window slides with `now`: a game is counted when its start_time lies
        in [now - days*86400, now].
        """
        now = time.time() if now is None else now
        window_start = now - days * SECONDS_PER_DAY
        games = self.db.get_games_since(window_start)
        names = {row["player_id"]: row["name"] for row in self.db.list_players()}
        counts = Counter()
        for game in games:
            counts[game["player1_id"]] += 1
            counts[game["player2_id"]] += 1
        ranking = [(names.get(pid, str(pid)), count) for pid, count in counts.items()]
        ranking.sort(key=lambda item: (-item[1], item[0]))
        return ranking

    # ------------------------------------------------------------------
    # win rates
    # ------------------------------------------------------------------
    def get_win_rate(self, player_id, game_type=None):
        games = self.db.get_player_finished_games(player_id, game_type)
        if not games:
            return 0.0
        wins = sum(1 for game in games if game["winner_id"] == player_id)
        return wins / len(games)

    def get_win_rate_by_period(self, player_id, period="monthly", game_type=None):
        """Return [(period label, wins, total, rate)] sorted by label."""
        if period == "weekly":
            fmt = "%G-W%V"
        elif period == "monthly":
            fmt = "%Y-%m"
        else:
            raise ValueError("period must be 'weekly' or 'monthly'")
        buckets = {}
        for game in self.db.get_player_finished_games(player_id, game_type):
            label = time.strftime(fmt, time.localtime(game["start_time"]))
            wins, total = buckets.get(label, (0, 0))
            won = 1 if game["winner_id"] == player_id else 0
            buckets[label] = (wins + won, total + 1)
        result = []
        for label in sorted(buckets):
            wins, total = buckets[label]
            result.append((label, wins, total, wins / total))
        return result

    def get_win_rate_by_opponent_level(self, player_id, game_type=None):
        """Split results by opponent level.

        Opponent level is 'strong' when the opponent's overall win rate >= 0.5,
        otherwise 'weak'. Returns {level: (wins, total, rate)}.
        """
        result = {"strong": [0, 0], "weak": [0, 0]}
        opponent_cache = {}
        for game in self.db.get_player_finished_games(player_id, game_type):
            opponent = (game["player2_id"] if game["player1_id"] == player_id
                        else game["player1_id"])
            if opponent not in opponent_cache:
                opponent_cache[opponent] = self.get_win_rate(opponent)
            level = "strong" if opponent_cache[opponent] >= 0.5 else "weak"
            result[level][1] += 1
            if game["winner_id"] == player_id:
                result[level][0] += 1
        output = {}
        for level, (wins, total) in result.items():
            output[level] = (wins, total, (wins / total) if total else 0.0)
        return output

    # ------------------------------------------------------------------
    # opening behaviour analysis
    # ------------------------------------------------------------------
    def get_opening_sequences(self, game_type="gomoku", prefix_len=6):
        sequences = []
        for game in self.db.get_games_since(0, game_type=game_type):
            tokens = [t for t in game["move_sequence"].split() if t][:prefix_len]
            if tokens:
                sequences.append(tokens)
        return sequences

    def mine_sequence_patterns(self, sequences, min_support=2, max_len=3):
        """Frequent sequential pattern mining (PrefixSpan-style, pure Python).

        Returns [(pattern tuple, support)] for patterns of length >= 2, sorted
        by support (descending) and length (descending).
        """
        out = {}
        projected = [(seq, 0) for seq in sequences]
        self._prefixspan([], projected, min_support, max_len, out)
        patterns = [(pattern, support) for pattern, support in out.items()
                    if len(pattern) >= 2]
        patterns.sort(key=lambda item: (-item[1], -len(item[0]), item[0]))
        return patterns

    def _prefixspan(self, prefix, projected, min_support, max_len, out):
        if len(prefix) >= max_len:
            return
        candidates = {}
        for seq, start in projected:
            local_next = {}
            for index in range(start, len(seq)):
                token = seq[index]
                if token not in local_next:
                    local_next[token] = index + 1
            for token, next_index in local_next.items():
                candidates.setdefault(token, []).append((seq, next_index))
        for token, new_projected in candidates.items():
            if len(new_projected) < min_support:
                continue
            new_prefix = prefix + [token]
            out[tuple(new_prefix)] = len(new_projected)
            self._prefixspan(new_prefix, new_projected, min_support, max_len, out)

    def build_opening_heatmap(self, game_type="gomoku", prefix_len=6):
        """Count how often each board point is used within the opening moves."""
        grid = [[0] * BOARD_SIZE for _ in range(BOARD_SIZE)]
        for sequence in self.get_opening_sequences(game_type, prefix_len):
            for token in sequence:
                position = parse_gomoku_position(token)
                if position is not None:
                    row, col = position
                    grid[row][col] += 1
        return grid

    @staticmethod
    def render_heatmap(grid):
        """Render an ASCII heatmap (each cell is two characters wide)."""
        max_value = max(max(row) for row in grid)
        lines = ["    " + "".join(f"{label:<2}" for label in COLUMN_LABELS)]
        top_level = len(HEAT_RAMP) - 1
        for r, row in enumerate(grid):
            cells = []
            for value in row:
                if value == 0 or max_value == 0:
                    char = HEAT_RAMP[0]
                else:
                    level = 1 + int((value / max_value) * (top_level - 2))
                    char = HEAT_RAMP[min(level, top_level)]
                cells.append(char * 2)
            lines.append(f"{r + 1:>3} " + "".join(cells))
        lines.append(f"Legend: '{HEAT_RAMP[0]}'=0 ... '{HEAT_RAMP[-1]}'=max({max_value})")
        return "\n".join(lines)

    # ------------------------------------------------------------------
    # CSV export
    # ------------------------------------------------------------------
    @staticmethod
    def _write_csv(path, description_lines, header, rows):
        with open(path, "w", newline="", encoding="utf-8") as handle:
            for line in description_lines:
                handle.write(line + "\n")
            writer = csv.writer(handle)
            writer.writerow(header)
            writer.writerows(rows)
        return path

    def export_activity_csv(self, path, days=7):
        ranking = self.get_activity_ranking(days)
        rows = [(index + 1, name, count) for index, (name, count) in enumerate(ranking)]
        descriptions = [
            f"# Player activity ranking within the last {days} days",
            "# rank: position in ranking (1 = most battles)",
            "# player_name: player nickname",
            "# battle_count: number of battles started inside the window",
        ]
        return self._write_csv(path, descriptions,
                               ["rank", "player_name", "battle_count"], rows)

    def export_win_rate_csv(self, path):
        rows = []
        for player in self.db.list_players():
            pid = player["player_id"]
            for game_type in (None, "gomoku", "xiangqi"):
                games = self.db.get_player_finished_games(pid, game_type)
                wins = sum(1 for g in games if g["winner_id"] == pid)
                rate = (wins / len(games)) if games else 0.0
                rows.append((player["name"], game_type or "all", len(games), wins,
                             f"{rate:.4f}"))
        descriptions = [
            "# Win rate statistics for finished battles",
            "# player_name: player nickname",
            "# game_type: gomoku, xiangqi or all",
            "# total_battles: finished battles counted",
            "# wins: battles won",
            "# win_rate: wins / total_battles (0 when no battles)",
        ]
        return self._write_csv(
            path, descriptions,
            ["player_name", "game_type", "total_battles", "wins", "win_rate"], rows)
