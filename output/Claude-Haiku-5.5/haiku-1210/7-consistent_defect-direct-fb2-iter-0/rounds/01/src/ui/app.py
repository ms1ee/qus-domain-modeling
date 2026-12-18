"""Command-line user interface: main menu, battles, history, analysis and settings."""

import os
import time

from data.analytics import AnalyticsCenter
from data.database import STATUS_UNFINISHED
from game.gomoku import GomokuGame
from game.player import MAX_PLAYER_PROFILES, PlayerManager
from game.xiangqi import XiangqiGame
from utils.config import PROJECT_ROOT

GAME_NAMES = {"gomoku": "五子棋", "xiangqi": "中国象棋"}
STYLE_CHOICES = {"1": "compact", "2": "standard", "3": "expanded"}
STYLE_NAMES = {"compact": "紧凑", "standard": "标准", "expanded": "扩展"}

MAIN_MENU = """
==============================
      棋类对战与数据系统
==============================
1. 开始新对局
2. 继续对局
3. 查看历史数据
4. 数据分析中心
5. 退出系统
（输入 S 进入系统配置）
"""


class App:
    """Top-level interactive controller."""

    def __init__(self, db_manager, config_manager):
        self.db = db_manager
        self.config = config_manager
        self.players = PlayerManager(db_manager)
        self.analytics = AnalyticsCenter(db_manager)

    def run(self):
        try:
            self._startup_notice()
            while True:
                print(MAIN_MENU)
                choice = input("请输入功能编号: ").strip()
                if choice == "1":
                    self.start_new_battle()
                elif choice == "2":
                    self.continue_battle()
                elif choice == "3":
                    self.view_history()
                elif choice == "4":
                    self.analysis_center()
                elif choice == "5":
                    print("已退出系统，感谢使用。")
                    return
                elif choice.lower() == "s":
                    self.system_config()
                else:
                    print("输入错误：请输入 1-5 之间的数字（或 S 进入系统配置）。")
        except (EOFError, KeyboardInterrupt):
            print("\n检测到退出信号，系统已退出（未完成对局已自动保存）。")

    # ----- helpers -----
    def _startup_notice(self):
        unfinished = self.db.list_games(status=STATUS_UNFINISHED)
        if not unfinished:
            return
        ids = ", ".join(f"#{g['game_id']}" for g in unfinished)
        active = self.config.get_active_game_id()
        if active is not None:
            print(f"提示：上次未正常结束的对局 #{active} 已通过缓存数据保存。")
        print(f"提示：检测到 {len(unfinished)} 局未完成对局（{ids}），可选择“继续对局”恢复。")

    def _player_name(self, player_id):
        player = self.players.get_player(player_id)
        return player.name if player else f"(已删除#{player_id})"

    @staticmethod
    def _fmt_time(ts):
        if not ts:
            return "-"
        return time.strftime("%Y-%m-%d %H:%M", time.localtime(ts))

    def _build_game(self, game_type, player1, player2):
        cls = GomokuGame if game_type == "gomoku" else XiangqiGame
        return cls(player1, player2, self.db, self.config)

    def _create_player(self):
        name = input("请输入新玩家名称（1-20 个字符）: ").strip()
        player = self.players.create_player(name)
        if player is None:
            print(f"创建失败：名称为空、名称已存在，或已达到 {MAX_PLAYER_PROFILES} 名玩家上限。")
        else:
            print(f"已创建玩家 [{player.player_id}] {player.name}")
        return player

    def _select_player(self, title, exclude_id=None, allow_create=True):
        """Let the user pick a player by ID. Returns a Player or None."""
        while True:
            players = self.players.list_players()
            print(f"\n{title}")
            if not players:
                print("  （暂无玩家档案）")
            for p in players:
                print(f"  [{p.player_id}] {p.name}")
            hint = "输入 n 新建玩家，" if allow_create else ""
            print(f"  {hint}输入 0 返回")
            choice = input("请输入编号: ").strip().lower()
            if choice == "0":
                return None
            if choice == "n" and allow_create:
                player = self._create_player()
                if player is not None and player.player_id != exclude_id:
                    return player
                if player is not None:
                    print("两名玩家不能相同，请重新选择。")
                continue
            if choice.isdigit():
                player = self.players.get_player(int(choice))
                if player is None:
                    print("未找到该玩家编号，请重新输入。")
                    continue
                if player.player_id == exclude_id:
                    print("两名玩家不能相同，请重新选择。")
                    continue
                return player
            print("输入错误，请输入玩家编号。")

    # ----- battles -----
    def start_new_battle(self):
        print("请选择对局类型：\n1. 五子棋\n2. 中国象棋\n0. 返回")
        choice = input("请输入编号: ").strip()
        if choice == "0":
            return
        if choice not in ("1", "2"):
            print("输入错误：请输入 0-2 之间的数字。")
            return
        game_type = "gomoku" if choice == "1" else "xiangqi"
        first = self._select_player("请选择第一位玩家（五子棋为黑方，象棋为红方）")
        if first is None:
            return
        second = self._select_player("请选择第二位玩家（五子棋为白方，象棋为黑方）",
                                     exclude_id=first.player_id)
        if second is None:
            return
        game = self._build_game(game_type, first, second)
        game.run()

    def continue_battle(self):
        games = self.db.list_games(status=STATUS_UNFINISHED)
        if not games:
            print("当前没有未完成的对局。")
            return
        print("未完成对局列表：")
        for g in games:
            moves = len(self.db.load_moves(g["game_id"]))
            print(f"  #{g['game_id']} [{GAME_NAMES.get(g['game_type'], g['game_type'])}] "
                  f"{self._player_name(g['player1_id'])} vs {self._player_name(g['player2_id'])}"
                  f"  已走 {moves} 手  开始于 {self._fmt_time(g['start_time'])}")
        text = input("请输入要继续的对局编号（0 返回）: ").strip()
        if not text.isdigit():
            print("输入错误：请输入对局编号。")
            return
        game_id = int(text)
        if game_id == 0:
            return
        record = self.db.get_game(game_id)
        if record is None or record["status"] != STATUS_UNFINISHED:
            print("未找到该未完成对局。")
            return
        player1 = self.players.get_player(record["player1_id"])
        player2 = self.players.get_player(record["player2_id"])
        if player1 is None or player2 is None:
            print("对局玩家档案已被删除，无法恢复。")
            return
        game = self._build_game(record["game_type"], player1, player2)
        if not game.resume(game_id):
            print("对局数据损坏，无法恢复。")
            return
        print(f"已恢复对局 #{game_id}。")
        game.run()

    def view_history(self):
        games = self.db.list_games()
        if not games:
            print("暂无历史对局记录。")
            return
        print(f"\n{'ID':>4}  {'类型':<8} {'玩家1':<10} {'玩家2':<10} {'开始时间':<17}"
              f"{'结束时间':<17} {'步数':>5}  {'胜者':<10} {'状态':<10} 结果")
        for g in games:
            winner = self._player_name(g["winner_id"]) if g["winner_id"] else "-"
            print(f"{g['game_id']:>4}  {GAME_NAMES.get(g['game_type'], g['game_type']):<8} "
                  f"{self._player_name(g['player1_id']):<10} "
                  f"{self._player_name(g['player2_id']):<10} "
                  f"{self._fmt_time(g['start_time']):<17} {self._fmt_time(g['end_time']):<17} "
                  f"{g['total_moves']:>5}  {winner:<10} {g['status']:<10} {g['result_reason']}")

    # ----- analysis center -----
    def analysis_center(self):
        while True:
            print("\n=== 数据分析中心 ===\n1. 近7天对战频率排行\n2. 胜率统计\n"
                  "3. 开局热力图与高频走法序列\n4. 导出分析结果(CSV)\n0. 返回")
            choice = input("请输入编号: ").strip()
            if choice == "0":
                return
            if choice == "1":
                self._show_activity()
            elif choice == "2":
                self._show_win_rate()
            elif choice == "3":
                self._show_heatmap()
            elif choice == "4":
                self._export_csv()
            else:
                print("输入错误：请输入 0-4 之间的数字。")

    def _show_activity(self):
        ranking = self.analytics.get_activity_ranking(days=7)
        print("\n近7天对战频率排行（滑动窗口统计）")
        if not ranking:
            print("  暂无玩家数据。")
        for rank, (name, count) in enumerate(ranking, start=1):
            print(f"  {rank:>2}. {name:<12} {count} 局")

    def _show_win_rate(self):
        player = self._select_player("请选择要统计的玩家", allow_create=False)
        if player is None:
            return
        print("1. 总体胜率  2. 按游戏类型  3. 按周统计  4. 按月统计  5. 按对手水平  0. 返回")
        choice = input("请输入编号: ").strip()
        if choice == "1":
            print(f"总体胜率: {self.analytics.get_win_rate(player.player_id):.2%}")
        elif choice == "2":
            for game_type, name in GAME_NAMES.items():
                rate = self.analytics.get_win_rate(player.player_id, game_type)
                print(f"{name}胜率: {rate:.2%}")
        elif choice in ("3", "4"):
            period = "week" if choice == "3" else "month"
            rates = self.analytics.get_win_rate_by_period(player.player_id, period)
            if not rates:
                print("暂无已完成对局。")
            for label, rate in rates.items():
                print(f"  {label}: {rate:.2%}")
        elif choice == "5":
            levels = {"strong": "强（对手胜率≥60%）", "medium": "中（40%-60%）",
                      "weak": "弱（对手胜率<40%）"}
            rates = self.analytics.get_win_rate_by_opponent_level(player.player_id)
            for level, rate in rates.items():
                print(f"  对手{levels[level]}: {rate:.2%}")
        elif choice == "0":
            return
        else:
            print("输入错误。")

    def _show_heatmap(self):
        print("请选择游戏类型：1. 五子棋  2. 中国象棋")
        choice = input("请输入编号: ").strip()
        if choice not in ("1", "2"):
            print("输入错误。")
            return
        game_type = "gomoku" if choice == "1" else "xiangqi"
        counts = self.analytics.get_opening_heatmap(game_type)
        print(self.analytics.render_heatmap(counts, game_type))
        sequences = self.analytics.mine_frequent_sequences(game_type, min_support=2,
                                                           max_length=3, opening_moves=10)
        print("\n高频开局走法序列（PrefixSpan，前10手）:")
        if not sequences:
            print("  暂无满足支持度的序列。")
        for pattern, support in sequences[:10]:
            print(f"  {' -> '.join(pattern):<24} 出现于 {support} 局")

    def _export_csv(self):
        default = os.path.join(PROJECT_ROOT, "data", "analysis_export.csv")
        path = input(f"请输入导出路径（回车使用默认 {default}）: ").strip() or default
        try:
            written = self.analytics.export_analysis_csv(path, days=7)
            print(f"分析结果已导出到: {written}")
        except OSError as exc:
            print(f"导出失败: {exc}")

    # ----- system configuration -----
    def system_config(self):
        while True:
            style = self.config.get_board_style()
            print(f"\n=== 系统配置 ===\n1. 玩家管理\n2. 棋盘显示样式（当前: {STYLE_NAMES[style]}）"
                  f"\n3. 清空所有数据\n0. 返回")
            choice = input("请输入编号: ").strip()
            if choice == "0":
                return
            if choice == "1":
                self._manage_players()
            elif choice == "2":
                self._switch_style()
            elif choice == "3":
                self._clear_all()
            else:
                print("输入错误：请输入 0-3 之间的数字。")

    def _manage_players(self):
        while True:
            players = self.players.list_players()
            print(f"\n玩家档案（{len(players)}/{MAX_PLAYER_PROFILES}）")
            for p in players:
                print(f"  [{p.player_id}] {p.name}")
            print("1. 新建玩家  2. 删除玩家  0. 返回")
            choice = input("请输入编号: ").strip()
            if choice == "0":
                return
            if choice == "1":
                self._create_player()
            elif choice == "2":
                text = input("请输入要删除的玩家编号: ").strip()
                if text.isdigit() and self.players.delete_player(int(text)):
                    print("玩家已删除（历史对局记录保留）。")
                else:
                    print("删除失败：玩家编号不存在。")
            else:
                print("输入错误。")

    def _switch_style(self):
        print("1. 紧凑 compact  2. 标准 standard  3. 扩展 expanded  0. 返回")
        choice = input("请输入编号: ").strip()
        if choice == "0":
            return
        style = STYLE_CHOICES.get(choice)
        if style is None:
            print("输入错误。")
            return
        self.config.set_board_style(style)
        print(f"棋盘样式已切换为: {STYLE_NAMES[style]}")

    def _clear_all(self):
        confirm = input("此操作将删除所有玩家与对局数据并恢复默认设置，输入 YES 确认: ").strip()
        if confirm != "YES":
            print("已取消清空操作。")
            return
        self.db.clear_all_data()
        self.config.reset()
        print("所有数据已清空，系统已恢复默认状态。")
