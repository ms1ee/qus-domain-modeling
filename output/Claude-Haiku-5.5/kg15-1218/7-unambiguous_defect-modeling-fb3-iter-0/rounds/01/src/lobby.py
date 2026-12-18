"""Game lobby: main menu, battle setup, history, analysis center and system settings."""

import os
import time

from data.analytics import AnalyticsCenter
from data.database import DatabaseManager
from game.gomoku import GomokuGame
from game.player import PlayerManager
from game.xiangqi import XiangqiGame
from utils.config import DISPLAY_STYLES, ConfigManager

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA_DIR = os.path.join(ROOT_DIR, "data")
GAME_TYPE_NAMES = {"gomoku": "五子棋", "xiangqi": "象棋"}
STYLE_NAMES = {"compact": "紧凑", "standard": "标准", "expanded": "扩展"}


def format_time(timestamp):
    if timestamp is None:
        return "-"
    return time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(timestamp))


class GameLobby:
    def __init__(self, db_path=None, config_file=None):
        os.makedirs(DATA_DIR, exist_ok=True)
        self.config = ConfigManager(config_file or os.path.join(DATA_DIR, "config.json"))
        self.db = DatabaseManager(db_path or os.path.join(DATA_DIR, "battle_system.db"))
        self.player_manager = PlayerManager(self.db, self.config)
        self.analytics = AnalyticsCenter(self.db)
        self.running = True

    # ----- main loop -----
    def run(self):
        try:
            self._show_startup_notice()
            while self.running:
                self._print_main_menu()
                choice = self._read_choice("请输入功能编号 (1-5): ", 1, 5)
                if choice == 1:
                    self._start_new_battle()
                elif choice == 2:
                    self._continue_battle()
                elif choice == 3:
                    self._view_history()
                elif choice == 4:
                    self._analysis_center()
                elif choice == 5:
                    self.running = False
        except (EOFError, KeyboardInterrupt):
            print("\n检测到中断，正在保存系统状态...")
        finally:
            self._save_system_state()
            self.db.close()
        print("系统已退出，再见！")

    @staticmethod
    def _print_main_menu():
        print("\n========== 棋类对战与数据统计系统 ==========")
        print("1. 开始新对局")
        print("2. 继续对局")
        print("3. 查看历史数据")
        print("4. 数据分析中心")
        print("5. 退出系统")

    @staticmethod
    def _read_choice(prompt, low, high):
        while True:
            text = input(prompt).strip()
            if text.isdigit() and low <= int(text) <= high:
                return int(text)
            print(f"输入无效，请输入 {low}-{high} 之间的数字。")

    def _show_startup_notice(self):
        if self.db.get_unfinished_game() is not None:
            print("提示: 检测到上次退出时未完成的对局，可选择【继续对局】恢复 (已恢复至最近缓存)。")

    def _save_system_state(self):
        try:
            self.db.set_state("last_exit_time", str(time.time()))
            has_unfinished = self.db.get_unfinished_game() is not None
            self.db.set_state("has_unfinished_battle", "1" if has_unfinished else "0")
        except Exception:
            pass

    # ----- battles -----
    def _start_new_battle(self):
        print("\n----- 开始新对局 -----")
        print("1. 五子棋")
        print("2. 中国象棋")
        print("3. 系统设置")
        print("0. 返回主菜单")
        choice = self._read_choice("请选择 (0-3): ", 0, 3)
        if choice == 1:
            self._new_game(GomokuGame)
        elif choice == 2:
            self._new_game(XiangqiGame)
        elif choice == 3:
            self._system_settings()

    def _new_game(self, game_class):
        player1 = self._select_player("请选择玩家1 (五子棋执黑 / 象棋执红, 先手)")
        if player1 is None:
            return
        player2 = self._select_player("请选择玩家2", exclude=player1)
        if player2 is None:
            return
        game = game_class(player1, player2, self.db, self.config)
        game.run()

    def _continue_battle(self):
        row = self.db.get_unfinished_game()
        if row is None:
            print("没有未完成的对局。")
            return
        player1 = self.player_manager.get_player(row["player1_id"])
        player2 = self.player_manager.get_player(row["player2_id"])
        if player1 is None or player2 is None:
            print("对局玩家信息缺失，无法恢复。")
            return
        game_class = GomokuGame if row["game_type"] == "gomoku" else XiangqiGame
        game = game_class(player1, player2, self.db, self.config)
        restored = game.restore_from_sequence(row["game_id"], row["start_time"], row["move_sequence"])
        print(f"已恢复对局 #{row['game_id']} ({GAME_TYPE_NAMES.get(row['game_type'], '')}), 共 {restored} 步。")
        game.run()

    def _select_player(self, title, exclude=None):
        while True:
            players = self.player_manager.list_players()
            print(f"\n{title}")
            for index, player in enumerate(players, start=1):
                print(f"  {index}. {player.name} ({player.player_id})")
            print("  n. 新建玩家")
            print("  0. 取消")
            text = input("请选择: ").strip().lower()
            if text == "0":
                return None
            if text == "n":
                name = input("请输入玩家名称 (1-16个字符): ")
                player = self.player_manager.create_player(name)
                if player is None:
                    print("创建失败: 名称为空、名称重复或已达玩家数量上限。")
                    continue
                if exclude is not None and player.player_id == exclude.player_id:
                    continue
                return player
            if text.isdigit() and 1 <= int(text) <= len(players):
                player = players[int(text) - 1]
                if exclude is not None and player.player_id == exclude.player_id:
                    print("不能选择同一位玩家。")
                    continue
                return player
            print("输入无效，请重新选择。")

    # ----- history -----
    def _view_history(self):
        games = self.db.list_games()
        if not games:
            print("暂无历史对局记录。")
            return
        names = {row["player_id"]: row["name"] for row in self.db.list_players()}
        print("\n编号  类型   玩家1        玩家2        开始时间             结束时间             步数  状态      胜者        结果      关键走法")
        for game in games:
            winner = names.get(game["winner_id"], "-") if game["winner_id"] else "-"
            print(
                f"{game['game_id']:>4}  "
                f"{GAME_TYPE_NAMES.get(game['game_type'], game['game_type']):<6} "
                f"{names.get(game['player1_id'], '未知'):<12} "
                f"{names.get(game['player2_id'], '未知'):<12} "
                f"{format_time(game['start_time']):<20} "
                f"{format_time(game['end_time']):<20} "
                f"{game['total_moves']:>4}  "
                f"{game['status']:<8}  "
                f"{winner:<10}  "
                f"{(game['result'] or '-'):<8}  "
                f"{(game['key_move_sequence'] or '-')[:40]}"
            )

    # ----- analysis -----
    def _analysis_center(self):
        while True:
            print("\n----- 数据分析中心 -----")
            print("1. 七日对战活跃度排名")
            print("2. 玩家胜率统计")
            print("3. 五子棋开局热力图与高频走法序列")
            print("4. 导出分析结果 (CSV)")
            print("0. 返回主菜单")
            choice = self._read_choice("请选择 (0-4): ", 0, 4)
            if choice == 0:
                return
            if choice == 1:
                self._show_activity_ranking()
            elif choice == 2:
                self._show_win_rates()
            elif choice == 3:
                self._show_heatmap()
            elif choice == 4:
                self._export_analysis()

    def _show_activity_ranking(self):
        ranking = self.analytics.get_activity_ranking(7)
        if not ranking:
            print("暂无玩家数据。")
            return
        print("七日对战频率排名 (滑动窗口):")
        for index, (name, count) in enumerate(ranking, start=1):
            print(f"  {index:>3}. {name:<16} {count} 局")

    def _show_win_rates(self):
        player = self._select_player("选择要统计的玩家")
        if player is None:
            return
        print(f"\n{player.name} 总胜率: {self.analytics.get_win_rate(player.player_id) * 100:.1f}%")
        for game_type, label in GAME_TYPE_NAMES.items():
            rate = self.analytics.get_win_rate(player.player_id, game_type)
            print(f"  {label}胜率: {rate * 100:.1f}%")
        for period in ("monthly", "weekly"):
            stats = self.analytics.get_win_rate_statistics(player.player_id, period)
            print(f"\n按{'月' if period == 'monthly' else '周'}统计 (游戏类型 / 周期 / 对手等级):")
            if not stats:
                print("  暂无已完成对局。")
            for stat in stats:
                print(f"  {GAME_TYPE_NAMES.get(stat['gameType'], stat['gameType'])} | "
                      f"{stat['period']} | 对手:{stat['opponentLevel']} | "
                      f"胜率 {stat['winRate'] * 100:.1f}% ({stat['battles']}局)")

    def _show_heatmap(self):
        print(self.analytics.get_opening_heatmap("gomoku", opening_moves=10))
        patterns = self.analytics.mine_sequence_patterns("gomoku", window=10, min_support=2)
        print("\n高频开局走法序列 (模式, 支持度):")
        if not patterns:
            print("  暂无满足最小支持度的序列。")
        for pattern, support in patterns:
            print(f"  {pattern:<16} {support}")

    def _export_analysis(self):
        path = input("导出路径 (回车默认 data/analysis_export.csv): ").strip()
        if not path:
            path = os.path.join(DATA_DIR, "analysis_export.csv")
        player = None
        answer = input("是否包含某玩家的胜率统计? (y/n): ").strip().lower()
        if answer in ("y", "yes", "是"):
            player = self._select_player("选择玩家")
        self.analytics.export_csv(path, days=7, player_id=player.player_id if player else None)
        print(f"分析结果已导出: {path}")

    # ----- system settings -----
    def _system_settings(self):
        while True:
            print("\n----- 系统设置 -----")
            print("1. 玩家管理")
            print(f"2. 棋盘显示风格 (当前: {STYLE_NAMES.get(self.config.get_display_style(), '')})")
            print("3. 清空所有数据 (恢复默认状态)")
            print("0. 返回")
            choice = self._read_choice("请选择 (0-3): ", 0, 3)
            if choice == 0:
                return
            if choice == 1:
                self._manage_players()
            elif choice == 2:
                self._change_display_style()
            elif choice == 3:
                self._clear_all_data()

    def _manage_players(self):
        while True:
            players = self.player_manager.list_players()
            print(f"\n当前玩家 {len(players)}/{self.config.get_max_player_profiles()}")
            for index, player in enumerate(players, start=1):
                print(f"  {index}. {player.name} ({player.player_id})")
            print("c. 创建玩家    d. 删除玩家    0. 返回")
            command = input("请选择: ").strip().lower()
            if command == "0":
                return
            if command == "c":
                name = input("请输入玩家名称 (1-16个字符): ")
                player = self.player_manager.create_player(name)
                print("创建成功。" if player else "创建失败: 名称为空、名称重复或已达上限。")
            elif command == "d":
                text = input("请输入要删除的玩家序号: ").strip()
                if text.isdigit() and 1 <= int(text) <= len(players):
                    target = players[int(text) - 1]
                    ok = self.player_manager.delete_player(target.player_id)
                    print(f"已删除玩家 {target.name}。" if ok else "删除失败。")
                else:
                    print("输入无效。")
            else:
                print("输入无效，请重新选择。")

    def _change_display_style(self):
        print("1. 紧凑 (compact)  2. 标准 (standard)  3. 扩展 (expanded)")
        choice = self._read_choice("请选择显示风格 (1-3): ", 1, 3)
        style = DISPLAY_STYLES[choice - 1]
        self.config.set_display_style(style)
        print(f"棋盘显示风格已切换为: {STYLE_NAMES[style]}")

    def _clear_all_data(self):
        answer = input("此操作将删除全部对局与玩家数据, 输入 YES 确认: ").strip()
        if answer != "YES":
            print("已取消清空操作。")
            return
        self.db.clear_all_data()
        self.config.reset_to_defaults()
        print("所有数据已清空，系统已恢复默认状态。")
