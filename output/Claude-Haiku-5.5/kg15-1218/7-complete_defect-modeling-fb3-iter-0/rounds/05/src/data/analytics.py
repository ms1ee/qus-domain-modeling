"""Data analysis center: activity ranking, win rates, opening heatmap,
high-frequency move sequence mining and CSV export."""

import bisect
import csv
import datetime
import os
import time
from collections import Counter, defaultdict
from dataclasses import dataclass, field

from game.gomoku import BOARD_SIZE, COLUMN_LABELS, parse_position as parse_gomoku_position
from game.xiangqi import COLS as XQ_COLS
from game.xiangqi import FILE_LABELS
from game.xiangqi import ROWS as XQ_ROWS
from game.xiangqi import parse_move as parse_xiangqi_move


HEAT_RAMP = ".:-=+*#%@"
LEVEL_LABELS = {"novice": "新手", "intermediate": "中级", "advanced": "高手"}
GAME_TYPE_LABELS = {"gomoku": "五子棋", "xiangqi": "中国象棋"}
GAME_TYPE_ALIASES = {
    "gomoku": "gomoku",
    "五子棋": "gomoku",
    "xiangqi": "xiangqi",
    "chinese chess": "xiangqi",
    "chinesechess": "xiangqi",
    "中国象棋": "xiangqi",
    "象棋": "xiangqi",
}


def _player_key(value):
    """Accept a player id or a Player-like object and return the id string."""
    if hasattr(value, "player_id"):
        value = value.player_id
    return str(value)


def _game_type_key(value):
    text = str(value).strip()
    return GAME_TYPE_ALIASES.get(text.lower(), GAME_TYPE_ALIASES.get(text, text.lower()))


@dataclass
class ActivityRanking:
    window_days: int
    generated_at: float
    entries: list = field(default_factory=list)


@dataclass
class WinRateStatistic:
    game_type: str
    period: str
    opponent_level: str
    win_rate: float
    player_id: str = ""
    player_name: str = ""


@dataclass
class MoveSequencePattern:
    sequence: str
    support: int


@dataclass
class OpeningHeatmap:
    game_type: str
    ascii_grid: str


@dataclass
class ExportFile:
    file_path: str
    format: str
    header_description: str


class AnalyticsCenter:
    """Computes statistics over the battle records stored in the database."""

    SECONDS_PER_DAY = 86400

    def __init__(self, db_manager):
        self.db_manager = db_manager
        self.analysis_date = datetime.date.today()
        self.last_ranking = None

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------
    def _names(self):
        return {
            str(row["player_id"]): row["name"]
            for row in self.db_manager.list_players()
        }

    @staticmethod
    def _opponent_level(finished_games):
        if finished_games < 5:
            return "novice"
        if finished_games < 20:
            return "intermediate"
        return "advanced"

    @staticmethod
    def _period_label(timestamp, period):
        moment = datetime.datetime.fromtimestamp(float(timestamp))
        if period == "weekly":
            iso_year, iso_week, _ = moment.isocalendar()
            return f"{iso_year}-W{iso_week:02d}"
        return moment.strftime("%Y-%m")

    @staticmethod
    def _landing_cell(game_type, token):
        if game_type == "gomoku":
            return parse_gomoku_position(token)
        parsed = parse_xiangqi_move(token)
        if parsed is None:
            return None
        return parsed[2], parsed[3]

    @staticmethod
    def _heat_char(count, max_count):
        if count <= 0 or max_count <= 0:
            return HEAT_RAMP[0]
        ratio = count / max_count
        index = min(len(HEAT_RAMP) - 1, 1 + int(ratio * (len(HEAT_RAMP) - 2)))
        return HEAT_RAMP[index]

    # ------------------------------------------------------------------
    # Activity ranking (sliding window over battle start times)
    # ------------------------------------------------------------------
    def get_activity_ranking(self, days=7, now=None):
        """Return [(player name, battle count)] for the last `days` days.

        Every registered player appears in the ranking; players without battles
        in the window have a count of 0. Sorted by count descending, then name.
        """
        if days <= 0:
            raise ValueError("days must be positive")
        now = time.time() if now is None else float(now)
        window_start = now - days * self.SECONDS_PER_DAY
        timestamps = defaultdict(list)
        games = self.db_manager.query(
            "SELECT player1_id, player2_id, start_time FROM games WHERE start_time <= ?",
            (now,),
        )
        for game in games:
            for pid in (game["player1_id"], game["player2_id"]):
                timestamps[str(pid)].append(float(game["start_time"]))

        names = self._names()
        entries = []
        for pid, name in names.items():
            times = timestamps.get(pid, [])
            times.sort()
            count = len(times) - bisect.bisect_left(times, window_start)
            entries.append((name, count))
        entries.sort(key=lambda item: (-item[1], item[0]))
        self.last_ranking = ActivityRanking(days, now, list(entries))
        return entries

    # ------------------------------------------------------------------
    # Win rates
    # ------------------------------------------------------------------
    def get_win_rate(self, player_id, game_type=None):
        """Win rate of a player over finished battles (0.0 when no battles)."""
        pid = _player_key(player_id)
        sql = (
            "SELECT player1_id, player2_id, winner_id FROM games "
            "WHERE status = 'finished' AND (player1_id = ? OR player2_id = ?)"
        )
        params = [pid, pid]
        if game_type:
            sql += " AND game_type = ?"
            params.append(_game_type_key(game_type))
        rows = self.db_manager.query(sql, tuple(params))
        if not rows:
            return 0.0
        wins = sum(
            1 for row in rows
            if row["winner_id"] is not None and str(row["winner_id"]) == pid
        )
        return wins / len(rows)

    def get_win_rate_statistics(self, game_type=None, period="monthly"):
        """Win rates grouped by game type, time period and opponent level."""
        if period not in ("weekly", "monthly"):
            raise ValueError("period must be 'weekly' or 'monthly'")
        sql = (
            "SELECT game_type, player1_id, player2_id, winner_id, start_time, end_time "
            "FROM games WHERE status = 'finished'"
        )
        params = ()
        if game_type:
            sql += " AND game_type = ?"
            params = (_game_type_key(game_type),)
        games = self.db_manager.query(sql, params)

        totals = Counter()
        for game in games:
            totals[str(game["player1_id"])] += 1
            totals[str(game["player2_id"])] += 1

        groups = defaultdict(lambda: [0, 0])  # key -> [wins, battles]
        for game in games:
            ts = game["end_time"] if game["end_time"] is not None else game["start_time"]
            label = self._period_label(ts, period)
            p1 = str(game["player1_id"])
            p2 = str(game["player2_id"])
            winner = None if game["winner_id"] is None else str(game["winner_id"])
            for me, opponent in ((p1, p2), (p2, p1)):
                level = self._opponent_level(totals[opponent])
                key = (game["game_type"], label, level, me)
                groups[key][1] += 1
                if winner == me:
                    groups[key][0] += 1

        names = self._names()
        results = []
        for key in sorted(groups):
            game_kind, label, level, me = key
            wins, total = groups[key]
            results.append(
                WinRateStatistic(
                    game_type=game_kind,
                    period=label,
                    opponent_level=level,
                    win_rate=wins / total if total else 0.0,
                    player_id=me,
                    player_name=names.get(me, me),
                )
            )
        return results

    # ------------------------------------------------------------------
    # Opening heatmap and high-frequency move sequences
    # ------------------------------------------------------------------
    def get_opening_heatmap(self, game_type, opening_length=6):
        """ASCII heatmap of landing positions for the first `opening_length` moves."""
        game_type = _game_type_key(game_type)
        if game_type not in ("gomoku", "xiangqi"):
            raise ValueError(f"unsupported game type: {game_type}")
        if game_type == "gomoku":
            row_count, col_count = BOARD_SIZE, BOARD_SIZE
        else:
            row_count, col_count = XQ_ROWS, XQ_COLS
        counts = [[0] * col_count for _ in range(row_count)]
        rows = self.db_manager.query(
            "SELECT move_sequence FROM games WHERE game_type = ?", (game_type,)
        )
        for row in rows:
            tokens = (row["move_sequence"] or "").split()[:opening_length]
            for token in tokens:
                cell = self._landing_cell(game_type, token)
                if cell is not None:
                    r, c = cell
                    if 0 <= r < row_count and 0 <= c < col_count:
                        counts[r][c] += 1
        return OpeningHeatmap(game_type, self._render_heatmap(game_type, counts))

    def _render_heatmap(self, game_type, counts):
        max_count = max(max(row) for row in counts)
        if game_type == "gomoku":
            col_labels = list(COLUMN_LABELS)
            row_labels = [str(i + 1) for i in range(len(counts))]
        else:
            col_labels = list(FILE_LABELS)
            row_labels = [str(i) for i in range(len(counts))]
        title = f"开局热力图 [{GAME_TYPE_LABELS.get(game_type, game_type)}]"
        lines = [title, "   " + " ".join(col_labels)]
        for r, row in enumerate(counts):
            cells = [self._heat_char(value, max_count) for value in row]
            lines.append(f"{row_labels[r]:>2} " + " ".join(cells))
        lines.append(
            f"图例: '{HEAT_RAMP[0]}'=0次, '{HEAT_RAMP[-1]}'=最高频 (最大 {max_count} 次)"
        )
        return "\n".join(lines)

    def get_move_sequence_patterns(self, game_type, min_support=2, max_length=3,
                                   opening_length=12):
        """Mine high-frequency contiguous move sequences in openings.

        Support is the number of battles in which a sequence occurs (each battle
        counted once per sequence). Only sequences with support >= min_support
        are returned, sorted by support then length.
        """
        game_type = _game_type_key(game_type)
        support = Counter()
        rows = self.db_manager.query(
            "SELECT move_sequence FROM games WHERE game_type = ?", (game_type,)
        )
        for row in rows:
            tokens = (row["move_sequence"] or "").split()[:opening_length]
            seen = set()
            for length in range(2, max_length + 1):
                for start in range(len(tokens) - length + 1):
                    seen.add(" ".join(tokens[start:start + length]))
            support.update(seen)
        patterns = [
            MoveSequencePattern(sequence, count)
            for sequence, count in support.items()
            if count >= min_support
        ]
        patterns.sort(key=lambda p: (-p.support, -len(p.sequence.split()), p.sequence))
        return patterns[:20]

    # ------------------------------------------------------------------
    # CSV export
    # ------------------------------------------------------------------
    def _write_csv(self, file_path, header_description, columns, rows):
        directory = os.path.dirname(os.path.abspath(file_path))
        os.makedirs(directory, exist_ok=True)
        with open(file_path, "w", newline="", encoding="utf-8") as handle:
            for line in header_description.splitlines():
                handle.write(f"# {line}\n")
            writer = csv.writer(handle)
            writer.writerow(columns)
            writer.writerows(rows)
        return ExportFile(file_path, "CSV", header_description)

    def export_activity_ranking(self, file_path, days=7):
        ranking = self.get_activity_ranking(days)
        description = (
            f"Activity ranking: sliding window of last {days} days (RFM Frequency metric)\n"
            "Field description: rank=position in ranking; player_name=player display name; "
            "battle_count=number of battles in the window"
        )
        rows = [(index, name, count) for index, (name, count) in enumerate(ranking, 1)]
        return self._write_csv(file_path, description,
                               ["rank", "player_name", "battle_count"], rows)

    def export_win_rate_statistics(self, file_path, period="monthly"):
        stats = self.get_win_rate_statistics(period=period)
        description = (
            f"Win rate statistics grouped by period ({period}) and opponent level\n"
            "Field description: game_type=gomoku|xiangqi; period=time bucket; "
            "opponent_level=novice|intermediate|advanced (by opponent finished battles); "
            "player_id/player_name=player; win_rate=wins/battles (0-1)"
        )
        rows = [
            (s.game_type, s.period, s.opponent_level, s.player_id,
             s.player_name, f"{s.win_rate:.4f}")
            for s in stats
        ]
        return self._write_csv(
            file_path, description,
            ["game_type", "period", "opponent_level", "player_id", "player_name", "win_rate"],
            rows,
        )

    def export_move_sequence_patterns(self, file_path, game_type):
        patterns = self.get_move_sequence_patterns(game_type)
        description = (
            f"High-frequency opening move sequences for {game_type}\n"
            "Field description: sequence=space separated move notations; "
            "support=number of battles containing the sequence"
        )
        rows = [(p.sequence, p.support) for p in patterns]
        return self._write_csv(file_path, description, ["sequence", "support"], rows)
