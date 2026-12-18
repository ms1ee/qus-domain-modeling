"""Application controller: main menu, battle navigation, history, analysis and configuration."""

import os
import time

from data.analytics import AnalyticsCenter
from data.database import DatabaseManager
from game.gomoku import GomokuGame
from game.player import PlayerManager
from game.xiangqi import XiangqiGame
from utils.config import BOARD_STYLE_NAMES, BOARD_STYLES, DATA_DIR, ConfigManager

GAME_CLASSES = {"gomoku": GomokuGame, "xiangqi": XiangqiGame}
GAME_NAMES = {"gomoku": "五子棋", "xiangqi": "中国象棋"}
STATUS_NAMES = {"ongoing": "进行中", "finished": "已结束"}
RESULT_NAMES = {"win": "胜负已分", "draw": "和棋"}
KEY_MOVE_LIMIT = 20


def format_time(timestamp):
    if not timestamp:
        return "-"
    return time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(int(timestamp)))


class Application:
    """Top-level controller of the command line system."""

    def __init__(self, db_path=None):
        self.config = ConfigManager()
        self.db = DatabaseManager(db_path or self.config.get_db_path())
        self.player_manager = PlayerManager(self.db)
        self.analytics = AnalyticsCenter(self.db)
        self.running = True

    # ------------------------------------------------------------------
    # Input helpers
    # ------------------------------------------------------------------
    @staticmethod
    def _read_choice(prompt, valid_choices):
        while True:
            value = input(prompt).strip().lower()
            if value in valid_choices:
                return value
            print(f"输入无效，请输入以下选项之一: {', '.join(valid_choices)}")

    def _player_names(self):
        return {p.player_id: p.name for p in self.player_manager.list_players()}

    def _name_of(self, player_id, names=None):
        if names is None:
            names = self._player_names()
        return names.get(player_id, f"已删除玩家#{player_id}")

    def _print_players(self):
        players = self.player_manager.list_players()
        if not players:
            print("（暂无玩家）")
        for player in players:
            print(f"  [{player.player_id}] {player.name}")

    def _select_player(self, prompt, exclude_id=None):
        while True:
            value = input(f"{prompt}(输入 0 返回): ").strip()
            if value == "0":
                return None
            if not value.isdigit():
                print("输入错误：请输入玩家编号数字。")
                continue
            player = self.player_manager.get_player(int(value))
            if player is None:
                print("不存在该编号的玩家，请重新输入。")
                continue
            if exclude_id is not None and player.player_id == exclude_id:
                print("玩家2不能与玩家1相同，请重新选择。")
                continue
            return player

    # ------------------------------------------------------------------
    # Main loop
    # ------------------------------------------------------------------
    def run(self):
        print("欢迎使用棋类对战与数据统计系统")
        self._notify_unfinished()
        try:
            while self.running:
                self._print_main_menu()
                choice = input("请输入功能编号: ").strip().lower()
                if choice == "1":
                    self.start_new_battle()
                elif choice == "2":
                    self.continue_battle()
                elif choice == "3":
                    self.view_history()
                elif choice == "4":
                    self.analysis_center()
                elif choice == "5":
                    print("感谢使用，再见！")
                    self.running = False
                elif choice == "c":
                    self.system_config()
                else:
                    print("输入错误：请输入 1-5 之间的功能编号（或输入 c 进入系统配置）。")
        except (KeyboardInterrupt, EOFError):
            print("\n系统已退出。")
        finally:
            self.db.close()

    @staticmethod
    def _print_main_menu():
        print("\n============ 主菜单 ============")
        print("1. 开始新对局")
        print("2. 继续对局")
        print("3. 查看历史数据")
        print("4. 数据分析中心")
        print("5. 退出系统")
        print("（输入 c 进入系统配置）")

    def _notify_unfinished(self):
        unfinished = self.db.get_unfinished_games()
        if unfinished:
            print(f"检测到 {len(unfinished)} 局未完成对局，可通过「继续对局」恢复。")

    # ------------------------------------------------------------------
    # Battles
    # ------------------------------------------------------------------
    def start_new_battle(self):
        if self.player_manager.list_players().__len__() < 2:
            print("玩家数量不足（至少需要 2 名玩家），请先在「系统配置」中创建玩家。")
            return
        print("请选择对局类型: 1. 五子棋  2. 中国象棋  0. 返回")
        choice = self._read_choice("请选择: ", ("0", "1", "2"))
        if choice == "0":
            return
        game_type = "gomoku" if choice == "1" else "xiangqi"
        print("当前玩家列表:")
        self._print_players()
        player1 = self._select_player("请输入玩家1编号")
        if player1 is None:
            return
        player2 = self._select_player("请输入玩家2编号", exclude_id=player1.player_id)
        if player2 is None:
            return
        game = GAME_CLASSES[game_type](player1, player2, self.db, self.config)
        self._play(game)

    def continue_battle(self):
        records = self.db.get_unfinished_games()
        if not records:
            print("当前没有未完成的对局。")
            return
        names = self._player_names()
        print("未完成对局列表:")
        for record in records:
            print(
                f"  编号 {record['game_id']}: {GAME_NAMES.get(record['game_type'], record['game_type'])} "
                f"{self._name_of(record['player1_id'], names)} vs {self._name_of(record['player2_id'], names)} "
                f"(已走 {record['total_moves']} 步, 开始于 {format_time(record['start_time'])})"
            )
        valid_ids = {str(record["game_id"]) for record in records}
        while True:
            value = input("请输入要继续的对局编号(输入 0 返回): ").strip()
            if value == "0":
                return
            if value in valid_ids:
                break
            print("输入错误：请输入列表中的对局编号。")
        record = next(r for r in records if str(r["game_id"]) == value)
        player1 = self.player_manager.get_player(record["player1_id"])
        player2 = self.player_manager.get_player(record["player2_id"])
        if player1 is None or player2 is None:
            print("对局玩家信息缺失，无法恢复该对局。")
            return
        game = GAME_CLASSES[record["game_type"]](player1, player2, self.db, self.config)
        try:
            game.restore_from_record(record)
        except ValueError as error:
            print(f"对局数据损坏，无法恢复：{error}")
            return
        print("对局已恢复。")
        self._play(game)

    def _play(self, game):
        game.start()
        if game.finished:
            print(f"本局结果: {game.result_reason}")
        else:
            print("对局已保存，可在「继续对局」中恢复。")
        input("按回车键返回主菜单...")

    # ------------------------------------------------------------------
    # History
    # ------------------------------------------------------------------
    def view_history(self):
        games = self.db.get_all_games()
        if not games:
            print("暂无历史对局记录。")
            return
        names = self._player_names()
        print(f"\n共 {len(games)} 条对局记录:")
        for game in games:
            winner = "无" if game["winner_id"] is None else self._name_of(game["winner_id"], names)
            if game["status"] == "finished":
                result = RESULT_NAMES.get(game["result"], game["result"] or "-")
            else:
                result = "未完成"
            moves = game["move_sequence"].split()
            key_moves = " ".join(moves[:KEY_MOVE_LIMIT]) + (" ..." if len(moves) > KEY_MOVE_LIMIT else "")
            print("-" * 60)
            print(f"对局编号(Battle ID): {game['game_id']}")
            print(f"对局类型(Game Type): {GAME_NAMES.get(game['game_type'], game['game_type'])}")
            print(f"玩家1编号(Player1 ID): {game['player1_id']} ({self._name_of(game['player1_id'], names)})")
            print(f"玩家2编号(Player2 ID): {game['player2_id']} ({self._name_of(game['player2_id'], names)})")
            print(f"开始时间(Start Time): {format_time(game['start_time'])}")
            print(f"结束时间(End Time): {format_time(game['end_time'])}")
            print(f"总步数(Total Moves): {game['total_moves']}")
            print(f"胜者(Winner): {winner}")
            print(f"对局结果(Result): {result}")
            print(f"状态(Status): {STATUS_NAMES.get(game['status'], game['status'])}")
            print(f"关键走法序列(Key Moves): {key_moves or '-'}")
            print(f"最近存档时间(Last Saved): {format_time(game['last_saved_time'])}")
        print("-" * 60)
        input("按回车键返回主菜单...")

    # ------------------------------------------------------------------
    # Analysis center
    # ------------------------------------------------------------------
    def analysis_center(self):
        while True:
            print("\n========== 数据分析中心 ==========")
            print("1. 近7日对局频次排行")
            print("2. 玩家胜率统计")
            print("3. 开局热力图与高频走法（五子棋）")
            print("4. 导出分析结果(CSV)")
            print("0. 返回主菜单")
            choice = self._read_choice("请选择: ", ("0", "1", "2", "3", "4"))
            if choice == "0":
                return
            if choice == "1":
                self._show_activity_ranking()
            elif choice == "2":
                self._show_win_rates()
            elif choice == "3":
                self._show_opening_analysis()
            elif choice == "4":
                self._export_analysis()

    def _show_activity_ranking(self):
        ranking = self.analytics.get_activity_ranking(days=7)
        if not ranking:
            print("近7日内暂无对局记录。")
            return
        print("近7日对局频次排行（滑动窗口统计）:")
        for index, (name, count) in enumerate(ranking, start=1):
            print(f"  第{index}名: {name}  对局次数 {count}")

    def _show_win_rates(self):
        self._print_players()
        player = self._select_player("请输入要统计的玩家编号")
        if player is None:
            return
        print(f"\n玩家 {player.name} 的胜率统计:")
        print(f"  总体胜率: {self.analytics.get_win_rate(player.player_id) * 100:.1f}%")
        for game_type, label in GAME_NAMES.items():
            rate = self.analytics.get_win_rate(player.player_id, game_type)
            print(f"  {label}胜率: {rate * 100:.1f}%")
        for period, label in (("weekly", "按周"), ("monthly", "按月")):
            breakdown = self.analytics.get_win_rate_by_period(player.player_id, period)
            print(f"  {label}胜率:")
            if not breakdown:
                print("    （暂无数据）")
            for key, rate in breakdown.items():
                print(f"    {key}: {rate * 100:.1f}%")
        levels = self.analytics.get_win_rate_by_opponent_level(player.player_id)
        level_names = {"high": "高水平", "medium": "中水平", "low": "低水平"}
        print("  按对手水平胜率:")
        for level, rate in levels.items():
            print(f"    {level_names[level]}: {rate * 100:.1f}%")

    def _show_opening_analysis(self):
        counts = self.analytics.get_opening_heatmap()
        print("\n开局热力图（前6手落子频次）:")
        print(AnalyticsCenter.render_heatmap(counts))
        patterns = self.analytics.mine_frequent_sequences()
        print("\n高频走法序列（前10条）:")
        if not patterns:
            print("  （数据不足，无法挖掘高频序列）")
        for pattern, support in patterns[:10]:
            print(f"  {' -> '.join(pattern)}  支持度 {support}")

    def _export_analysis(self):
        default_path = os.path.join(DATA_DIR, "analysis_export.csv")
        value = input(f"请输入导出路径(回车使用 {default_path}): ").strip()
        path = value or default_path
        try:
            self.analytics.export_csv(path)
        except OSError as error:
            print(f"导出失败: {error}")
            return
        print(f"分析结果已导出到: {path}")

    # ------------------------------------------------------------------
    # System configuration
    # ------------------------------------------------------------------
    def system_config(self):
        while True:
            style_name = BOARD_STYLE_NAMES.get(self.config.get_board_style(), "标准")
            print("\n========== 系统配置 ==========")
            print("1. 玩家管理")
            print(f"2. 棋盘显示样式（当前: {style_name}）")
            print("3. 清空所有数据")
            print("0. 返回主菜单")
            choice = self._read_choice("请选择: ", ("0", "1", "2", "3"))
            if choice == "0":
                return
            if choice == "1":
                self._player_management()
            elif choice == "2":
                self._change_board_style()
            elif choice == "3":
                self._clear_all_data()

    def _player_management(self):
        while True:
            print("\n---------- 玩家管理 ----------")
            self._print_players()
            print("c. 创建玩家  d. 删除玩家  0. 返回")
            choice = input("请选择: ").strip().lower()
            if choice == "0":
                return
            if choice == "c":
                name = input("请输入玩家名称(1-20个字符): ")
                player = self.player_manager.create_player(name)
                if player is None:
                    print("创建失败：名称为空、重复、超过长度限制或玩家数量已达上限。")
                else:
                    print(f"玩家创建成功: [{player.player_id}] {player.name}")
            elif choice == "d":
                value = input("请输入要删除的玩家编号: ").strip()
                if not value.isdigit():
                    print("输入错误：请输入玩家编号数字。")
                    continue
                if self.player_manager.delete_player(int(value)):
                    print("玩家已删除。")
                else:
                    print("删除失败：玩家不存在或仍有进行中的对局。")
            else:
                print("输入无效，请重新选择。")

    def _change_board_style(self):
        print("棋盘显示样式: 1. 紧凑  2. 标准  3. 展开  0. 返回")
        choice = self._read_choice("请选择: ", ("0", "1", "2", "3"))
        if choice == "0":
            return
        style = BOARD_STYLES[int(choice) - 1]
        self.config.set_board_style(style)
        if self.config.save():
            print(f"棋盘显示样式已切换为: {BOARD_STYLE_NAMES[style]}")
        else:
            print(f"棋盘显示样式已切换为: {BOARD_STYLE_NAMES[style]}（配置文件保存失败）")

    def _clear_all_data(self):
        confirm = input("此操作将清空所有玩家与对局数据并恢复默认配置，输入 YES 确认: ").strip()
        if confirm != "YES":
            print("已取消清空操作。")
            return
        self.db.clear_all_data()
        self.config.reset_to_default()
        self.config.save()
        print("所有数据已清空，系统已恢复默认状态。")
