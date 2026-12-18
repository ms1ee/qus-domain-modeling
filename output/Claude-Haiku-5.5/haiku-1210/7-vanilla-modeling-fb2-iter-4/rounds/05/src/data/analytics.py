"""Data analysis center: activity ranking, win rates, opening mining, heatmaps and CSV export."""

import csv
import os
from collections import Counter, deque
from datetime import datetime

from utils.config import STORAGE_DIR

SECONDS_PER_DAY = 86400
BOARD_SIZE = 15
LETTERS = "ABCDEFGHIJKLMNO"
HEATMAP_LEVELS = ":-=+*#%@"


def classify_opponent_level(games_played):
    """Maps an opponent's number of battles to a level name."""
    if games_played < 5:
        return "novice"
    if games_played < 20:
        return "intermediate"
    return "expert"


def prefixspan(sequences, min_support, max_length):
    """PrefixSpan sequential pattern mining.

    sequences: list of tuples of items.
    Returns a list of (pattern_tuple, support) for all frequent patterns up to max_length.
    """
    results = []

    def _mine(prefix, projected):
        if len(prefix) >= max_length:
            return
        occurrences = {}
        for seq_idx, start in projected:
            seq = sequences[seq_idx]
            seen = set()
            for pos in range(start, len(seq)):
                item = seq[pos]
                if item in seen:
                    continue
                seen.add(item)
                occurrences.setdefault(item, []).append((seq_idx, pos + 1))
        for item in sorted(occurrences):
            proj = occurrences[item]
            support = len({idx for idx, _ in proj})
            if support < min_support:
                continue
            new_prefix = prefix + (item,)
            results.append((new_prefix, support))
            _mine(new_prefix, proj)

    _mine((), [(i, 0) for i in range(len(sequences))])
    return results


def render_heatmap(counts, rows=BOARD_SIZE, cols=BOARD_SIZE):
    """Renders a coordinate-frequency dict (keys like 'H8') as an ASCII heatmap."""
    max_count = max(counts.values()) if counts else 0
    header = "    " + " ".join(LETTERS[:cols])
    lines = ["Opening heatmap (move frequency)", header]
    levels = len(HEATMAP_LEVELS)
    for r in range(rows):
        cells = []
        for c in range(cols):
            n = counts.get(f"{LETTERS[c]}{r + 1}", 0)
            if n <= 0 or max_count <= 0:
                cells.append(".")
            else:
                idx = min(levels - 1, n * levels // max_count)
                cells.append(HEATMAP_LEVELS[idx])
        lines.append(f"{r + 1:>3} " + " ".join(cells))
    lines.append(header)
    lines.append(f"Legend: . = 0 moves, {HEATMAP_LEVELS} = low -> high (max = {max_count})")
    return "\n".join(lines)


def write_csv(file_path, descriptions, headers, rows):
    directory = os.path.dirname(os.path.abspath(file_path))
    os.makedirs(directory, exist_ok=True)
    with open(file_path, "w", newline="", encoding="utf-8-sig") as fh:
        for line in descriptions:
            fh.write(f"# {line}\n")
        writer = csv.writer(fh)
        writer.writerow(headers)
        writer.writerows(rows)


def _to_timestamp(value):
    """Accepts Unix timestamps (seconds or milliseconds), datetimes or numeric strings."""
    if value is None:
        return None
    if isinstance(value, datetime):
        return value.timestamp()
    try:
        ts = float(value)
    except (TypeError, ValueError):
        return None
    if ts > 1e11:
        ts /= 1000.0
    return ts


def _norm_text(value):
    return str(value).strip().lower() if value is not None else None


class AnalyticsCenter:
    """Computes statistics from the battle database."""

    def __init__(self, db_manager):
        self.db = db_manager
        self.last_run_time = None

    def _mark_run(self):
        self.last_run_time = datetime.now()

    def _players(self):
        return list(self.db.list_players())

    def _player_names(self):
        return {row["player_id"]: row["name"] for row in self._players()}

    def _name_to_id(self):
        mapping = {}
        for row in self._players():
            mapping[_norm_text(row["name"])] = row["player_id"]
            mapping[_norm_text(row["player_id"])] = row["player_id"]
        return mapping

    def _resolve_player_id(self, player):
        """Accepts a player ID, a Player-like object, or a player name."""
        if player is None:
            return None
        if hasattr(player, "player_id"):
            return player.player_id
        if isinstance(player, dict) and "player_id" in player:
            return player["player_id"]
        text = str(player)
        for row in self._players():
            if row["player_id"] == text:
                return text
        mapping = self._name_to_id()
        return mapping.get(_norm_text(text), text)

    def _games(self):
        """Games with player references normalized to player IDs and timestamps to seconds."""
        mapping = self._name_to_id()
        result = []
        for game in self.db.get_all_games():
            g = dict(game)
            g["player1_id"] = mapping.get(_norm_text(g["player1_id"]), g["player1_id"])
            g["player2_id"] = mapping.get(_norm_text(g["player2_id"]), g["player2_id"])
            if g.get("winner_id") is not None:
                g["winner_id"] = mapping.get(_norm_text(g["winner_id"]), g["winner_id"])
            g["_start"] = _to_timestamp(g["start_time"])
            g["_game_type"] = _norm_text(g["game_type"])
            result.append(g)
        return result

    # ------------------------------------------------------------------
    # activity ranking (sliding window, RFM-style frequency)
    # ------------------------------------------------------------------
    def get_activity_ranking(self, days=7, now=None):
        """Returns [(player name, battle count)] sorted by count desc for the last `days` days.

        Every registered player appears in the ranking, including players with zero battles.
        Ties keep player registration order.
        """
        self._mark_run()
        now = datetime.now().timestamp() if now is None else float(now)
        window_start = now - days * SECONDS_PER_DAY

        events = []
        for game in self._games():
            start = game["_start"]
            if start is None or start > now:
                continue
            events.append((start, (game["player1_id"], game["player2_id"])))
        events.sort(key=lambda e: e[0])

        window = deque()
        counts = Counter()

        def evict():
            while window and window[0][0] < window_start:
                _, old = window.popleft()
                counts.subtract(old)

        for start, pids in events:
            window.append((start, pids))
            counts.update(pids)
            evict()
        evict()

        names = self._player_names()
        players = self._players()
        ordered = []
        seen = set()
        for row in players:
            ordered.append((row["player_id"], row["name"]))
            seen.add(row["player_id"])
        for pid in counts:
            if pid not in seen:
                ordered.append((pid, names.get(pid, pid)))
                seen.add(pid)
        indexed = list(enumerate(ordered))
        indexed.sort(key=lambda item: (-max(0, counts.get(item[1][0], 0)), item[0]))
        return [(name, max(0, counts.get(pid, 0))) for _, (pid, name) in indexed]

    # ------------------------------------------------------------------
    # win rates
    # ------------------------------------------------------------------
    def _games_for(self, player_id, game_type=None):
        """All recorded battles (finished or still running) in which the player took part."""
        gt = _norm_text(game_type) if game_type else None
        result = []
        for game in self._games():
            if player_id not in (game["player1_id"], game["player2_id"]):
                continue
            if gt and game["_game_type"] != gt:
                continue
            result.append(game)
        return result

    def get_win_rate(self, player_id, game_type=None):
        pid = self._resolve_player_id(player_id)
        games = self._games_for(pid, game_type)
        if not games:
            return 0.0
        wins = sum(1 for g in games if g["winner_id"] == pid)
        return wins / len(games)

    @staticmethod
    def _period_label(timestamp, period_type):
        dt = datetime.fromtimestamp(float(timestamp))
        if period_type == "weekly":
            year, week, _ = dt.isocalendar()
            return f"{year}-W{week:02d}"
        return f"{dt.year}-{dt.month:02d}"

    def _experience_counts(self):
        counts = Counter()
        for game in self._games():
            counts[game["player1_id"]] += 1
            counts[game["player2_id"]] += 1
        return counts

    def get_win_rate_breakdown(self, player_id, period_type="weekly", game_type=None):
        """Win rate grouped by game type, weekly/monthly period and opponent level."""
        if period_type not in ("weekly", "monthly"):
            raise ValueError("period_type 必须为 weekly 或 monthly")
        self._mark_run()
        pid = self._resolve_player_id(player_id)
        experience = self._experience_counts()
        groups = {}
        for game in self._games_for(pid, game_type):
            opponent = game["player2_id"] if game["player1_id"] == pid else game["player1_id"]
            key = (
                game["_game_type"],
                self._period_label(game["_start"], period_type),
                classify_opponent_level(experience.get(opponent, 0)),
            )
            entry = groups.setdefault(key, [0, 0])
            entry[0] += 1
            if game["winner_id"] == pid:
                entry[1] += 1
        rows = []
        for key in sorted(groups):
            games, wins = groups[key]
            rows.append({
                "gameType": key[0],
                "periodType": period_type,
                "period": key[1],
                "opponentLevel": key[2],
                "games": games,
                "wins": wins,
                "winRate": round(wins / games, 4),
            })
        return rows

    # ------------------------------------------------------------------
    # opening behaviour analysis
    # ------------------------------------------------------------------
    def mine_opening_sequences(self, game_type="gomoku", opening_length=10, min_support=2,
                               max_length=3, top_n=10):
        """Mines frequent move sequences from the opening phase (PrefixSpan)."""
        self._mark_run()
        sequences = [tuple(coords[:opening_length])
                     for coords in self.db.get_move_sequences(game_type).values() if coords]
        if not sequences:
            return []
        support_threshold = max(1, min(min_support, len(sequences)))
        raw = prefixspan(sequences, support_threshold, max_length)
        patterns = [
            {"sequence": " -> ".join(pattern), "support": support, "length": len(pattern)}
            for pattern, support in raw if len(pattern) >= 2
        ]
        patterns.sort(key=lambda p: (-p["support"], -p["length"], p["sequence"]))
        return [{"sequence": p["sequence"], "support": p["support"]} for p in patterns[:top_n]]

    def build_opening_heatmap(self, game_type="gomoku", opening_length=10):
        self._mark_run()
        counts = Counter()
        for coords in self.db.get_move_sequences(game_type).values():
            counts.update(coords[:opening_length])
        ascii_output = render_heatmap(counts, BOARD_SIZE, BOARD_SIZE)
        patterns = self.mine_opening_sequences(game_type, opening_length)
        return {
            "asciiOutput": ascii_output,
            "generatedAt": datetime.now(),
            "patterns": patterns,
        }

    # ------------------------------------------------------------------
    # export
    # ------------------------------------------------------------------
    def export_report(self, kind, file_path, game_type="gomoku", period_type="monthly"):
        self._mark_run()
        if kind == "activity":
            ranking = self.get_activity_ranking(7)
            headers = ["rank", "player_name", "battle_count_7d"]
            rows = [(i, name, cnt) for i, (name, cnt) in enumerate(ranking, 1)]
            descriptions = [
                "rank: 7天内对战频率排名（1为最高）",
                "player_name: 玩家名称",
                "battle_count_7d: 最近7天参与对局次数（滑动窗口统计）",
            ]
        elif kind == "win_rate":
            headers = ["player_name", "game_type", "period_type", "period",
                       "opponent_level", "games", "wins", "win_rate"]
            rows = []
            for player in self._players():
                for item in self.get_win_rate_breakdown(player["player_id"], period_type):
                    rows.append((player["name"], item["gameType"], item["periodType"],
                                 item["period"], item["opponentLevel"], item["games"],
                                 item["wins"], f"{item['winRate']:.4f}"))
            descriptions = [
                "player_name: 玩家名称",
                "game_type: 游戏类型（gomoku/xiangqi）",
                "period_type: 统计周期类型（weekly/monthly）",
                "period: 统计周期标识",
                "opponent_level: 对手水平（novice/intermediate/expert）",
                "games: 对局数",
                "wins: 胜利次数",
                "win_rate: 胜率（0-1）",
            ]
        elif kind == "openings":
            patterns = self.mine_opening_sequences(game_type)
            headers = ["sequence", "support"]
            rows = [(p["sequence"], p["support"]) for p in patterns]
            descriptions = [
                "sequence: 高频开局移动序列（坐标按顺序，非必须连续）",
                "support: 包含该序列的对局数",
            ]
        else:
            raise ValueError(f"未知的导出类型: {kind}")
        write_csv(file_path, descriptions, headers, rows)
        return {
            "format": "CSV",
            "filePath": file_path,
            "headerDescription": " | ".join(descriptions),
        }

    def default_export_path(self, kind):
        return os.path.join(STORAGE_DIR, f"export_{kind}.csv")
