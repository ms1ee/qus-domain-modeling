"""Data analysis center: activity ranking, win rates, opening mining, heatmap and CSV export."""
import csv
import time

SECONDS_PER_DAY = 86400
OPENING_MOVE_LIMIT = 10
HEAT_SCALE = ":-=+*#%@"
GOMOKU_SIZE = 15
GOMOKU_COLUMNS = "ABCDEFGHIJKLMNO"


def _prefixspan(projected, prefix, min_support, max_length, results):
    """Recursive PrefixSpan projection.

    projected: list of (sequence_tuple, start_index) pairs.
    Frequent sequential patterns are appended to results as (pattern, support).
    """
    if len(prefix) >= max_length:
        return
    candidates = {}
    for seq, start in projected:
        first_index = {}
        for i in range(start, len(seq)):
            first_index.setdefault(seq[i], i)
        for item, idx in first_index.items():
            candidates.setdefault(item, []).append((seq, idx + 1))
    for item in sorted(candidates):
        proj = candidates[item]
        if len(proj) < min_support:
            continue
        new_prefix = prefix + (item,)
        results.append((new_prefix, len(proj)))
        _prefixspan(proj, new_prefix, min_support, max_length, results)


def _parse_gomoku_position(text):
    if not isinstance(text, str):
        return None
    t = text.strip().upper()
    if len(t) < 2 or t[0] not in GOMOKU_COLUMNS:
        return None
    try:
        row = int(t[1:]) - 1
    except ValueError:
        return None
    col = GOMOKU_COLUMNS.index(t[0])
    if not (0 <= row < GOMOKU_SIZE):
        return None
    return row, col


class AnalyticsCenter:
    """Computes player statistics from stored battle records."""

    def __init__(self, db_manager):
        self.db = db_manager

    def _window_counts(self, days):
        """Sliding window over the last `days` days: battle count per player."""
        cutoff = int(time.time()) - days * SECONDS_PER_DAY
        counts = {}
        for game in self.db.fetch_games_since(cutoff):
            for pid in (game["player1_id"], game["player2_id"]):
                counts[pid] = counts.get(pid, 0) + 1
        return counts

    def get_activity_ranking(self, days):
        """Return [(player name, battle count)] for players with battles in the window.

        Sorted by count descending; ties keep registration order.
        """
        counts = self._window_counts(days)
        names = {p["player_id"]: p["name"] for p in self.db.fetch_players()}
        order = {p["player_id"]: index for index, p in enumerate(self.db.fetch_players())}
        ranked = sorted(
            (pid for pid, n in counts.items() if n > 0),
            key=lambda pid: (-counts[pid], order.get(pid, 0)),
        )
        return [(names.get(pid, str(pid)), counts[pid]) for pid in ranked]

    def _player_games(self, player_id, game_type=None):
        """All battles the player took part in (any status except abandoned)."""
        pid = getattr(player_id, "player_id", player_id)
        games = []
        for game in self.db.fetch_all_games():
            if game["status"] == "abandoned":
                continue
            if pid not in (game["player1_id"], game["player2_id"]):
                continue
            if game_type is not None and game["game_type"] != game_type:
                continue
            games.append(game)
        return games

    def get_win_rate(self, player_id, game_type=None):
        """Win rate as a fraction (0.0-1.0) of the player's battles."""
        pid = getattr(player_id, "player_id", player_id)
        if pid is None:
            return 0.0
        games = self._player_games(pid, game_type)
        if not games:
            return 0.0
        wins = sum(1 for g in games if g["winner_id"] is not None and g["winner_id"] == pid)
        return wins / len(games)

    def get_win_rate_by_period(self, player_id, period="weekly", game_type=None):
        """Return {period_key: win_rate fraction}; period is 'weekly' or 'monthly'."""
        if period not in ("weekly", "monthly"):
            raise ValueError("period must be 'weekly' or 'monthly'")
        pid = getattr(player_id, "player_id", player_id)
        fmt = "%Y-W%W" if period == "weekly" else "%Y-%m"
        buckets = {}
        for game in self._player_games(pid, game_type):
            ts = game["end_time"] or game["start_time"]
            key = time.strftime(fmt, time.localtime(ts))
            wins_total = buckets.setdefault(key, [0, 0])
            wins_total[1] += 1
            if game["winner_id"] == pid:
                wins_total[0] += 1
        return {key: wins / total for key, (wins, total) in sorted(buckets.items())}

    @staticmethod
    def opponent_level_name(finished_count):
        if finished_count < 5:
            return "新手"
        if finished_count < 20:
            return "进阶"
        return "高手"

    def get_win_rate_by_opponent_level(self, player_id, game_type=None):
        """Return {opponent level: win_rate fraction}; level is judged by opponent's finished battles."""
        pid = getattr(player_id, "player_id", player_id)
        level_cache = {}
        buckets = {}
        for game in self._player_games(pid, game_type):
            opponent = game["player2_id"] if game["player1_id"] == pid else game["player1_id"]
            if opponent not in level_cache:
                level_cache[opponent] = self.opponent_level_name(
                    self.db.count_finished_games(opponent)
                )
            level = level_cache[opponent]
            wins_total = buckets.setdefault(level, [0, 0])
            wins_total[1] += 1
            if game["winner_id"] == pid:
                wins_total[0] += 1
        return {level: wins / total for level, (wins, total) in buckets.items()}

    def mine_opening_patterns(self, game_type="gomoku", min_support=2, max_length=3,
                              opening_moves=OPENING_MOVE_LIMIT):
        """Mine frequent move sequences from the opening phase with PrefixSpan.

        Returns a list of (pattern_tuple, support) sorted by support descending.
        """
        projected = []
        for game in self.db.fetch_finished_games(game_type=game_type):
            moves = (game["move_sequence"] or "").split()[:opening_moves]
            if moves:
                projected.append((tuple(moves), 0))
        results = []
        _prefixspan(projected, (), min_support, max_length, results)
        results.sort(key=lambda item: (-item[1], len(item[0]), item[0]))
        return results

    def build_opening_matrix(self, game_type="gomoku", opening_moves=OPENING_MOVE_LIMIT):
        matrix = [[0] * GOMOKU_SIZE for _ in range(GOMOKU_SIZE)]
        for game in self.db.fetch_finished_games(game_type=game_type):
            for text in (game["move_sequence"] or "").split()[:opening_moves]:
                pos = _parse_gomoku_position(text)
                if pos is not None:
                    matrix[pos[0]][pos[1]] += 1
        return matrix

    def render_opening_heatmap(self, game_type="gomoku", opening_moves=OPENING_MOVE_LIMIT):
        """Return an ASCII heatmap of opening move frequency."""
        matrix = self.build_opening_matrix(game_type, opening_moves)
        peak = max(max(row) for row in matrix)
        if peak == 0:
            return "暂无开局数据，无法生成热力图。"
        scale = HEAT_SCALE
        lines = ["开局热力图（前%d手）" % opening_moves, "   " + "".join(GOMOKU_COLUMNS)]
        for r, row in enumerate(matrix):
            cells = []
            for value in row:
                if value == 0:
                    cells.append(".")
                else:
                    idx = min(len(scale) - 1, int(value / peak * (len(scale) - 1) + 0.5))
                    cells.append(scale[idx])
            lines.append(f"{r + 1:>2} " + "".join(cells))
        lines.append("图例: '.'=无落子  ':' 到 '@' 表示由低到高的落子频率")
        return "\n".join(lines)

    def _write_csv(self, file_path, description, header, rows):
        with open(file_path, "w", newline="", encoding="utf-8-sig") as handle:
            writer = csv.writer(handle)
            for line in description:
                writer.writerow([f"# {line}"])
            writer.writerow(header)
            writer.writerows(rows)
        return len(rows)

    def export_player_statistics(self, file_path):
        """Export per-player statistics to CSV. Returns number of data rows written."""
        counts = self._window_counts(7)
        description = [
            "字段说明 Field descriptions:",
            "player_id: 玩家编号 Player identifier",
            "player_name: 玩家名称 Player name",
            "battles_last_7_days: 最近7天对局数（滑动窗口） Battles in the last 7 days",
            "finished_games: 已结束对局数 Finished battles",
            "wins: 胜场数 Wins",
            "win_rate: 总胜率（0-1） Overall win rate (0-1)",
            "gomoku_win_rate: 五子棋胜率（0-1） Gomoku win rate (0-1)",
            "xiangqi_win_rate: 象棋胜率（0-1） Xiangqi win rate (0-1)",
            "opponent_level: 玩家等级依据已结束对局数（新手<5, 进阶<20, 高手>=20） Level by finished battles",
        ]
        header = ["player_id", "player_name", "battles_last_7_days", "finished_games",
                  "wins", "win_rate", "gomoku_win_rate", "xiangqi_win_rate", "opponent_level"]
        rows = []
        for player in self.db.fetch_players():
            pid = player["player_id"]
            finished = self.db.fetch_finished_games(player_id=pid)
            wins = sum(1 for g in finished if g["winner_id"] == pid)
            rows.append([
                pid,
                player["name"],
                counts.get(pid, 0),
                len(finished),
                wins,
                f"{self.get_win_rate(pid):.4f}",
                f"{self.get_win_rate(pid, 'gomoku'):.4f}",
                f"{self.get_win_rate(pid, 'xiangqi'):.4f}",
                self.opponent_level_name(self.db.count_finished_games(pid)),
            ])
        return self._write_csv(file_path, description, header, rows)

    def export_opening_patterns(self, file_path, min_support=2, max_length=3):
        """Export mined opening sequence patterns to CSV. Returns number of data rows."""
        description = [
            "字段说明 Field descriptions:",
            "pattern: 高频开局走法序列（五子棋，按顺序，非必须连续） Frequent opening move sequence",
            "length: 序列长度 Pattern length",
            "support: 支持度（出现的对局数） Number of games containing the pattern",
        ]
        header = ["pattern", "length", "support"]
        rows = [
            [" -> ".join(pattern), len(pattern), support]
            for pattern, support in self.mine_opening_patterns(
                "gomoku", min_support=min_support, max_length=max_length)
        ]
        return self._write_csv(file_path, description, header, rows)
