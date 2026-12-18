"""Analytics: sliding-window activity ranking, win rates, sequence mining,
ASCII opening heatmap and CSV export."""
import csv
import os
import re
import time
from collections import Counter, deque
from datetime import datetime

from data.models import ExportFile, MoveSequencePattern, OpeningHeatmap, WinRateStatistic

SECONDS_PER_DAY = 86400
HEATMAP_SHADES = ":-=+*#%@"
GOMOKU_COLUMNS = "ABCDEFGHIJKLMNO"
XIANGQI_FILES = "abcdefghi"
BOARD_SHAPES = {"gomoku": (15, 15), "xiangqi": (10, 9)}


def token_positions(game_type, token):
    """Return the board (row, col) positions referenced by one move token."""
    if game_type == "gomoku":
        match = re.fullmatch(r"([A-Oa-o])(\d{1,2})", token)
        if not match:
            return []
        return [(int(match.group(2)) - 1, GOMOKU_COLUMNS.index(match.group(1).upper()))]
    if game_type == "xiangqi":
        match = re.fullmatch(r"([a-iA-I])(\d)([a-iA-I])(\d)", token)
        if not match:
            return []
        return [
            (int(match.group(2)), XIANGQI_FILES.index(match.group(1).lower())),
            (int(match.group(4)), XIANGQI_FILES.index(match.group(3).lower())),
        ]
    return []


class AnalyticsCenter:
    def __init__(self, db_manager):
        self.db = db_manager

    # ------------------------------------------------------------ name lookups
    def _name_map(self):
        return {row["player_id"]: row["name"] for row in self.db.list_players()}

    def _level_map(self):
        return {row["player_id"]: row["level"] for row in self.db.list_players()}

    # ------------------------------------------------------- activity ranking
    @staticmethod
    def _slide(window_events, counts, lower_bound):
        """Evict events that fall before lower_bound from the sliding window."""
        while window_events and window_events[0][0] < lower_bound:
            _, player1, player2 = window_events.popleft()
            counts[player1] -= 1
            counts[player2] -= 1

    def get_activity_ranking(self, days, now=None):
        """Return [(player name, battle count)] for battles in the last `days` days.

        Uses a sliding window (deque) over battles ordered by start time, which is
        the Frequency dimension of an RFM-style analysis.
        """
        if days <= 0:
            raise ValueError("days must be positive")
        now = time.time() if now is None else float(now)
        window = days * SECONDS_PER_DAY
        rows = self.db.fetch_battles_started_before(now)
        events = sorted((float(r["start_time"]), r["player1_id"], r["player2_id"]) for r in rows)

        counts = Counter()
        window_events = deque()
        for ts, player1, player2 in events:
            window_events.append((ts, player1, player2))
            counts[player1] += 1
            counts[player2] += 1
            self._slide(window_events, counts, ts - window)
        self._slide(window_events, counts, now - window)

        names = self._name_map()
        ranking = [
            (names.get(pid, pid), count) for pid, count in counts.items() if count > 0
        ]
        ranking.sort(key=lambda item: (-item[1], item[0]))
        return ranking

    # --------------------------------------------------------------- win rate
    def get_win_rate(self, player_id, game_type=None):
        rows = self.db.fetch_finished_battles(player_id=player_id, game_type=game_type)
        total = len(rows)
        if total == 0:
            return 0.0
        wins = sum(1 for r in rows if r["winner_id"] == player_id)
        return wins / total

    def get_period_win_rates(self, player_id, game_type=None, period_type="weekly"):
        if period_type not in ("weekly", "monthly"):
            raise ValueError("period_type must be 'weekly' or 'monthly'")
        rows = self.db.fetch_finished_battles(player_id=player_id, game_type=game_type)
        buckets = {}
        for row in rows:
            moment = datetime.fromtimestamp(float(row["start_time"]))
            if period_type == "weekly":
                year, week, _ = moment.isocalendar()
                label = f"{year}-W{week:02d}"
            else:
                label = f"{moment.year}-{moment.month:02d}"
            bucket = buckets.setdefault(label, [0, 0])
            bucket[1] += 1
            if row["winner_id"] == player_id:
                bucket[0] += 1
        result = []
        for label in sorted(buckets):
            wins, total = buckets[label]
            result.append(WinRateStatistic(
                game_type=game_type or "all",
                period_type=period_type,
                period_label=label,
                opponent_level=None,
                wins=wins,
                total_games=total,
                win_rate=wins / total,
            ))
        return result

    def get_opponent_level_win_rates(self, player_id, game_type=None):
        rows = self.db.fetch_finished_battles(player_id=player_id, game_type=game_type)
        levels = self._level_map()
        buckets = {}
        for row in rows:
            opponent = row["player2_id"] if row["player1_id"] == player_id else row["player1_id"]
            level = int(levels.get(opponent, 1))
            bucket = buckets.setdefault(level, [0, 0])
            bucket[1] += 1
            if row["winner_id"] == player_id:
                bucket[0] += 1
        result = []
        for level in sorted(buckets):
            wins, total = buckets[level]
            result.append(WinRateStatistic(
                game_type=game_type or "all",
                period_type="opponent_level",
                period_label=f"Lv{level}",
                opponent_level=level,
                wins=wins,
                total_games=total,
                win_rate=wins / total,
            ))
        return result

    # ------------------------------------------------------ sequence mining
    def mine_move_sequences(self, game_type, prefix_length=10, max_length=3,
                            min_support=2, top_k=10):
        """Mine frequent contiguous move subsequences within each game's opening.

        Each game contributes at most once to the support of a pattern. Patterns
        are ordered by support, then by length.
        """
        rows = self.db.fetch_finished_move_sequences(game_type)
        counter = Counter()
        for row in rows:
            tokens = [t for t in (row["key_move_sequence"] or "").split(";") if t]
            tokens = tokens[:prefix_length]
            seen = set()
            for length in range(2, max_length + 1):
                for start in range(len(tokens) - length + 1):
                    seen.add(tuple(tokens[start:start + length]))
            counter.update(seen)

        patterns = [
            MoveSequencePattern(sequence=";".join(seq), support=support, game_type=game_type)
            for seq, support in counter.items()
            if support >= min_support
        ]
        patterns.sort(key=lambda p: (-p.support, -len(p.sequence.split(";")), p.sequence))
        return patterns[:top_k]

    # ------------------------------------------------------------- heatmap
    def build_opening_heatmap(self, game_type, prefix_length=10):
        if game_type not in BOARD_SHAPES:
            raise ValueError("unsupported game type")
        rows_n, cols_n = BOARD_SHAPES[game_type]
        counts = [[0] * cols_n for _ in range(rows_n)]
        for row in self.db.fetch_finished_move_sequences(game_type):
            tokens = [t for t in (row["key_move_sequence"] or "").split(";") if t]
            for token in tokens[:prefix_length]:
                for r, c in token_positions(game_type, token):
                    if 0 <= r < rows_n and 0 <= c < cols_n:
                        counts[r][c] += 1
        rendering = self.render_heatmap(game_type, counts)
        patterns = self.mine_move_sequences(game_type, prefix_length=prefix_length)
        return OpeningHeatmap(
            game_type=game_type,
            ascii_rendering=rendering,
            generated_at=time.time(),
            patterns=patterns,
        )

    @staticmethod
    def render_heatmap(game_type, counts):
        rows_n = len(counts)
        cols_n = len(counts[0]) if rows_n else 0
        max_count = max((max(row) for row in counts), default=0)
        letters = GOMOKU_COLUMNS if game_type == "gomoku" else XIANGQI_FILES
        shades = HEATMAP_SHADES
        lines = [
            f"Opening Heatmap ({game_type})  legend: '.'=0  "
            f"':'=low ... '@'=high (max={max_count})",
            "   " + " ".join(letters[:cols_n]),
        ]
        for r in range(rows_n):
            cells = []
            for c in range(cols_n):
                value = counts[r][c]
                if value == 0:
                    cells.append(".")
                else:
                    index = min(len(shades) - 1, (value * len(shades)) // (max_count + 1))
                    cells.append(shades[index])
            label = r + 1 if game_type == "gomoku" else r
            lines.append(f"{label:>2} " + " ".join(cells))
        return "\n".join(lines)

    # -------------------------------------------------------------- export
    def export_csv(self, file_path, header_description, columns, rows):
        directory = os.path.dirname(os.path.abspath(file_path))
        os.makedirs(directory, exist_ok=True)
        with open(file_path, "w", newline="", encoding="utf-8-sig") as handle:
            writer = csv.writer(handle)
            for line in header_description:
                writer.writerow([f"# {line}"])
            writer.writerow(columns)
            writer.writerows(rows)
        return ExportFile(
            file_path=os.path.abspath(file_path),
            format="csv",
            header_description=" | ".join(header_description),
            exported_at=time.time(),
        )

    def export_activity_ranking(self, file_path, days=7, now=None):
        ranking = self.get_activity_ranking(days, now=now)
        rows = [(index, name, count) for index, (name, count) in enumerate(ranking, 1)]
        return self.export_csv(
            file_path,
            [
                f"Activity ranking: battles started within the last {days} days (sliding window)",
                "Fields: rank=ranking position, player_name=player name, battle_count=battles in window",
            ],
            ["rank", "player_name", "battle_count"],
            rows,
        )

    def export_win_rates(self, file_path, player_id, game_type=None, period_type="weekly"):
        stats = self.get_period_win_rates(player_id, game_type, period_type)
        rows = [
            (s.game_type, s.period_type, s.period_label, s.wins, s.total_games, f"{s.win_rate:.4f}")
            for s in stats
        ]
        return self.export_csv(
            file_path,
            [
                f"Win rate statistics for player {player_id} grouped by {period_type} period",
                "Fields: game_type, period_type, period_label, wins, total_games, win_rate",
            ],
            ["game_type", "period_type", "period_label", "wins", "total_games", "win_rate"],
            rows,
        )

    def export_opening_patterns(self, file_path, game_type):
        patterns = self.mine_move_sequences(game_type)
        rows = [(p.game_type, p.sequence, p.support) for p in patterns]
        return self.export_csv(
            file_path,
            [
                f"Frequent opening move patterns for {game_type} (contiguous subsequences)",
                "Fields: game_type, sequence=';'-separated move tokens, support=number of games",
            ],
            ["game_type", "sequence", "support"],
            rows,
        )
