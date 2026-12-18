"""Command line interface: main menu, battle flow, history, analysis and configuration."""

import os
import time
import unicodedata
from datetime import datetime

from data.database import DatabaseManager
from data.analytics import AnalyticsCenter
from game.gomoku import GomokuGame
from game.xiangqi import XiangqiGame
from game.player import Player, PlayerManager
from utils.config import ConfigManager, DISPLAY_STYLES, DISPLAY_STYLE_NAMES

GAME_CLASSES = {"gomoku": GomokuGame, "xiangqi": XiangqiGame}
GAME_NAMES = {"gomoku": "五子棋", "xiangqi": "中国象棋"}
DEFAULT_DB_PATH = "gomoku_xiangqi.db"
DEFAULT_CONFIG_PATH = "gomoku_xiangqi_config.json"

MAIN_MENU = (
    "Start New Battle（开始新对局）",
    "Continue Battle（继续对局）",
    "View Historical Data（查看历史数据）",
    "Data Analysis Center（数据分析中心）",
    "Exit System（退出系统）",
)


def _ask(prompt):
    return input(prompt).strip()


def _parse_choice(raw, low, high):
    if raw.isdecimal() and low <= int(raw) <= high:
        return int(raw)
    return None


def _read_index(prompt, low, high):
    while True:
        value = _parse_choice(_ask(prompt), low, high)
        if value is not None:
            return value
        print(f"输入无效，请输入 {low} 到 {high} 之间的数字。")


def format_time(ts):
    if ts is None:
        return "-"
    return datetime.fromtimestamp(float(ts)).strftime("%Y-%m-%d %H:%M:%S")


def _text_width(text):
    return sum(2 if unicodedata.east_asian_width(ch) in ("W", "F") else 1 for ch in str(text))


def print_table(headers, rows):
    rows = [[str(cell) for cell in row] for row in rows]
    widths = [_text_width(h) for h in headers]
    for row in rows:
        for i, cell in enumerate(row):
            widths[i] = max(widths[i], _text_width(cell))

    def fmt(cells):
        return " | ".join(cell + " " * (widths[i] - _text_width(cell)) for i, cell in enumerate(cells))

    print(fmt([str(h) for h in headers]))
    print("-+-".join("-" * w for w in widths))
    for row in rows:
        print(fmt(row))


class App:
    """Owns the database, configuration and services, and drives the menus."""

    def __init__(self, db_path=DEFAULT_DB_PATH, config_path=DEFAULT_CONFIG_PATH):
        self.db = DatabaseManager(db_path)
        self.config = ConfigManager(config_path)
        self.player_manager = PlayerManager(self.db)
        self.analytics = AnalyticsCenter(self.db)
        self._closed = False

    # ------------------------------------------------------------------ core
    def close(self):
        if self._closed:
            return
        self._closed = True
        now = time.time()
        self.config.set("last_exit_time", now)
        self.db.set_config_value("last_exit_time", str(now))
        self.config.save()
        self.db.close()

    def run(self):
        print("=" * 44)
        print("        棋类对战与数据统计系统")
        print("=" * 44)
        self._report_unfinished()
        while True:
            print("\n========== 主菜单 ==========")
            for index, label in enumerate(MAIN_MENU, 1):
                print(f"  {index}. {label}")
            print("  (输入 c 进入系统配置)")
            raw = _ask("请输入功能编号: ")
            if raw.lower() == "c":
                self.system_config_menu()
                continue
            choice = _parse_choice(raw, 1, 5)
            if choice is None:
                print("输入无效，请输入 1 到 5 之间的数字。")
                continue
            if choice == 1:
                self.start_new_battle()
            elif choice == 2:
                self.continue_battle()
            elif choice == 3:
                self.view_history()
            elif choice == 4:
                self.analysis_center()
            else:
                print("感谢使用，再见！")
                break
        self.close()

    def _report_unfinished(self):
        unfinished = self.db.list_unfinished_games()
        if unfinished:
            print(f"检测到 {len(unfinished)} 个未完成对局（可能因上次异常退出），可通过 Continue Battle 恢复。")

    def _player_name(self, player_id):
        row = self.db.get_player(player_id)
        return row["name"] if row else "(已删除)"

    def _load_player(self, player_id):
        player = self.player_manager.get_player(player_id)
        return player if player is not None else Player(player_id, "(已删除)")

    def _choose_player(self, title, exclude=None):
        players = self.player_manager.list_players()
        candidates = [p for p in players if exclude is None or p.player_id != exclude.player_id]
        print(title)
        for index, player in enumerate(candidates, 1):
            print(f"  {index}. {player.name}")
        print("  0. 返回")
        if not candidates:
            print("没有可选择的玩家。")
            return None
        idx = _read_index("> ", 0, len(candidates))
        return None if idx == 0 else candidates[idx - 1]

    def _choose_game_type(self, allow_all=False):
        high = 3 if allow_all else 2
        print("选择游戏类型: 1. 五子棋  2. 中国象棋" + ("  3. 全部" if allow_all else "") + "  0. 返回")
        idx = _read_index("> ", 0, high)
        if idx == 0:
            return False, None
        if idx == 3:
            return True, None
        return True, ["gomoku", "xiangqi"][idx - 1]

    # ------------------------------------------------------- battle handling
    def _run_game(self, game):
        try:
            result = game.play()
        except (KeyboardInterrupt, EOFError):
            game.suspend()
            print("\n对局已中断，当前进度已保存。")
            return
        if result == "suspended":
            print("对局已保存，可通过 Continue Battle 继续。")

    def start_new_battle(self):
        print("\n--- 开始新对局 ---")
        ok, game_type = self._choose_game_type()
        if not ok:
            return
        if len(self.player_manager.list_players()) < 2:
            print("玩家数量不足两人，请先在系统配置中创建玩家。")
            return
        first = self._choose_player("请选择先手玩家（五子棋为黑方，象棋为红方）")
        if first is None:
            return
        second = self._choose_player("请选择后手玩家", exclude=first)
        if second is None:
            return
        game = GAME_CLASSES[game_type](first, second, self.db, self.config)
        game.start_new()
        print(f"{GAME_NAMES[game_type]} 对局开始：{first.name} vs {second.name}（对局编号 {game.game_id}）")
        self._run_game(game)

    def continue_battle(self):
        print("\n--- 继续对局 ---")
        unfinished = self.db.list_unfinished_games()
        if not unfinished:
            print("当前没有未完成的对局。")
            return
        rows = []
        for index, rec in enumerate(unfinished, 1):
            snapshot = rec.get("snapshot") or {}
            rows.append((
                index,
                rec["game_id"],
                GAME_NAMES.get(rec["game_type"], rec["game_type"]),
                self._player_name(rec["player1_id"]),
                self._player_name(rec["player2_id"]),
                format_time(rec["start_time"]),
                len(snapshot.get("moves", [])),
            ))
        print_table(["序号", "对局ID", "类型", "玩家1", "玩家2", "开始时间", "已走步数"], rows)
        idx = _read_index("选择要继续的对局序号 (0 返回): ", 0, len(unfinished))
        if idx == 0:
            return
        game = self._restore_game(unfinished[idx - 1])
        if game is not None:
            print("对局已恢复。")
            self._run_game(game)

    def _restore_game(self, rec):
        snapshot = rec.get("snapshot") or {}
        game_type = snapshot.get("game_type") or rec["game_type"]
        game_cls = GAME_CLASSES.get(game_type)
        if game_cls is None:
            print(f"未知的游戏类型：{game_type}")
            return None
        p1 = self._load_player(snapshot.get("player1_id") or rec["player1_id"])
        p2 = self._load_player(snapshot.get("player2_id") or rec["player2_id"])
        game = game_cls(p1, p2, self.db, self.config)
        try:
            game.restore(rec["game_id"], rec["start_time"], list(snapshot.get("moves", [])))
        except ValueError as exc:
            print(f"对局数据无法恢复：{exc}")
            return None
        return game

    # ------------------------------------------------------------ history
    def view_history(self):
        print("\n--- 历史对局 ---")
        games = self.db.list_games()
        if not games:
            print("暂无历史对局记录。")
            return
        rows = []
        for g in games:
            rows.append((
                g["game_id"],
                GAME_NAMES.get(g["game_type"], g["game_type"]),
                self._player_name(g["player1_id"]),
                self._player_name(g["player2_id"]),
                format_time(g["start_time"]),
                format_time(g["end_time"]),
                g["total_moves"],
                self._player_name(g["winner_id"]) if g["winner_id"] else ("和棋" if g["status"] == "finished" else "-"),
                g["status"],
            ))
        print_table(["对局ID", "类型", "玩家1", "玩家2", "开始时间", "结束时间", "步数", "胜者", "状态"], rows)
        raw = _ask("输入对局ID查看操作日志（回车返回）: ")
        if raw.isdecimal():
            logs = self.db.list_operation_logs(int(raw))
            if not logs:
                print("该对局没有操作日志。")
                return
            print_table(
                ["时间", "操作", "详情"],
                [(format_time(log["timestamp"]), log["operation_type"], log["detail"]) for log in logs],
            )

    # ---------------------------------------------------------- analysis
    def analysis_center(self):
        while True:
            print("\n--- 数据分析中心 ---")
            print("  1. 7-day battle frequency ranking（近7天对战频次排名）")
            print("  2. Win rate statistics（胜率统计）")
            print("  3. Opening analysis（开局序列挖掘与热力图）")
            print("  4. Export analysis to CSV（导出CSV）")
            print("  0. Back（返回）")
            choice = _read_index("请选择: ", 0, 4)
            if choice == 0:
                return
            if choice == 1:
                self._show_ranking()
            elif choice == 2:
                self._show_win_rate()
            elif choice == 3:
                self._show_opening()
            else:
                self._export_analysis()

    def _show_ranking(self):
        ranking = self.analytics.get_activity_ranking(7)
        if not ranking:
            print("最近7天没有对战记录。")
            return
        rows = [(i, name, count) for i, (name, count) in enumerate(ranking, 1)]
        print_table(["排名", "玩家", "近7天对战次数"], rows)

    def _show_win_rate(self):
        player = self._choose_player("选择要统计的玩家")
        if player is None:
            return
        ok, game_type = self._choose_game_type(allow_all=True)
        if not ok:
            return
        overall = self.analytics.get_win_rate(player.player_id, game_type)
        print(f"{player.name} 总胜率：{overall * 100:.2f}%")
        stats = self.analytics.get_win_rate_by_period(player.player_id, "weekly", game_type)
        if stats:
            print_table(
                ["周期开始", "对手等级", "胜场", "总场次", "胜率"],
                [(s["periodStart"], s["opponentLevel"], s["wins"], s["total"],
                  f"{s['winRate'] * 100:.2f}%") for s in stats],
            )
        else:
            print("该玩家暂无已完成的对局。")

    def _show_opening(self):
        ok, game_type = self._choose_game_type()
        if not ok:
            return
        patterns = self.analytics.mine_opening_patterns(game_type)
        if not patterns:
            print("暂无足够的已完成对局用于开局分析。")
            return
        print("高频开局序列（Top 10）：")
        print_table(
            ["序号", "序列", "支持度"],
            [(i, p["sequence"], p["support"]) for i, p in enumerate(patterns[:10], 1)],
        )
        heatmap = self.analytics.build_opening_heatmap(game_type)
        print(heatmap["asciiOutput"])

    def _export_analysis(self):
        print("1. 近7天对战频次排名 CSV  2. 玩家胜率统计 CSV  0. 返回")
        choice = _read_index("> ", 0, 2)
        if choice == 0:
            return
        if choice == 1:
            path = _ask("导出路径（回车默认 exports/ranking_7days.csv）: ") or "exports/ranking_7days.csv"
            exported = self.analytics.export_ranking_csv(path, 7)
        else:
            player = self._choose_player("选择要导出的玩家")
            if player is None:
                return
            path = _ask(f"导出路径（回车默认 exports/win_rate_{player.player_id}.csv）: ") or \
                f"exports/win_rate_{player.player_id}.csv"
            exported = self.analytics.export_win_rate_csv(path, player.player_id)
        print(f"已导出到：{os.path.abspath(exported)}")

    # ------------------------------------------------------ configuration
    def system_config_menu(self):
        while True:
            print("\n--- 系统配置 ---")
            print("  1. 玩家管理（创建/删除玩家ID）")
            print(f"  2. 棋盘显示样式（当前：{DISPLAY_STYLE_NAMES.get(self.config.get_display_style())}）")
            print("  3. 清空所有系统数据（恢复默认状态）")
            print("  0. 返回")
            choice = _read_index("请选择: ", 0, 3)
            if choice == 0:
                return
            if choice == 1:
                self._player_management()
            elif choice == 2:
                self._switch_display_style()
            else:
                self._clear_all_data()

    def _player_management(self):
        while True:
            print("\n--- 玩家管理 ---")
            print("  1. 查看玩家列表  2. 创建玩家  3. 删除玩家  0. 返回")
            choice = _read_index("请选择: ", 0, 3)
            if choice == 0:
                return
            if choice == 1:
                players = self.player_manager.list_players()
                if not players:
                    print("暂无玩家。")
                else:
                    print_table(["玩家ID", "名称"], [(p.player_id, p.name) for p in players])
            elif choice == 2:
                name = _ask("请输入玩家名称（1-20字符，不可重复）: ")
                player = self.player_manager.create_player(name)
                if player is None:
                    print("创建失败：名称无效或已存在。")
                else:
                    print(f"玩家创建成功，玩家ID：{player.player_id}")
            else:
                player = self._choose_player("选择要删除的玩家")
                if player is None:
                    continue
                if _ask(f"确认删除玩家 {player.name}？(y/n): ").lower() == "y":
                    if self.player_manager.delete_player(player.player_id):
                        print("玩家已删除。")
                    else:
                        print("删除失败。")

    def _switch_display_style(self):
        print("选择棋盘显示样式: 1. 紧凑模式  2. 标准模式  3. 扩展模式  0. 返回")
        choice = _read_index("> ", 0, 3)
        if choice == 0:
            return
        style = DISPLAY_STYLES[choice - 1]
        self.config.set_display_style(style)
        self.config.save()
        print(f"棋盘显示样式已切换为：{DISPLAY_STYLE_NAMES[style]}")

    def _clear_all_data(self):
        confirm = _ask("此操作将清空所有对局、玩家与配置数据，输入 YES 确认: ")
        if confirm != "YES":
            print("已取消清空操作。")
            return
        self.db.clear_all()
        self.config.reset()
        self.config.save()
        print("系统数据已清空，已恢复为默认状态。")


def main():
    app = App()
    try:
        app.run()
    except (KeyboardInterrupt, EOFError):
        print("\n检测到中断，正在保存数据...")
        app.close()
        print("已退出。")
