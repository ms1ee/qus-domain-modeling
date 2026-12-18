"""Command line lobby: main menu, battle management, history, analysis and system configuration."""

import os

from data.analytics import AnalyticsCenter
from data.database import DatabaseManager
from game.common import GAME_NAMES, format_timestamp, read_input
from game.gomoku import GomokuGame
from game.player import Player, PlayerManager
from game.xiangqi import XiangqiGame
from utils.config import DISPLAY_STYLE_NAMES, DISPLAY_STYLES, PROJECT_ROOT, ConfigManager

DEFAULT_DB_PATH = os.path.join(PROJECT_ROOT, "data", "battle_records.db")
DEFAULT_REPORT_PATH = os.path.join(PROJECT_ROOT, "data", "analysis_report.csv")
BACK_CHOICES = ("0", "back", "返回")
GAME_CHOICES = {"1": "gomoku", "2": "xiangqi"}


def is_back(text):
    return text.strip().lower() in BACK_CHOICES


class LobbyApp:
    def __init__(self, db_path=None, config_path=None):
        self.config = ConfigManager(config_path)
        self.db = DatabaseManager(db_path or DEFAULT_DB_PATH)
        self.player_manager = PlayerManager(self.db)
        self.analytics = AnalyticsCenter(self.db)

    # ---------------------------------------------------------- main loop
    def run(self):
        print("\n========== 棋类对战与数据统计系统 ==========")
        try:
            self._report_recovery()
            self.config.set("clean_exit", False)
            while True:
                self._print_main_menu()
                choice = read_input("请输入功能编号 (1-5)，输入 c 进入系统配置: ").lower()
                if choice == "1":
                    self.start_new_battle()
                elif choice == "2":
                    self.continue_battle()
                elif choice == "3":
                    self.view_history()
                elif choice == "4":
                    self.analysis_center()
                elif choice == "5":
                    print("正在退出系统...")
                    break
                elif choice in ("c", "config"):
                    self.system_config_menu()
                else:
                    print("输入无效：请输入 1 到 5 之间的数字。")
        except (EOFError, KeyboardInterrupt):
            print("\n检测到异常中断，未完成的对局已保存，下次可通过“Continue Battle”恢复。")
        finally:
            self.config.set("clean_exit", True)
            self.db.close()
        print("感谢使用，再见！")

    def _print_main_menu(self):
        print("\n---------------- 主菜单 ----------------")
        print("1. Start New Battle   （开始新对局）")
        print("2. Continue Battle    （继续对局）")
        print("3. View Historical Data（查看历史数据）")
        print("4. Data Analysis Center（数据分析中心）")
        print("5. Exit System        （退出系统）")
        print("c. 系统配置（玩家管理 / 显示样式 / 清空数据）")

    def _report_recovery(self):
        unfinished = self.db.get_unfinished_games()
        if not unfinished:
            return
        if not self.config.get("clean_exit", True):
            print(f"检测到上次异常退出，已从缓存恢复 {len(unfinished)} 场未完成对局。")
        else:
            print(f"当前有 {len(unfinished)} 场未完成对局，可选择“Continue Battle”继续。")

    # ------------------------------------------------------------- battles
    def _build_game(self, game_type, player1, player2):
        if game_type == "gomoku":
            return GomokuGame(player1, player2, self.db, self.config)
        return XiangqiGame(player1, player2, self.db, self.config)

    def _select_player(self, label, exclude_id=None):
        while True:
            text = read_input(f"请输入{label}的ID或昵称（输入 new 创建新玩家，0 返回）: ")
            if is_back(text):
                return None
            if text.lower() == "new":
                name = read_input("请输入新玩家昵称: ")
                player = self.player_manager.create_player(name)
                if player is None:
                    print("创建失败：昵称为空、过长或已存在。")
                    continue
                print(f"已创建玩家：{player}")
                return player
            player = self.player_manager.find_player(text)
            if player is None:
                print("未找到该玩家，可输入 new 创建新玩家。")
                continue
            if exclude_id and player.player_id == exclude_id:
                print("两名玩家不能是同一人。")
                continue
            return player

    def start_new_battle(self):
        print("请选择游戏类型：1. 五子棋  2. 中国象棋  0. 返回")
        choice = read_input("请输入选择: ")
        if is_back(choice):
            return
        game_type = GAME_CHOICES.get(choice)
        if game_type is None:
            print("输入无效：请输入 1、2 或 0。")
            return
        player1 = self._select_player("玩家一（红方/黑方先手）")
        if player1 is None:
            return
        player2 = self._select_player("玩家二", exclude_id=player1.player_id)
        if player2 is None:
            return
        game = self._build_game(game_type, player1, player2)
        game.start_new()

    def _load_player(self, player_id):
        player = self.player_manager.get_player(player_id)
        return player if player is not None else Player(player_id, player_id)

    def continue_battle(self):
        games = self.db.get_unfinished_games()
        if not games:
            print("当前没有未完成的对局。")
            return
        names = self._name_map()
        print("\n未完成对局：")
        for index, game in enumerate(games, 1):
            print(f"{index}. [{GAME_NAMES.get(game['game_type'], game['game_type'])}] {game['game_id']}  "
                  f"{names.get(game['player1_id'], game['player1_id'])} vs "
                  f"{names.get(game['player2_id'], game['player2_id'])}  "
                  f"已走 {game['total_moves']} 手  开始于 {format_timestamp(game['start_time'])}")
        choice = read_input("请选择要继续的对局编号（0 返回）: ")
        if is_back(choice):
            return
        if not choice.isdigit() or not 1 <= int(choice) <= len(games):
            print("输入无效：编号不存在。")
            return
        record = games[int(choice) - 1]
        player1 = self._load_player(record["player1_id"])
        player2 = self._load_player(record["player2_id"])
        game = self._build_game(record["game_type"], player1, player2)
        moves = self.db.get_moves(record["game_id"])
        entries = [(m["player_id"], m["coordinate"]) for m in moves]
        try:
            game.resume(record["game_id"], entries)
        except ValueError as error:
            print(f"对局数据损坏，无法恢复：{error}")

    # ------------------------------------------------------------- history
    def _name_map(self):
        return {p["player_id"]: p["name"] for p in self.db.list_players()}

    def _result_text(self, game, names):
        if game["status"] != "finished":
            return "未完成"
        if not game["winner_id"]:
            return "平局"
        return f"{names.get(game['winner_id'], game['winner_id'])} 获胜"

    def view_history(self):
        games = self.db.list_games()
        if not games:
            print("暂无历史对局记录。")
            return
        names = self._name_map()
        print("\n========== 历史对局 ==========")
        for index, game in enumerate(games, 1):
            print(f"[{index}] 对局ID: {game['game_id']}  类型: {GAME_NAMES.get(game['game_type'], game['game_type'])}")
            print(f"    玩家: {names.get(game['player1_id'], game['player1_id'])} vs "
                  f"{names.get(game['player2_id'], game['player2_id'])}")
            print(f"    开始: {format_timestamp(game['start_time'])}  结束: {format_timestamp(game['end_time'])}")
            print(f"    总步数: {game['total_moves']}  结果: {self._result_text(game, names)}  "
                  f"状态: {game['status']}")
            print(f"    关键走法: {game['key_move_sequence'] or '-'}")
        choice = read_input("输入编号查看详细记录（0 返回）: ")
        if is_back(choice):
            return
        if not choice.isdigit() or not 1 <= int(choice) <= len(games):
            print("输入无效：编号不存在。")
            return
        game = games[int(choice) - 1]
        print(f"\n--- 对局 {game['game_id']} 完整走法 ---")
        for move in self.db.get_moves(game["game_id"]):
            print(f"第{move['move_number']}手 {names.get(move['player_id'], move['player_id'])}: {move['coordinate']}")
        print("--- 操作日志 ---")
        for log in self.db.get_operation_logs(game["game_id"]):
            print(f"{format_timestamp(log['timestamp'])} [{log['operation_type']}] {log['detail']}")

    # ----------------------------------------------------------- analysis
    def analysis_center(self):
        while True:
            print("\n========== 数据分析中心 ==========")
            print("1. 7日对局频率排行（滑动窗口）")
            print("2. 胜率统计（游戏类型 / 周期 / 对手等级）")
            print("3. 开局热力图（ASCII）")
            print("4. 高频走法序列挖掘（SPMF 风格）")
            print("5. 导出 CSV 报表")
            print("0. 返回主菜单")
            choice = read_input("请输入选择: ")
            if is_back(choice):
                return
            if choice == "1":
                self._show_activity_ranking()
            elif choice == "2":
                self._show_win_rates()
            elif choice == "3":
                self._show_heatmap()
            elif choice == "4":
                self._show_patterns()
            elif choice == "5":
                self._export_report()
            else:
                print("输入无效：请输入 0 到 5 之间的数字。")

    def _show_activity_ranking(self):
        ranking = self.analytics.get_activity_ranking(7)
        print("\n7日对局频率排行：")
        if not ranking:
            print("最近 7 天没有对局记录。")
            return
        print("排名  玩家          对局数")
        for index, (name, count) in enumerate(ranking, 1):
            print(f"{index:<5} {name:<12}  {count}")

    def _choose_game_type(self, allow_all):
        options = "1. 五子棋  2. 中国象棋" + ("  3. 全部" if allow_all else "") + "  0. 返回"
        print(options)
        choice = read_input("请输入游戏类型: ")
        if is_back(choice):
            return "back", None
        if choice == "1":
            return "ok", "gomoku"
        if choice == "2":
            return "ok", "xiangqi"
        if allow_all and choice == "3":
            return "ok", None
        return "invalid", None

    def _show_win_rates(self):
        status, game_type = self._choose_game_type(allow_all=True)
        if status != "ok":
            if status == "invalid":
                print("输入无效。")
            return
        player_text = read_input("请输入玩家ID或昵称（留空统计全部玩家）: ")
        player_id = None
        if player_text:
            player = self.player_manager.find_player(player_text)
            if player is None:
                print("未找到该玩家。")
                return
            player_id = player.player_id
        period = "weekly"
        period_choice = read_input("统计周期: 1. 每周  2. 每月 (默认 1): ")
        if period_choice == "2":
            period = "monthly"
        if player_id:
            rate = self.analytics.get_win_rate(player_id, game_type)
            print(f"该玩家总胜率: {rate:.2%}")
        stats = self.analytics.get_win_rate_statistics(player_id, game_type, period)
        if not stats:
            print("暂无已完成对局数据。")
            return
        print("游戏类型  周期        对手等级  胜率")
        for stat in stats:
            print(f"{stat.game_type:<9} {stat.period:<11} {stat.opponent_level:<9} {stat.win_rate:.2%}")

    def _show_heatmap(self):
        status, game_type = self._choose_game_type(allow_all=False)
        if status != "ok":
            if status == "invalid":
                print("输入无效。")
            return
        print(self.analytics.render_opening_heatmap(game_type))

    def _show_patterns(self):
        status, game_type = self._choose_game_type(allow_all=False)
        if status != "ok":
            if status == "invalid":
                print("输入无效。")
            return
        support_text = read_input("最小支持度（默认 2）: ")
        min_support = int(support_text) if support_text.isdigit() and int(support_text) > 0 else 2
        patterns = self.analytics.mine_sequence_patterns(game_type, min_support=min_support)
        if not patterns:
            print("未发现满足支持度的高频走法序列（需要已完成的对局数据）。")
            return
        print("支持度  高频走法序列（开局前 12 手）")
        for pattern in patterns[:20]:
            print(f"{pattern.support:<7} {pattern.pattern}")

    def _export_report(self):
        path_text = read_input(f"导出路径（默认 {DEFAULT_REPORT_PATH}）: ")
        path = path_text if path_text else DEFAULT_REPORT_PATH
        if not os.path.isabs(path):
            path = os.path.join(PROJECT_ROOT, path)
        try:
            export = self.analytics.export_csv(path)
        except OSError as error:
            print(f"导出失败：{error}")
            return
        print(f"报表已导出至：{export.file_path}")
        print(f"说明：{export.header_description}")

    # ------------------------------------------------------- system config
    def system_config_menu(self):
        while True:
            print("\n========== 系统配置 ==========")
            print("1. 查看玩家档案")
            print("2. 创建玩家")
            print("3. 删除玩家")
            print("4. 切换棋盘显示样式（当前: "
                  f"{DISPLAY_STYLE_NAMES.get(self.config.display_style, self.config.display_style)}）")
            print("5. 清空所有数据（恢复默认状态）")
            print("0. 返回主菜单")
            choice = read_input("请输入选择: ")
            if is_back(choice):
                return
            if choice == "1":
                self._list_players()
            elif choice == "2":
                self._create_player()
            elif choice == "3":
                self._delete_player()
            elif choice == "4":
                self._set_display_style()
            elif choice == "5":
                self._clear_all_data()
            else:
                print("输入无效：请输入 0 到 5 之间的数字。")

    def _list_players(self):
        players = self.player_manager.list_players()
        print(f"当前玩家档案：{len(players)} 个")
        for player in players:
            print(f"  {player.player_id}  {player.name}  等级 {player.level}  "
                  f"创建于 {format_timestamp(player.created_at)}")

    def _create_player(self):
        name = read_input("请输入新玩家昵称: ")
        player = self.player_manager.create_player(name)
        if player is None:
            print("创建失败：昵称为空、过长或已存在。")
        else:
            print(f"已创建玩家：{player}")

    def _delete_player(self):
        identifier = read_input("请输入要删除的玩家ID或昵称: ")
        player = self.player_manager.find_player(identifier)
        if player is None:
            print("未找到该玩家。")
            return
        if self.player_manager.delete_player(player.player_id):
            print(f"已删除玩家：{player}")
        else:
            print("删除失败。")

    def _set_display_style(self):
        print("1. 紧凑 (compact)  2. 标准 (standard)  3. 扩展 (expanded)")
        choice = read_input("请选择显示样式: ")
        mapping = {"1": DISPLAY_STYLES[0], "2": DISPLAY_STYLES[1], "3": DISPLAY_STYLES[2]}
        if choice not in mapping:
            print("输入无效。")
            return
        self.config.set_display_style(mapping[choice])
        print(f"已切换显示样式为：{DISPLAY_STYLE_NAMES[mapping[choice]]}")

    def _clear_all_data(self):
        confirm = read_input("此操作将清空所有对局与玩家数据，输入 YES 确认: ")
        if confirm != "YES":
            print("已取消。")
            return
        self.db.clear_all_data()
        self.config.reset()
        print("所有数据已清空，系统已恢复默认状态。")
