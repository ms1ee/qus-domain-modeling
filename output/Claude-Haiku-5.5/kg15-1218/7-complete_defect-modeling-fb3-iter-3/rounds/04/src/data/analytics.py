"""Data analysis center: activity ranking, win rates, opening heatmap and CSV export."""

import csv
import itertools
import re
import time
from collections import Counter, defaultdict, deque

SECONDS_PER_DAY = 86400
GOMOKU_TOKEN = re.compile(r"([A-O])(\d{1,2})")
XIANGQI_TOKEN = re.compile(r"([a-i])(\d)([a-i])(\d)")
HEAT_SHADES = " .:-=+*#%@"
HEATMAP_SIZE = {"gomoku": (15, 15), "xiangqi": (10, 9)}


def opponent_level(battle_count):
    """Map an opponent's number of finished battles to a level 1..3."""
    if battle_count >= 15:
        return 3
    if battle_count >= 5:
        return 2
    return 1


def _as_player_id(value):
    """Accept either a raw player_id or a Player-like object."""
    if value is None:
        return None
    return getattr(value, "player_id", value)


class AnalyticsCenter:
    OPENING_MOVES = 10
    MIN_SUPPORT = 2
    MAX_PATTERN_LENGTH = 3
    MAX_PATTERNS = 20

    def __init__(self, db_manager):
        self.db = db_manager

    # ----- player activity (sliding window, RFM frequency) -----
    def get_activity_ranking(self, days=7):
        """Return [(player name, battle count)] for battles started in the last `days` days."""
        if days <= 0:
            raise ValueError("days must be positive")
        now = time.time()
        window = days * SECONDS_PER_DAY
        rows = self.db.fetch_all(
            "SELECT player1_id, player2_id, start_time FROM games ORDER BY start_time ASC"
        )
        windows = defaultdict(deque)
        for row in rows:
            ts = row["start_time"]
            for pid in (row["player1_id"], row["player2_id"]):
                queue = windows[pid]
                queue.append(ts)
                while queue and queue[0] < ts - window:
                    queue.popleft()

        names = {p["player_id"]: p["name"] for p in self.db.list_players()}
        ranking = []
        for pid, queue in windows.items():
            while queue and queue[0] < now - window:
                queue.popleft()
            if queue and pid in names:
                ranking.append((names[pid], len(queue)))
        ranking.sort(key=lambda item: (-item[1], item[0]))
        return ranking

    # ----- win rates -----
    def _finished_games_for_player(self, player_id, game_type=None):
        sql = (
            "SELECT * FROM games WHERE status = 'finished' "
            "AND (player1_id = ? OR player2_id = ?)"
        )
        params = [player_id, player_id]
        if game_type:
            sql += " AND game_type = ?"
            params.append(game_type)
        return self.db.fetch_all(sql, tuple(params))

    def get_win_rate(self, player_id, game_type=None):
        pid = _as_player_id(player_id)
        games = self._finished_games_for_player(pid, game_type)
        if not games:
            return 0.0
        wins = sum(1 for game in games if game["winner_id"] == pid)
        return wins / len(games)

    @staticmethod
    def _period_key(timestamp, period):
        if period == "weekly":
            return time.strftime("%G-W%V", time.localtime(timestamp))
        return time.strftime("%Y-%m", time.localtime(timestamp))

    def get_win_rate_statistics(self, game_type=None, period="monthly", player_id=None):
        """Return win-rate rows grouped by player, game type, period and opponent level."""
        if period not in ("weekly", "monthly"):
            raise ValueError("period must be 'weekly' or 'monthly'")
        pid_filter = _as_player_id(player_id)
        sql = "SELECT * FROM games WHERE status = 'finished'"
        params = ()
        if game_type:
            sql += " AND game_type = ?"
            params = (game_type,)
        games = self.db.fetch_all(sql, params)

        battle_counts = Counter()
        for game in games:
            battle_counts[game["player1_id"]] += 1
            battle_counts[game["player2_id"]] += 1

        stats = defaultdict(lambda: [0, 0])  # key -> [wins, total]
        for game in games:
            timestamp = game["end_time"] or game["start_time"]
            period_key = self._period_key(timestamp, period)
            sides = ((game["player1_id"], game["player2_id"]),
                     (game["player2_id"], game["player1_id"]))
            for pid, opp in sides:
                if pid_filter and pid != pid_filter:
                    continue
                level = opponent_level(battle_counts[opp])
                key = (pid, game["game_type"], period_key, level)
                stats[key][1] += 1
                if game["winner_id"] == pid:
                    stats[key][0] += 1

        results = []
        for key in sorted(stats):
            pid, gtype, per, level = key
            wins, total = stats[key]
            results.append({
                "player_id": pid,
                "game_type": gtype,
                "period": per,
                "opponent_level": level,
                "wins": wins,
                "total_games": total,
                "win_rate": round(wins / total, 4) if total else 0.0,
            })
        return results

    # ----- opening analysis (SPMF-style frequent sequence mining) -----
    @staticmethod
    def mine_sequence_patterns(sequences, min_support=2, max_length=3, max_patterns=20):
        """Mine frequent ordered (not necessarily contiguous) move subsequences.

        Apriori pruning removes items below min_support first, then every ordered
        combination of length 2..max_length is counted once per game (support).
        """
        item_support = Counter()
        for seq in sequences:
            item_support.update(set(seq))
        frequent_items = {item for item, sup in item_support.items() if sup >= min_support}

        pattern_support = Counter()
        for seq in sequences:
            filtered = [item for item in seq if item in frequent_items]
            seen = set()
            for length in range(2, max_length + 1):
                for combo in itertools.combinations(filtered, length):
                    seen.add(" -> ".join(combo))
            pattern_support.update(seen)

        patterns = [(seq, sup) for seq, sup in pattern_support.items() if sup >= min_support]
        patterns.sort(key=lambda item: (-item[1], item[0]))
        return patterns[:max_patterns]

    @staticmethod
    def _parse_coordinates(game_type, notation):
        if game_type == "gomoku":
            match = GOMOKU_TOKEN.fullmatch(notation)
            if not match:
                return []
            return [(int(match.group(2)) - 1, ord(match.group(1)) - ord("A"))]
        match = XIANGQI_TOKEN.fullmatch(notation)
        if not match:
            return []
        return [
            (int(match.group(2)), ord(match.group(1)) - ord("a")),
            (int(match.group(4)), ord(match.group(3)) - ord("a")),
        ]

    @staticmethod
    def _render_heatmap(game_type, counts):
        rows, cols = HEATMAP_SIZE[game_type]
        if game_type == "gomoku":
            col_labels = [chr(ord("A") + c) for c in range(cols)]
            row_labels = [str(r + 1) for r in range(rows)]
        else:
            col_labels = [chr(ord("a") + c) for c in range(cols)]
            row_labels = [str(r) for r in range(rows)]
        max_value = max((max(line) for line in counts), default=0)

        def shade(value):
            if value <= 0 or max_value == 0:
                return HEAT_SHADES[0]
            index = 1 + int(value * (len(HEAT_SHADES) - 2) / max_value)
            return HEAT_SHADES[min(index, len(HEAT_SHADES) - 1)]

        lines = ["    " + " ".join(col_labels)]
        for r in range(rows):
            cells = " ".join(shade(counts[r][c]) for c in range(cols))
            lines.append(f"{row_labels[r]:>3} {cells}")
        lines.append(f"Legend: '{HEAT_SHADES[0]}' = 0 ... '{HEAT_SHADES[-1]}' = max ({max_value})")
        return "\n".join(lines)

    def build_opening_heatmap(self, game_type, opening_moves=None, min_support=None):
        """Build the ASCII opening heatmap and high-frequency opening sequences."""
        if game_type not in HEATMAP_SIZE:
            raise ValueError("unsupported game type")
        opening_moves = opening_moves or self.OPENING_MOVES
        min_support = min_support or self.MIN_SUPPORT
        rows, cols = HEATMAP_SIZE[game_type]
        counts = [[0] * cols for _ in range(rows)]

        games = self.db.fetch_all(
            "SELECT move_sequence FROM games WHERE game_type = ? AND status = 'finished'",
            (game_type,),
        )
        sequences = []
        for game in games:
            moves = game["move_sequence"].split()[:opening_moves]
            if not moves:
                continue
            sequences.append(moves)
            for notation in moves:
                for r, c in self._parse_coordinates(game_type, notation):
                    if 0 <= r < rows and 0 <= c < cols:
                        counts[r][c] += 1

        patterns = self.mine_sequence_patterns(
            sequences, min_support, self.MAX_PATTERN_LENGTH, self.MAX_PATTERNS
        )
        return {
            "game_type": game_type,
            "generated_at": time.time(),
            "games_analyzed": len(sequences),
            "counts": counts,
            "ascii": self._render_heatmap(game_type, counts) if sequences else "暂无数据",
            "patterns": patterns,
        }

    # ----- CSV export -----
    def export_csv(self, file_path, ranking_days=7, period="monthly"):
        """Export analysis results to CSV, starting with a field description block."""
        exported_at = time.time()
        descriptions = [
            ("activity_ranking", "rank", "Ranking position, 1 means most active"),
            ("activity_ranking", "player_name", "Player display name"),
            ("activity_ranking", "battle_count", "Battles started inside the sliding window"),
            ("win_rate", "player_id", "Internal player identifier"),
            ("win_rate", "game_type", "gomoku or xiangqi"),
            ("win_rate", "period", "Week (ISO) or month of the battle"),
            ("win_rate", "opponent_level", "1 low, 2 medium, 3 high opponent activity"),
            ("win_rate", "wins", "Number of wins in the group"),
            ("win_rate", "total_games", "Number of finished games in the group"),
            ("win_rate", "win_rate", "wins / total_games"),
            ("opening_pattern", "game_type", "gomoku or xiangqi"),
            ("opening_pattern", "sequence", "Frequent ordered move sequence in the opening"),
            ("opening_pattern", "support", "Number of games containing the sequence"),
        ]
        ranking = self.get_activity_ranking(ranking_days)
        stats = self.get_win_rate_statistics(period=period)
        patterns = []
        for game_type in HEATMAP_SIZE:
            heatmap = self.build_opening_heatmap(game_type)
            patterns.extend((game_type, seq, sup) for seq, sup in heatmap["patterns"])

        with open(file_path, "w", newline="", encoding="utf-8") as fh:
            writer = csv.writer(fh)
            writer.writerow(["# FIELD DESCRIPTION"])
            writer.writerow(["section", "field", "description"])
            writer.writerows(descriptions)
            writer.writerow([])

            writer.writerow([f"# SECTION activity_ranking (last {ranking_days} days)"])
            writer.writerow(["rank", "player_name", "battle_count"])
            for index, (name, count) in enumerate(ranking, 1):
                writer.writerow([index, name, count])
            writer.writerow([])

            writer.writerow([f"# SECTION win_rate (period={period})"])
            writer.writerow(["player_id", "game_type", "period", "opponent_level",
                             "wins", "total_games", "win_rate"])
            for row in stats:
                writer.writerow([row["player_id"], row["game_type"], row["period"],
                                 row["opponent_level"], row["wins"], row["total_games"],
                                 row["win_rate"]])
            writer.writerow([])

            writer.writerow(["# SECTION opening_pattern"])
            writer.writerow(["game_type", "sequence", "support"])
            for game_type, seq, sup in patterns:
                writer.writerow([game_type, seq, sup])

        return {"filePath": file_path, "exportedAt": exported_at, "includesHeader": True}
