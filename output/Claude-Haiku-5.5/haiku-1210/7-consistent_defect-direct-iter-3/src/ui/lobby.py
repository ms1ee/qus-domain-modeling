"""Game lobby: main menu, battle flow, history viewing, analysis and configuration."""

import os
import time

from data.analytics import AnalyticsCenter, render_heatmap
from data.database import DatabaseManager
from game.gomoku import GomokuGame
from game.player import PlayerManager
from game.xiangqi import XiangqiGame
from utils.config import RUNTIME_DIR, ConfigManager, BOARD_STYLES


def _format_time(ts):
    if ts is None:
        return "-"
    return time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(float(ts)))


class GameLobby:
    """Top-level interactive controller of the system."""

    def __init__(self, db_path=None, config_path=None):
        self.config = ConfigManager(config_path)
        self.db = DatabaseManager(db_path or self.config.get_db_path())
        self.players = PlayerManager(self.db)
        self.analytics = AnalyticsCenter(self.db)

    # ----- startup / shutdown ---------------------------------------------

    def run(self):
        print("==========================================")
        print("  棋类对战与数据统计系统 (Board Game Hub)")
        print("==========================================")
        self._report_unfinished()
        try:
            while True:
                self._print_main_menu()
                choice = self._read_main_choice()
                if choice == "config":
                    self._config_menu()
                elif choice == 1:
                    self._start_new_battle()
                elif choice == 2:
                    self._continue_battle()
                elif choice == 3:
                    self._view_history()
                elif choice == 4:
                    self._analysis_center()
                else:
                    print("感谢使用，再见！")
                    break
        except (EOFError, KeyboardInterrupt):
            print("\n检测到退出信号，正在保存数据...")
        finally:
            self._shutdown()

    def _shutdown(self):
        try:
            ids = [row["game_id"] for row in self.db.get_unfinished_games()]
            self.config.record_unfinished_game_ids(ids)
            self.config.save()
        finally:
            self.db.close()

    def _report_unfinished(self):
        unfinished = self.db.get_unfinished_games()
        if unfinished:
            print(f"检测到 {len(unfinished)} 场未完成的对局，可通过 '2. Continue Battle' 继续。")

    # ----- menus ----------------------------------------------------------

    def _print_main_menu(self):
        print()
        print("1. Start New Battle   (开始新对局)")
        print("2. Continue Battle    (继续对局)")
        print("3. View Historical Data (查看历史数据)")
        print("4. Data Analysis Center (数据分析中心)")
        print("5. Exit System        (退出系统)")

    def _read_main_choice(self):
        while True:
            raw = input("请输入功能编号 [1-5]（输入 C 进入系统配置）: ").strip()
            if raw.lower() == "c":
                return "config"
            if raw.isdecimal() and 1 <= int(raw) <= 5:
                return int(raw)
            print("输入错误：请输入 1 到 5 之间的数字，或输入 C 进入系统配置。")

    def _ask_number(self, prompt, low, high):
        while True:
            raw = input(prompt).strip()
            if raw.isdecimal() and low <= int(raw) <= high:
                return int(raw)
            print(f"输入错误：请输入 {low} 到 {high} 之间的数字。")

    # ----- player selection -----------------------------------------------

    def _select_player(self, title, exclude_id=None):
        """Choose an existing player or create one. Returns Player or None (cancelled)."""
        while True:
            players = self.players.list_players()
            print(f"\n{title}")
            for idx, player in enumerate(players, 1):
                print(f"  {idx}. {player.name} (ID {player.player_id})")
            print("  n. 新建玩家")
            print("  0. 返回")
            raw = input("请选择: ").strip().lower()
            if raw == "0":
                return None
            if raw == "n":
                name = input("请输入玩家ID名称: ")
                player = self.players.create_player(name)
                if player is None:
                    print("创建失败：名称无效、已存在，或已达到玩家档案上限(10个)。")
                    continue
                if exclude_id is not None and player.player_id == exclude_id:
                    continue
                print(f"已创建玩家: {player.name}")
                return player
            if raw.isdecimal() and 1 <= int(raw) <= len(players):
                player = players[int(raw) - 1]
                if exclude_id is not None and player.player_id == exclude_id:
                    print("不能选择同一位玩家，请重新选择。")
                    continue
                return player
            print("输入错误：请输入有效的编号、n 或 0。")

    def _pick_existing_player(self, title):
        players = self.players.list_players()
        if not players:
            print("暂无玩家档案。")
            return None
        print(f"\n{title}")
        for idx, player in enumerate(players, 1):
            print(f"  {idx}. {player.name} (ID {player.player_id})")
        idx = self._ask_number("请选择玩家编号 (0 返回): ", 0, len(players))
        return None if idx == 0 else players[idx - 1]

    # ----- battles --------------------------------------------------------

    def _create_game(self, game_type, player1, player2):
        if game_type == "gomoku":
            return GomokuGame(player1, player2, self.db, self.config)
        return XiangqiGame(player1, player2, self.db, self.config)

    def _start_new_battle(self):
        print("\n1. 五子棋 (Gomoku)   2. 中国象棋 (Xiangqi)   0. 返回")
        choice = self._ask_number("请选择游戏类型: ", 0, 2)
        if choice == 0:
            return
        game_type = "gomoku" if choice == 1 else "xiangqi"
        player1 = self._select_player("选择玩家1 (先手)")
        if player1 is None:
            return
        player2 = self._select_player("选择玩家2 (后手)", exclude_id=player1.player_id)
        if player2 is None:
            return
        game = self._create_game(game_type, player1, player2)
        game.run()

    def _continue_battle(self):
        unfinished = self.db.get_unfinished_games()
        if not unfinished:
            print("没有未完成的对局。")
            return
        print("\n未完成的对局:")
        for idx, row in enumerate(unfinished, 1):
            p1 = self.players.get_player(row["player1_id"])
            p2 = self.players.get_player(row["player2_id"])
            names = f"{p1.name if p1 else '已删除'} vs {p2.name if p2 else '已删除'}"
            print(
                f"  {idx}. [ID {row['game_id']}] {row['game_type']} {names} "
                f"开始于 {_format_time(row['start_time'])} 已走 {row['total_moves']} 步"
            )
        idx = self._ask_number("选择要继续的对局编号 (0 返回): ", 0, len(unfinished))
        if idx == 0:
            return
        row = unfinished[idx - 1]
        p1 = self.players.get_player(row["player1_id"])
        p2 = self.players.get_player(row["player2_id"])
        if p1 is None or p2 is None:
            print("对局玩家档案已被删除，无法恢复。")
            return
        game = self._create_game(row["game_type"], p1, p2)
        game.game_id = row["game_id"]
        game.start_time = row["start_time"]
        replayed = game.load_moves(row["move_sequence"])
        print(f"已恢复 {replayed} 步走法。")
        game.run()

    # ----- history --------------------------------------------------------

    def _view_history(self):
        games = self.db.get_all_games()
        if not games:
            print("暂无历史对局记录。")
            input("按回车返回...")
            return
        print("\n{:<5} {:<9} {:<10} {:<10} {:<19} {:<19} {:<6} {:<10} {:<8} {:<12}".format(
            "ID", "类型", "玩家1", "玩家2", "开始时间", "结束时间", "步数", "胜者", "结果", "状态"))
        for g in games:
            print("{:<5} {:<9} {:<10} {:<10} {:<19} {:<19} {:<6} {:<10} {:<8} {:<12}".format(
                g["game_id"],
                g["game_type"],
                g["player1_name"] or "-",
                g["player2_name"] or "-",
                _format_time(g["start_time"]),
                _format_time(g["end_time"]),
                g["total_moves"],
                g["winner_name"] or "-",
                g["result"] or "-",
                g["status"],
            ))
            moves = g["move_sequence"] or ""
            if moves:
                print(f"      关键走法: {moves[:80]}")
        input("按回车返回...")

    # ----- analysis -------------------------------------------------------

    def _analysis_center(self):
        while True:
            print("\n===== 数据分析中心 =====")
            print("1. 7日对战活跃度排行 (滑动窗口)")
            print("2. 胜率统计")
            print("3. 开局热力图 (五子棋)")
            print("4. 高频走法序列 (序列模式挖掘)")
            print("5. 导出分析结果 (CSV)")
            print("0. 返回")
            choice = self._ask_number("请选择: ", 0, 5)
            if choice == 0:
                return
            if choice == 1:
                ranking = self.analytics.get_activity_ranking(7)
                print("\n排名  玩家          7日对战次数")
                for rank, (name, count) in enumerate(ranking, 1):
                    print(f"{rank:<5} {name:<13} {count}")
            elif choice == 2:
                self._win_rate_menu()
            elif choice == 3:
                grid = self.analytics.get_opening_heatmap("gomoku")
                print()
                print(render_heatmap(grid))
            elif choice == 4:
                patterns = self.analytics.mine_sequences(min_support=2, max_length=3)
                if not patterns:
                    print("未发现满足支持度的高频走法序列。")
                for pattern, support in patterns[:20]:
                    print(f"{' -> '.join(pattern)}  (出现于 {support} 场对局)")
            elif choice == 5:
                default_path = os.path.join(RUNTIME_DIR, "analysis_export.csv")
                path = input(f"导出路径 (默认 {default_path}): ").strip() or default_path
                try:
                    self.analytics.export_analysis_csv(path, days=7)
                    print(f"分析结果已导出: {path}")
                except OSError as exc:
                    print(f"导出失败: {exc}")

    def _win_rate_menu(self):
        player = self._pick_existing_player("选择要统计的玩家")
        if player is None:
            return
        print("1. 总体胜率  2. 按游戏类型  3. 按周  4. 按月  5. 按对手等级")
        choice = self._ask_number("请选择统计维度: ", 1, 5)
        if choice == 1:
            print(f"{player.name} 总胜率: {self.analytics.get_win_rate(player.player_id):.2%}")
        elif choice == 2:
            for gtype in ("gomoku", "xiangqi"):
                rate = self.analytics.get_win_rate(player.player_id, gtype)
                print(f"{gtype}: {rate:.2%}")
        elif choice in (3, 4):
            period = "weekly" if choice == 3 else "monthly"
            rates = self.analytics.get_win_rate_by_period(player.player_id, period)
            if not rates:
                print("暂无数据。")
            for key, rate in rates.items():
                print(f"{key}: {rate:.2%}")
        else:
            rates = self.analytics.get_win_rate_by_opponent_level(player.player_id)
            if not rates:
                print("暂无数据。")
            for level, rate in rates.items():
                print(f"对手等级 {level}: {rate:.2%}")

    # ----- configuration --------------------------------------------------

    def _config_menu(self):
        while True:
            print("\n===== 系统配置 =====")
            print("1. 玩家管理")
            print(f"2. 棋盘显示样式 (当前: {self.config.get_board_style()})")
            print("3. 清空所有数据")
            print("0. 返回")
            choice = self._ask_number("请选择: ", 0, 3)
            if choice == 0:
                return
            if choice == 1:
                self._player_management()
            elif choice == 2:
                print("1. compact (紧凑)  2. standard (标准)  3. expanded (扩展)")
                idx = self._ask_number("请选择样式: ", 1, 3)
                self.config.set_board_style(BOARD_STYLES[idx - 1])
                self.config.save()
                print(f"棋盘样式已设置为 {BOARD_STYLES[idx - 1]}。")
            elif choice == 3:
                confirm = input("该操作将删除所有数据，输入 YES 确认: ").strip()
                if confirm == "YES":
                    self.db.clear_all()
                    self.config.reset_to_defaults()
                    print("所有数据已清空，系统已恢复默认状态。")
                else:
                    print("已取消清空操作。")

    def _player_management(self):
        while True:
            print("\n--- 玩家管理 ---")
            print("1. 查看玩家")
            print("2. 创建玩家")
            print("3. 删除玩家")
            print("0. 返回")
            choice = self._ask_number("请选择: ", 0, 3)
            if choice == 0:
                return
            if choice == 1:
                players = self.players.list_players()
                if not players:
                    print("暂无玩家档案。")
                for p in players:
                    print(f"  ID {p.player_id}: {p.name}")
            elif choice == 2:
                name = input("请输入玩家ID名称: ")
                player = self.players.create_player(name)
                if player is None:
                    print("创建失败：名称无效、已存在，或已达到玩家档案上限(10个)。")
                else:
                    print(f"已创建玩家 {player.name} (ID {player.player_id})。")
            elif choice == 3:
                raw = input("请输入要删除的玩家ID: ").strip()
                if raw.isdecimal() and self.players.delete_player(int(raw)):
                    print("玩家已删除。")
                else:
                    print("删除失败：玩家不存在或输入无效。")
