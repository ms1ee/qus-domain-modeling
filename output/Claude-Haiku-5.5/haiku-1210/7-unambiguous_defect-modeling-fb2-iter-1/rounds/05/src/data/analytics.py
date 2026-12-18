"""Data analysis center: activity ranking, win rates, sequence mining, heatmap and CSV export."""
import csv
import os
import re
import time
from datetime import datetime

from data.database import normalize_game_type, normalize_player_id

SECONDS_PER_DAY = 86400
SHADES = " .:-=+*#%@"
GOMOKU_SIZE = 15
XIANGQI_ROWS = 10
XIANGQI_COLS = 9
XIANGQI_LETTERS = "ABCDEFGHI"
GOMOKU_TOKEN = re.compile(r"([A-Oa-o])(\d{1,2})")
XIANGQI_TOKEN = re.compile(r"([A-Ia-i])(\d)-([A-Ia-i])(\d)")


class AnalyticsCenter:
    """Computes player statistics from the battle records stored in the database."""

    def __init__(self, db_manager):
        self.db_manager = db_manager

    # ----- helpers -----
    @staticmethod
    def _normalize_game_type(game_type):
        if game_type in (None, "", "all"):
            return None
        return normalize_game_type(game_type)

    @staticmethod
    def _opponent_level(finished_count):
        if finished_count < 5:
            return "beginner"
        if finished_count < 20:
            return "intermediate"
        return "advanced"

    @staticmethod
    def _rate(player_id, games):
        if not games:
            return 0.0
        wins = sum(1 for game in games if game["winner_id"] == player_id)
        return wins / len(games)

    @staticmethod
    def _period_label(timestamp, period):
        moment = datetime.fromtimestamp(timestamp)
        if period == "weekly":
            iso_year, iso_week, _ = moment.isocalendar()
            return f"{iso_year}-W{iso_week:02d}"
        return moment.strftime("%Y-%m")

    def _finished_games_of(self, player_id, game_type=None):
        player_id = normalize_player_id(player_id)
        game_type = self._normalize_game_type(game_type)
        return [game for game in self.db_manager.get_finished_games(game_type)
                if player_id in (game["player1_id"], game["player2_id"])]

    def _finished_counts(self):
        counts = {}
        for game in self.db_manager.get_finished_games():
            for pid in (game["player1_id"], game["player2_id"]):
                counts[pid] = counts.get(pid, 0) + 1
        return counts

    # ----- activity -----
    def get_activity_ranking(self, days=7, now=None):
        """Sliding-window frequency ranking. Returns list of (player name, battle count)."""
        if not isinstance(days, int) or days <= 0:
            raise ValueError("days must be a positive integer")
        now = time.time() if now is None else now
        window_start = now - days * SECONDS_PER_DAY
        counts = {}
        for game in self.db_manager.get_games_since(window_start):
            for pid in (game["player1_id"], game["player2_id"]):
                counts[pid] = counts.get(pid, 0) + 1
        names = self.db_manager.player_name_map()
        ordered = sorted(counts.items(), key=lambda item: (-item[1], names.get(item[0], item[0])))
        return [(names.get(pid, pid), count) for pid, count in ordered]

    # ----- win rates -----
    def get_win_rate(self, player_id, game_type=None):
        return self._rate(normalize_player_id(player_id),
                          self._finished_games_of(player_id, game_type))

    def get_win_rate_by_period(self, player_id, period="monthly", game_type=None):
        if period not in ("weekly", "monthly"):
            raise ValueError("period must be 'weekly' or 'monthly'")
        pid = normalize_player_id(player_id)
        buckets = {}
        for game in self._finished_games_of(pid, game_type):
            label = self._period_label(game["start_time"], period)
            buckets.setdefault(label, []).append(game)
        return {label: self._rate(pid, buckets[label]) for label in sorted(buckets)}

    def get_win_rate_by_opponent_level(self, player_id, game_type=None):
        pid = normalize_player_id(player_id)
        counts = self._finished_counts()
        buckets = {"beginner": [], "intermediate": [], "advanced": []}
        for game in self._finished_games_of(pid, game_type):
            opponent = game["player2_id"] if game["player1_id"] == pid else game["player1_id"]
            if opponent == pid:
                continue
            level = self._opponent_level(counts.get(opponent, 0))
            buckets[level].append(game)
        return {level: self._rate(pid, games) for level, games in buckets.items()}

    def build_win_rate_statistics(self):
        """Rows for WinRateStatistic: gameType, timePeriod, opponentLevel, playerName, winRate."""
        names = self.db_manager.player_name_map()
        rows = []
        for pid in sorted(names, key=lambda key: names[key]):
            for label, game_type in (("all", None), ("gomoku", "gomoku"), ("xiangqi", "xiangqi")):
                rows.append({
                    "gameType": label, "timePeriod": "overall", "opponentLevel": "all",
                    "playerId": pid, "playerName": names[pid],
                    "winRate": round(self.get_win_rate(pid, game_type), 4),
                })
                for level, rate in self.get_win_rate_by_opponent_level(pid, game_type).items():
                    rows.append({
                        "gameType": label, "timePeriod": "overall", "opponentLevel": level,
                        "playerId": pid, "playerName": names[pid], "winRate": round(rate, 4),
                    })
                for period_label, rate in self.get_win_rate_by_period(pid, "monthly", game_type).items():
                    rows.append({
                        "gameType": label, "timePeriod": period_label, "opponentLevel": "all",
                        "playerId": pid, "playerName": names[pid], "winRate": round(rate, 4),
                    })
        return rows

    # ----- sequence pattern mining (PrefixSpan-style, SPMF family) -----
    def get_sequence_patterns(self, game_type="gomoku", min_support=2, max_length=3, prefix_moves=10):
        """Mine frequent move subsequences in the opening. Returns list of dict rows."""
        sequences = []
        for game in self.db_manager.get_all_games(self._normalize_game_type(game_type)):
            moves = (game["move_sequence"] or "").split()[:prefix_moves]
            if moves:
                sequences.append(moves)
        if not sequences:
            return []
        results = []
        projected = [(sid, 0) for sid in range(len(sequences))]
        self._mine(sequences, [], projected, max(1, min_support), max_length, results)
        results.sort(key=lambda item: (-item[1], -len(item[0]), " ".join(item[0])))
        return [{"patternSequence": " ".join(pattern), "support": support, "length": len(pattern)}
                for pattern, support in results]

    def _mine(self, sequences, prefix, projected, min_support, max_length, results):
        if len(prefix) >= max_length:
            return
        candidates = {}
        for sid, pos in projected:
            seen = set()
            sequence = sequences[sid]
            for index in range(pos, len(sequence)):
                item = sequence[index]
                if item in seen:
                    continue
                seen.add(item)
                candidates.setdefault(item, []).append((sid, index + 1))
        for item in sorted(candidates):
            proj = candidates[item]
            support = len({sid for sid, _ in proj})
            if support < min_support:
                continue
            pattern = prefix + [item]
            results.append((pattern, support))
            self._mine(sequences, pattern, proj, min_support, max_length, results)

    # ----- opening heatmap -----
    @staticmethod
    def _token_to_cell(game_type, token):
        if game_type == "gomoku":
            match = GOMOKU_TOKEN.fullmatch(token)
            if not match:
                return None
            col = ord(match.group(1).upper()) - ord("A")
            row = int(match.group(2)) - 1
            if 0 <= row < GOMOKU_SIZE and 0 <= col < GOMOKU_SIZE:
                return row, col
            return None
        match = XIANGQI_TOKEN.fullmatch(token)
        if not match:
            return None
        col = ord(match.group(3).upper()) - ord("A")
        label = int(match.group(4))
        row = XIANGQI_ROWS - 1 - label
        if 0 <= row < XIANGQI_ROWS and 0 <= col < XIANGQI_COLS:
            return row, col
        return None

    def build_heatmap_counts(self, game_type="gomoku", prefix_moves=10):
        game_type = normalize_game_type(game_type)
        if game_type == "gomoku":
            rows, cols = GOMOKU_SIZE, GOMOKU_SIZE
        else:
            rows, cols = XIANGQI_ROWS, XIANGQI_COLS
        counts = [[0] * cols for _ in range(rows)]
        for game in self.db_manager.get_all_games(game_type):
            for token in (game["move_sequence"] or "").split()[:prefix_moves]:
                cell = self._token_to_cell(game_type, token)
                if cell is not None:
                    counts[cell[0]][cell[1]] += 1
        return counts

    def get_opening_heatmap(self, game_type="gomoku", prefix_moves=10):
        """Returns an ASCII heatmap string of opening move frequencies."""
        game_type = normalize_game_type(game_type)
        counts = self.build_heatmap_counts(game_type, prefix_moves)
        rows = len(counts)
        cols = len(counts[0])
        peak = max(max(line) for line in counts)
        if game_type == "gomoku":
            letters = [chr(ord("A") + c) for c in range(cols)]
            labels = [r + 1 for r in range(rows)]
        else:
            letters = list(XIANGQI_LETTERS)
            labels = [XIANGQI_ROWS - 1 - r for r in range(rows)]
        lines = [f"Opening Heatmap ({game_type}) | shade scale (low -> high): '{SHADES[1:]}'"]
        lines.append("   " + "".join(f"{letter} " for letter in letters))
        for r in range(rows):
            cells = []
            for c in range(cols):
                value = counts[r][c]
                if value == 0 or peak == 0:
                    index = 0
                else:
                    index = 1 + min(len(SHADES) - 2, int((value / peak) * (len(SHADES) - 2)))
                cells.append(SHADES[index] + " ")
            lines.append(f"{labels[r]:>2} " + "".join(cells))
        lines.append(f"Peak opening frequency: {peak}")
        return "\n".join(lines)

    # ----- export -----
    def export_csv(self, file_path, days=7):
        """Export ranking and win-rate statistics to CSV with field description headers."""
        exported_at = time.time()
        ranking = self.get_activity_ranking(days, now=exported_at)
        stats = self.build_win_rate_statistics()
        with open(file_path, "w", newline="", encoding="utf-8-sig") as handle:
            handle.write("# Report: Player Activity Ranking\n")
            handle.write(
                f"# Field descriptions: rank = position by battle count; playerName = player name; "
                f"battleCount = battles in the last {days} days (sliding window)\n")
            writer = csv.writer(handle)
            writer.writerow(["rank", "playerName", "battleCount"])
            for position, (name, count) in enumerate(ranking, start=1):
                writer.writerow([position, name, count])
            handle.write("\n# Report: Win Rate Statistics\n")
            handle.write(
                "# Field descriptions: gameType = all|gomoku|xiangqi; timePeriod = overall or YYYY-MM; "
                "opponentLevel = all|beginner|intermediate|advanced (by opponent finished battles); "
                "playerName = player name; winRate = wins / finished battles (0-1)\n")
            writer.writerow(["gameType", "timePeriod", "opponentLevel", "playerName", "winRate"])
            for row in stats:
                writer.writerow([row["gameType"], row["timePeriod"], row["opponentLevel"],
                                 row["playerName"], row["winRate"]])
        return {
            "filePath": os.path.abspath(file_path),
            "format": "CSV",
            "includesHeader": True,
            "exportedAt": exported_at,
        }
