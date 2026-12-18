"""Data analysis center: activity ranking, win rates, opening patterns and CSV export."""
import csv
import re
import time
from datetime import datetime

SECONDS_PER_DAY = 86400
HEAT_SCALE = " .:-=+*#%@"
BOARD_SIZE = 15
COLUMN_LETTERS = "ABCDEFGHIJKLMNO"
STRONG = "strong"
MEDIUM = "medium"
WEAK = "weak"
_POSITION_PATTERN = re.compile(r"^([A-Oa-o])(\d{1,2})$")


class AnalyticsCenter:
    """Statistics over stored battle records."""

    def __init__(self, db_manager):
        self.db = db_manager

    # ------------------------------------------------------ activity
    def get_activity_ranking(self, days=7, now=None):
        """Sliding-window battle frequency ranking.

        Returns a list of (player name, battle count) sorted by count descending.
        Only battles whose start time lies within the last `days` days are counted.
        """
        current = time.time() if now is None else now
        since = int(current - days * SECONDS_PER_DAY)
        rows = self.db.fetch_all(
            """
            SELECT p.name AS name, COUNT(*) AS cnt
            FROM (
                SELECT player1_id AS pid, start_time FROM games
                UNION ALL
                SELECT player2_id AS pid, start_time FROM games
            ) AS s
            JOIN players p ON p.player_id = s.pid
            WHERE s.start_time >= ?
            GROUP BY p.player_id, p.name
            ORDER BY cnt DESC, p.name ASC
            """,
            (since,),
        )
        return [(row["name"], row["cnt"]) for row in rows]

    # ------------------------------------------------------- win rates
    def _finished_games_of(self, player_id, game_type=None):
        sql = (
            "SELECT game_id, game_type, player1_id, player2_id, winner_id, start_time "
            "FROM games WHERE status = 'finished' AND (player1_id = ? OR player2_id = ?)"
        )
        params = [player_id, player_id]
        if game_type is not None:
            sql += " AND game_type = ?"
            params.append(game_type)
        sql += " ORDER BY start_time, game_id"
        return self.db.fetch_all(sql, params)

    def get_win_rate(self, player_id, game_type=None):
        """Win rate (0.0 - 1.0) over finished battles; 0.0 when there are none."""
        games = self._finished_games_of(player_id, game_type)
        if not games:
            return 0.0
        wins = sum(1 for game in games if game["winner_id"] == player_id)
        return wins / len(games)

    def get_win_rate_by_period(self, player_id, period="weekly", game_type=None):
        """Win rate per week ('weekly') or month ('monthly'). Returns {label: rate}."""
        if period not in ("weekly", "monthly"):
            raise ValueError("period must be 'weekly' or 'monthly'")
        buckets = {}
        for game in self._finished_games_of(player_id, game_type):
            moment = datetime.fromtimestamp(game["start_time"])
            if period == "weekly":
                iso_year, iso_week, _ = moment.isocalendar()
                label = f"{iso_year}-W{iso_week:02d}"
            else:
                label = moment.strftime("%Y-%m")
            total_wins = buckets.setdefault(label, [0, 0])
            total_wins[0] += 1
            if game["winner_id"] == player_id:
                total_wins[1] += 1
        return {label: wins / total for label, (total, wins) in sorted(buckets.items())}

    def _opponent_level(self, opponent_id):
        rate = self.get_win_rate(opponent_id)
        if rate >= 0.6:
            return STRONG
        if rate >= 0.4:
            return MEDIUM
        return WEAK

    def get_win_rate_by_opponent_level(self, player_id, game_type=None):
        """Win rate grouped by opponent level (strong / medium / weak).

        Opponent level is derived from the opponent's overall win rate:
        >= 0.6 strong, >= 0.4 medium, otherwise weak.
        """
        buckets = {}
        for game in self._finished_games_of(player_id, game_type):
            if game["player1_id"] == player_id:
                opponent = game["player2_id"]
            else:
                opponent = game["player1_id"]
            level = self._opponent_level(opponent)
            counts = buckets.setdefault(level, [0, 0])
            counts[0] += 1
            if game["winner_id"] == player_id:
                counts[1] += 1
        return {level: wins / total for level, (total, wins) in buckets.items()}

    # ---------------------------------------------- sequence patterns
    def get_move_patterns(self, game_type="gomoku", opening_plies=10,
                          min_support=2, max_length=3, limit=20):
        """Frequent sequential move patterns in the openings (PrefixSpan).

        Returns a list of (tuple_of_moves, support) sorted by support descending.
        """
        rows = self.db.fetch_all(
            "SELECT move_sequence FROM games WHERE status = 'finished' AND game_type = ? "
            "ORDER BY start_time, game_id",
            (game_type,),
        )
        sequences = []
        for row in rows:
            moves = row["move_sequence"].split()[:opening_plies]
            if moves:
                sequences.append(tuple(moves))
        results = []
        projected = [(index, 0) for index in range(len(sequences))]
        self._prefixspan(sequences, projected, (), max(1, min_support), max_length, results)
        results.sort(key=lambda item: (-item[1], -len(item[0]), item[0]))
        return results[:limit]

    def _prefixspan(self, sequences, projected, prefix, min_support, max_length, results):
        if len(prefix) >= max_length:
            return
        candidates = {}
        for seq_id, pos in projected:
            sequence = sequences[seq_id]
            first_seen = {}
            for index in range(pos, len(sequence)):
                item = sequence[index]
                if item not in first_seen:
                    first_seen[item] = index
            for item, index in first_seen.items():
                candidates.setdefault(item, []).append((seq_id, index + 1))
        for item in sorted(candidates):
            new_projection = candidates[item]
            support = len({seq_id for seq_id, _ in new_projection})
            if support < min_support:
                continue
            pattern = prefix + (item,)
            results.append((pattern, support))
            self._prefixspan(sequences, new_projection, pattern, min_support,
                             max_length, results)

    # ----------------------------------------------------- heatmap
    def build_opening_heatmap(self, game_type="gomoku", opening_plies=10):
        """Count how often each intersection is played in the openings (15x15)."""
        if game_type != "gomoku":
            raise ValueError("opening heatmap is only available for gomoku")
        counts = [[0] * BOARD_SIZE for _ in range(BOARD_SIZE)]
        rows = self.db.fetch_all(
            "SELECT move_sequence FROM games WHERE status = 'finished' AND game_type = ?",
            (game_type,),
        )
        for row in rows:
            for move in row["move_sequence"].split()[:opening_plies]:
                match = _POSITION_PATTERN.match(move)
                if not match:
                    continue
                col = COLUMN_LETTERS.index(match.group(1).upper())
                row_index = int(match.group(2)) - 1
                if 0 <= row_index < BOARD_SIZE:
                    counts[row_index][col] += 1
        return counts

    @staticmethod
    def _heat_char(value, peak):
        if value <= 0 or peak <= 0:
            return HEAT_SCALE[0]
        index = max(1, round(value / peak * (len(HEAT_SCALE) - 1)))
        return HEAT_SCALE[index]

    def render_heatmap(self, counts):
        """Render a count matrix as an ASCII heatmap string."""
        size = len(counts)
        peak = max((max(line) for line in counts), default=0)
        letters = COLUMN_LETTERS[:size]
        lines = ["   " + " ".join(letters)]
        for row_index in range(size):
            cells = [self._heat_char(counts[row_index][col], peak) for col in range(size)]
            lines.append(f"{row_index + 1:>2} " + " ".join(cells))
        lines.append(f"图例: '{HEAT_SCALE[0]}'=0 ... '{HEAT_SCALE[-1]}'=最高频({peak}次)")
        return "\n".join(lines)

    # ------------------------------------------------------ export
    def export_report_csv(self, filepath, days=7, game_type="gomoku", opening_plies=10):
        """Export analysis results to CSV, each section preceded by field descriptions."""
        ranking = self.get_activity_ranking(days)
        players = self.db.list_players()
        with open(filepath, "w", newline="", encoding="utf-8-sig") as handle:
            writer = csv.writer(handle)

            handle.write("# Section: ACTIVITY_RANKING\n")
            handle.write(
                f"# Description: rank=排名序号; player_name=玩家名称; "
                f"battle_count=最近{days}天对局次数(滑动窗口统计)\n"
            )
            writer.writerow(["rank", "player_name", "battle_count"])
            for rank, (name, count) in enumerate(ranking, 1):
                writer.writerow([rank, name, count])
            handle.write("\n")

            handle.write("# Section: WIN_RATE\n")
            handle.write(
                "# Description: player_id=玩家ID; player_name=玩家名称; "
                "game_type=游戏类型(all为全部); win_rate=胜率(0-1之间的小数)\n"
            )
            writer.writerow(["player_id", "player_name", "game_type", "win_rate"])
            for player in players:
                for label, gtype in (("all", None), ("gomoku", "gomoku"),
                                     ("xiangqi", "xiangqi")):
                    rate = self.get_win_rate(player["player_id"], gtype)
                    writer.writerow([player["player_id"], player["name"], label,
                                     f"{rate:.4f}"])
            handle.write("\n")

            handle.write("# Section: OPENING_PATTERNS\n")
            handle.write(
                f"# Description: pattern=频繁着法序列(以分号分隔); support=包含该序列的对局数; "
                f"game_type={game_type}; opening_plies=统计的开局手数({opening_plies})\n"
            )
            writer.writerow(["pattern", "support"])
            for pattern, support in self.get_move_patterns(game_type, opening_plies):
                writer.writerow([";".join(pattern), support])
        return filepath
