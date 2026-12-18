"""Command-line lobby: main menu, battle selection, history, analysis and configuration."""

import os
import time

from utils.config import BOARD_STYLES, ConfigManager
from data.database import DatabaseManager
from data.analytics import AnalyticsCenter
from game.player import PlayerManager
from game.gomoku import GomokuGame
from game.xiangqi import XiangqiGame

MAIN_MENU = ("开始新对战", "继续对战", "查看历史数据", "数据分析中心", "退出系统")
GAME_TYPE_NAMES = {"gomoku": "五子棋", "xiangqi": "中国象棋"}
STATUS_NAMES = {"ongoing": "进行中", "finished": "已结束", "abandoned": "已放弃"}


def format_time(ts):
    if ts is None:
        return "-"
    return time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(ts))


class GameApp:
    def __init__(self, config_manager=None, db_manager=None):
        self.config = config_manager or ConfigManager()
        self.db = db_manager or DatabaseManager(self.config.database_path)
        self.players = PlayerManager(self.db)
        self.analytics = AnalyticsCenter(self.db)
        self.recovered = not self.config.get("clean_exit", True)
        self.config.set("clean_exit", False)
        self._running = True

    # ------------------------------------------------------------ utilities
    def _input(self, prompt):
        return input(prompt).strip()

    def _read_option(self, prompt, options):
        while True:
            raw = self._input(prompt)
            if raw in options:
                return raw
            print("输入无效，请输入列表中的数字编号。")

    def _player_name_map(self):
        return {p.player_id: p.name for p in self.players.list_players()}

    # ------------------------------------------------------------ main loop
    def run(self):
        print("=== 棋类对战与数据统计系统 ===")
        if self.recovered:
            print("检测到上次异常退出，未完成的对战可在「继续对战」中恢复。")
        while self._running:
            print("\n----- 主菜单 -----")
            for i, item in enumerate(MAIN_MENU, 1):
                print(f"{i}. {item}")
            choice = self._read_option("请输入功能编号 (1-5): ", ["1", "2", "3", "4", "5"])
            if choice == "1":
                self.start_new_battle()
            elif choice == "2":
                self.continue_battle()
            elif choice == "3":
                self.view_history()
            elif choice == "4":
                self.analysis_center()
            elif choice == "5":
                self._running = False
        print("系统已退出，感谢使用。")

    def shutdown(self):
        self.config.set("clean_exit", True)
        self.db.close()

    # ------------------------------------------------------------ player selection
    def _select_player(self, title, exclude_id=None):
        while True:
            players = self.players.list_players()
            print(f"--- {title} ---")
            if not players:
                print("（暂无玩家档案）")
            for i, p in enumerate(players, 1):
                print(f"{i}. {p.name} (ID {p.player_id})")
            print("n. 新建玩家    0. 取消")
            raw = self._input("请选择玩家编号: ").lower()
            if raw == "0":
                return None
            if raw == "n":
                name = self._input("请输入新玩家名称(1-12个非空白字符): ")
                created = self.players.create_player(name)
                if created is None:
                    print("创建失败：名称无效或已存在。")
                else:
                    print(f"已创建玩家 {created.name} (ID {created.player_id})")
                continue
            if raw.isdigit() and 1 <= int(raw) <= len(players):
                player = players[int(raw) - 1]
                if exclude_id is not None and player.player_id == exclude_id:
                    print("两名玩家不能相同，请重新选择。")
                    continue
                return player
            print("输入无效，请输入列表中的编号。")

    # ------------------------------------------------------------ battles
    def start_new_battle(self):
        print("1. 五子棋   2. 中国象棋   3. 系统配置   0. 返回")
        choice = self._read_option("请选择: ", ["0", "1", "2", "3"])
        if choice == "0":
            return
        if choice == "3":
            self.system_config()
            return
        game_cls = GomokuGame if choice == "1" else XiangqiGame
        p1 = self._select_player("选择玩家1（五子棋黑方 / 象棋红方，先手）")
        if p1 is None:
            return
        p2 = self._select_player("选择玩家2", exclude_id=p1.player_id)
        if p2 is None:
            return
        game = game_cls(p1, p2, self.db, self.config)
        game.run()

    def continue_battle(self):
        records = self.db.list_unfinished_games()
        if not records:
            print("没有未完成的对战。")
            return
        print("--- 未完成的对战 ---")
        for i, r in enumerate(records, 1):
            print(f"{i}. #{r['game_id']} [{GAME_TYPE_NAMES.get(r['game_type'], r['game_type'])}] "
                  f"{r['player1_name']} vs {r['player2_name']} | 已走 {r['total_moves']} 手 | "
                  f"开始于 {format_time(r['start_time'])}")
        print("0. 返回")
        options = ["0"] + [str(i) for i in range(1, len(records) + 1)]
        choice = self._read_option("请选择要继续的对战: ", options)
        if choice == "0":
            return
        record = records[int(choice) - 1]
        p1 = self.players.get_player(record["player1_id"])
        p2 = self.players.get_player(record["player2_id"])
        if p1 is None or p2 is None:
            print("对战玩家档案已被删除，无法继续该对战。")
            return
        game_cls = GomokuGame if record["game_type"] == "gomoku" else XiangqiGame
        game = game_cls(p1, p2, self.db, self.config)
        game.restore(record)
        game.run()

    # ------------------------------------------------------------ history
    def view_history(self):
        rows = self.db.list_games()
        if not rows:
            print("暂无历史对战记录。")
            return
        names = self._player_name_map()
        print(f"{'ID':>4} {'类型':<8} {'玩家1':<12} {'玩家2':<12} {'开始时间':<19} "
              f"{'结束时间':<19} {'手数':>4} {'胜者':<12} {'状态'}")
        for r in rows:
            winner = names.get(r["winner_id"], "已删除玩家") if r["winner_id"] else "-"
            print(f"{r['game_id']:>4} {GAME_TYPE_NAMES.get(r['game_type'], r['game_type']):<8} "
                  f"{r['player1_name']:<12} {r['player2_name']:<12} "
                  f"{format_time(r['start_time']):<19} {format_time(r['end_time']):<19} "
                  f"{r['total_moves']:>4} {winner:<12} {STATUS_NAMES.get(r['status'], r['status'])}")

    # ------------------------------------------------------------ analysis
    def analysis_center(self):
        while True:
            print("\n--- 数据分析中心 ---")
            print("1. 近7日对战频次排行")
            print("2. 胜率统计（按类型 / 时间段 / 对手等级）")
            print("3. 开局热力图（五子棋）")
            print("4. 高频走子序列挖掘")
            print("5. 导出分析结果 (CSV)")
            print("0. 返回")
            choice = self._read_option("请选择: ", ["0", "1", "2", "3", "4", "5"])
            if choice == "0":
                return
            if choice == "1":
                self._show_activity()
            elif choice == "2":
                self._show_win_rates()
            elif choice == "3":
                grid = self.analytics.get_opening_heatmap("gomoku")
                print(self.analytics.render_heatmap(grid))
            elif choice == "4":
                self._show_patterns()
            elif choice == "5":
                self._export_menu()

    def _show_activity(self):
        ranking = self.analytics.get_activity_ranking(7)
        if not ranking:
            print("近7日暂无对战数据。")
            return
        print("近7日对战频次排行（滑动窗口统计）")
        for i, (name, count) in enumerate(ranking, 1):
            print(f"{i:>2}. {name:<12} {count} 场")

    def _pick_game_type(self):
        print("1. 全部  2. 五子棋  3. 中国象棋")
        choice = self._read_option("请选择游戏类型: ", ["1", "2", "3"])
        return {"1": None, "2": "gomoku", "3": "xiangqi"}[choice]

    def _show_win_rates(self):
        player = self._select_player("选择要统计的玩家")
        if player is None:
            return
        game_type = self._pick_game_type()
        rate = self.analytics.get_win_rate(player.player_id, game_type)
        games = self.analytics.get_games_count(player.player_id, game_type)
        print(f"{player.name} 胜率: {rate:.2%}（已完成 {games} 场）")
        print("-- 按周 --")
        for label, n, r in self.analytics.get_win_rate_by_period(player.player_id, "week", game_type):
            print(f"{label}: {n} 场, 胜率 {r:.2%}")
        print("-- 按月 --")
        for label, n, r in self.analytics.get_win_rate_by_period(player.player_id, "month", game_type):
            print(f"{label}: {n} 场, 胜率 {r:.2%}")
        print("-- 按对手等级 --")
        for lvl, n, r in self.analytics.get_win_rate_by_opponent_level(player.player_id, game_type):
            print(f"等级 {lvl}: {n} 场, 胜率 {r:.2%}")

    def _show_patterns(self):
        patterns = self.analytics.mine_move_patterns("gomoku")
        if not patterns:
            print("暂无足够的五子棋数据用于序列挖掘。")
            return
        print("高频走子序列（PrefixSpan）:")
        for pattern, support in patterns:
            print(f"  {' -> '.join(pattern)}  (出现于 {support} 场)")

    def _export_menu(self):
        print("1. 活跃度排行  2. 胜率统计  3. 高频走子序列  4. 开局热力图  0. 返回")
        choice = self._read_option("请选择导出内容: ", ["0", "1", "2", "3", "4"])
        if choice == "0":
            return
        kind = {"1": "activity", "2": "winrate", "3": "patterns", "4": "heatmap"}[choice]
        default = os.path.join(self.config.runtime_dir, f"{kind}_{int(time.time())}.csv")
        path = self._input(f"输出文件路径(回车默认 {default}): ") or default
        if choice == "1":
            out = self.analytics.export_activity_ranking(path, 7)
        elif choice == "2":
            out = self.analytics.export_win_rates(path)
        elif choice == "3":
            out = self.analytics.export_move_patterns(path, "gomoku")
        else:
            out = self.analytics.export_heatmap(path, "gomoku")
        print(f"分析结果已导出: {out}")

    # ------------------------------------------------------------ system config
    def system_config(self):
        while True:
            print("\n--- 系统配置 ---")
            print("1. 玩家档案管理")
            print("2. 切换棋盘显示样式")
            print("3. 清空所有系统数据")
            print("0. 返回")
            choice = self._read_option("请选择: ", ["0", "1", "2", "3"])
            if choice == "0":
                return
            if choice == "1":
                self._manage_players()
            elif choice == "2":
                self._switch_board_style()
            elif choice == "3":
                self._clear_all_data()

    def _manage_players(self):
        players = self.players.list_players()
        print("当前玩家档案:")
        if not players:
            print("（无）")
        for p in players:
            print(f"  ID {p.player_id}: {p.name}")
        print("1. 创建玩家  2. 删除玩家  0. 返回")
        choice = self._read_option("请选择: ", ["0", "1", "2"])
        if choice == "1":
            name = self._input("请输入玩家名称: ")
            created = self.players.create_player(name)
            print("创建成功。" if created else "创建失败：名称无效或已存在。")
        elif choice == "2":
            raw = self._input("请输入要删除的玩家ID: ")
            if raw.isdigit() and self.players.delete_player(int(raw)):
                print("玩家已删除（历史对战记录保留）。")
            else:
                print("删除失败：未找到该玩家ID。")

    def _switch_board_style(self):
        current = self.config.get_board_style()
        print(f"当前显示样式: {current}")
        print("1. compact（紧凑）  2. standard（标准）  3. expanded（扩展）  0. 返回")
        choice = self._read_option("请选择: ", ["0", "1", "2", "3"])
        if choice == "0":
            return
        style = BOARD_STYLES[int(choice) - 1]
        self.config.set_board_style(style)
        print(f"棋盘显示样式已切换为 {style}。")

    def _clear_all_data(self):
        confirm = self._input("此操作将删除所有对战记录与玩家档案，输入 YES 确认: ")
        if confirm != "YES":
            print("已取消清空操作。")
            return
        self.db.clear_all_data()
        self.config.reset_settings()
        self.config.clear_operation_log()
        print("系统数据已清空，配置已恢复默认。")
