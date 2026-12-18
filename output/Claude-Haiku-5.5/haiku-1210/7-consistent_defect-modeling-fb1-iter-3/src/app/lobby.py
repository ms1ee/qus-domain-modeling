"""Command line lobby: main menu, battles, history, configuration and analysis screens."""
import time
from datetime import datetime

from data.analytics import AnalyticsCenter, GAME_DIMENSIONS
from data.analytics import mine_sequences  # noqa: F401  (re-exported for convenience)
from game.gomoku import GomokuGame
from game.player import Player, PlayerManager
from game.xiangqi import XiangqiGame
from utils.config import BOARD_STYLES

MAIN_MENU = (
    "Start New Battle",
    "Continue Battle",
    "View Historical Data",
    "Data Analysis Center",
    "Exit System",
)
GAME_NAMES = {"gomoku": "五子棋", "xiangqi": "中国象棋"}


def _format_time(timestamp):
    if not timestamp:
        return "-"
    return datetime.fromtimestamp(timestamp).strftime("%Y-%m-%d %H:%M:%S")


class GameLobby:
    def __init__(self, db_manager, config_manager):
        self.db = db_manager
        self.config = config_manager
        self.player_manager = PlayerManager(db_manager)
        self.analytics = AnalyticsCenter(db_manager)
        self.menu_options = list(MAIN_MENU)
        self.selected_option = None

    @staticmethod
    def parse_menu_choice(text, option_count=len(MAIN_MENU)):
        if text is None:
            return None
        cleaned = text.strip()
        if not cleaned.isdigit():
            return None
        value = int(cleaned)
        if 1 <= value <= option_count:
            return value
        return None

    # ----- main loop ----------------------------------------------------------
    def run(self):
        print("欢迎使用棋类对战与数据统计系统")
        self._check_unfinished_on_startup()
        try:
            while True:
                self._show_main_menu()
                choice = self.parse_menu_choice(input("请输入功能编号 (1-5): "))
                if choice is None:
                    print("输入无效：请输入 1 到 5 之间的数字。")
                    continue
                self.selected_option = choice
                if choice == 1:
                    self.start_new_battle()
                elif choice == 2:
                    self.continue_battle()
                elif choice == 3:
                    self.view_history()
                elif choice == 4:
                    self.analysis_center()
                elif choice == 5:
                    if self.exit_system():
                        break
        except (EOFError, KeyboardInterrupt):
            print()
            self.exit_system()

    def _show_main_menu(self):
        print("\n==== 棋类对战与数据统计系统 ====")
        for index, option in enumerate(self.menu_options, 1):
            print(f"{index}. {option}")

    def _check_unfinished_on_startup(self):
        unfinished = self.db.get_unfinished_game()
        if unfinished:
            self.config.set_unfinished_battle(unfinished["game_id"])
            print(f"检测到未完成的对局 #{unfinished['game_id']}，"
                  f"可通过 'Continue Battle' 继续（数据已自动恢复）。")
        else:
            self.config.set_unfinished_battle(None)

    def exit_system(self):
        self.config.set_last_exit_time(time.time())
        self.config.save()
        print("感谢使用，再见！")
        return True

    # ----- battles ------------------------------------------------------------
    def start_new_battle(self):
        choice = None
        while True:
            print("\n== Start New Battle ==")
            print("1. 五子棋 (Gomoku)")
            print("2. 中国象棋 (Chinese Chess)")
            print("3. 玩家与系统配置 (Player & System Configuration)")
            print("0. 返回")
            choice = input("请选择: ").strip()
            if choice == "0":
                return
            if choice == "3":
                self.configuration_menu()
                continue
            if choice in ("1", "2"):
                break
            print("输入无效，请输入 0-3 之间的数字。")
        game_type = "gomoku" if choice == "1" else "xiangqi"
        player1 = self._choose_player("请选择玩家一（五子棋为黑子/中国象棋为红方）")
        if player1 is None:
            return
        player2 = self._choose_player("请选择玩家二", exclude=player1)
        if player2 is None:
            return
        unfinished = self.db.get_unfinished_game()
        if unfinished:
            self.db.mark_status(unfinished["game_id"], "abandoned", time.time())
            print(f"未完成的对局 #{unfinished['game_id']} 已标记为放弃。")
        game = self._create_game(game_type, player1, player2)
        self._run_game(game)

    def continue_battle(self):
        row = self.db.get_unfinished_game()
        if not row:
            print("没有可继续的未完成对局。")
            return
        player1 = self._load_player(row["player1_id"])
        player2 = self._load_player(row["player2_id"])
        game = self._create_game(row["game_type"], player1, player2)
        game.restore(row["game_id"], row["start_time"], row["move_sequence"])
        print(f"已恢复对局 #{row['game_id']}，共 {len(game.move_history)} 步。")
        self._run_game(game)

    def _create_game(self, game_type, player1, player2):
        if game_type == "gomoku":
            return GomokuGame(player1, player2, self.db, self.config)
        if game_type == "xiangqi":
            return XiangqiGame(player1, player2, self.db, self.config)
        raise ValueError(f"unsupported game type: {game_type}")

    def _run_game(self, game):
        game.play()
        if game.finished:
            if game.winner is not None:
                print(f"对局结束：{game.winner.name} 获胜。")
            else:
                print("对局结束：平局。")

    def _load_player(self, player_id):
        return self.player_manager.get_player(player_id) or Player(player_id, player_id)

    # ----- player selection ---------------------------------------------------
    def _choose_player(self, prompt, exclude=None):
        while True:
            players = self.player_manager.list_players()
            if not players:
                print("当前没有玩家档案。")
                if input("是否现在创建玩家？(y/n): ").strip().lower() != "y":
                    return None
                self.create_player_interactive()
                continue
            print("\n可选玩家:")
            for index, player in enumerate(players, 1):
                print(f"  {index}. {player.name} [{player.player_id}]")
            text = input(f"{prompt} (输入编号或玩家ID, b=返回): ").strip()
            if text.lower() == "b":
                return None
            player = self._match_player(text, players)
            if player is None:
                print("未找到该玩家，请重新输入。")
                continue
            if exclude is not None and player.player_id == exclude.player_id:
                print("两名玩家不能相同，请重新选择。")
                continue
            return player

    @staticmethod
    def _match_player(text, players):
        if text.isdigit():
            index = int(text)
            if 1 <= index <= len(players):
                return players[index - 1]
            return None
        for player in players:
            if player.player_id.lower() == text.lower():
                return player
        return None

    def create_player_interactive(self):
        name = input("请输入新玩家名称: ")
        player = self.player_manager.create_player(name)
        if player is None:
            print("玩家名称不能为空，创建失败。")
        else:
            print(f"玩家创建成功: {player.name} [{player.player_id}]")
        return player

    # ----- history ------------------------------------------------------------
    def view_history(self):
        games = self.db.list_games()
        if not games:
            print("暂无历史对局记录。")
            input("按回车返回...")
            return
        names = {row["player_id"]: row["name"] for row in self.db.list_player_rows()}
        print("\nID    类型      玩家一          玩家二          开始时间             "
              "步数  结果        状态")
        for game in games:
            p1 = names.get(game["player1_id"], game["player1_id"])
            p2 = names.get(game["player2_id"], game["player2_id"])
            winner = names.get(game["winner_id"], game["winner_id"]) if game["winner_id"] else "-"
            result = winner if game["winner_id"] else (game["victory_result"] or "-")
            print(f"{game['game_id']:<5} {GAME_NAMES.get(game['game_type'], game['game_type']):<8} "
                  f"{p1:<15} {p2:<15} {_format_time(game['start_time']):<20} "
                  f"{game['total_moves']:<5} {result:<11} {game['status']}")
            if game["key_move_sequence"]:
                print(f"      关键走法: {game['key_move_sequence']}")
        input("按回车返回...")

    # ----- analysis -----------------------------------------------------------
    def analysis_center(self):
        while True:
            print("\n== Data Analysis Center ==")
            print("1. 7日对战频率排名 (7-day battle frequency ranking)")
            print("2. 胜率统计 (Win rate statistics)")
            print("3. 走法模式挖掘与开局热力图 (Move patterns & opening heatmap)")
            print("4. 导出分析结果为CSV (Export CSV)")
            print("0. 返回")
            choice = input("请选择: ").strip()
            if choice == "0":
                return
            if choice == "1":
                self._show_ranking()
            elif choice == "2":
                self._show_win_rates()
            elif choice == "3":
                self._show_patterns_and_heatmap()
            elif choice == "4":
                self._export_csv()
            else:
                print("输入无效，请输入 0-4 之间的数字。")

    def _choose_game_type_filter(self):
        while True:
            print("游戏类型: 1. 全部 2. 五子棋 3. 中国象棋 0. 返回")
            choice = input("请选择: ").strip()
            if choice == "1":
                return "all"
            if choice == "2":
                return "gomoku"
            if choice == "3":
                return "xiangqi"
            if choice == "0":
                return None
            print("输入无效，请重新选择。")

    def _show_ranking(self):
        ranking = self.analytics.get_activity_ranking(7)
        if not ranking:
            print("最近7天没有对战记录。")
            return
        print("排名  玩家            对战次数")
        for rank, (name, count) in enumerate(ranking, 1):
            print(f"{rank:<5} {name:<15} {count}")

    def _show_win_rates(self):
        game_filter = self._choose_game_type_filter()
        if game_filter is None:
            return
        game_type = None if game_filter == "all" else game_filter
        players = self.player_manager.list_players()
        if not players:
            print("没有玩家档案。")
            return
        print("玩家            总体胜率")
        for player in players:
            rate = self.analytics.get_win_rate(player.player_id, game_type)
            print(f"{player.name:<15} {rate:.2%}")
        period = input("按周期查看 (week/month，直接回车跳过): ").strip().lower()
        if period in ("week", "month"):
            for label, name, rate in self.analytics.get_win_rate_by_period(game_type, period):
                print(f"{label:<10} {name:<15} {rate:.2%}")

    def _show_patterns_and_heatmap(self):
        print("选择游戏类型: 1. 五子棋 2. 中国象棋 0. 返回")
        choice = input("请选择: ").strip()
        if choice == "0":
            return
        if choice not in ("1", "2"):
            print("输入无效。")
            return
        game_type = "gomoku" if choice == "1" else "xiangqi"
        patterns = self.analytics.mine_move_patterns(game_type)
        if patterns:
            print("高频走法序列 (sequence, support):")
            for sequence, support in patterns:
                print(f"  {sequence:<20} {support}")
        else:
            print("未发现高频走法序列。")
        heatmap = self.analytics.get_opening_heatmap(game_type)
        print(heatmap["ascii_rendering"])

    def _export_csv(self):
        path = input("请输入导出文件路径 (默认 analysis_export.csv): ").strip()
        if not path:
            path = "analysis_export.csv"
        game_filter = self._choose_game_type_filter()
        if game_filter is None:
            return
        game_type = None if game_filter == "all" else game_filter
        result = self.analytics.export_csv(path, days=7, game_type=game_type)
        print(f"分析结果已导出: {result['filePath']}")

    # ----- configuration ------------------------------------------------------
    def configuration_menu(self):
        while True:
            print("\n== 玩家与系统配置 ==")
            print("1. 创建玩家档案 (Create player)")
            print("2. 删除玩家档案 (Delete player)")
            print("3. 查看玩家档案 (List players)")
            print("4. 切换棋盘显示样式 (Board display style)")
            print("5. 清空所有系统数据 (Clear all data)")
            print("0. 返回")
            choice = input("请选择: ").strip()
            if choice == "0":
                return
            if choice == "1":
                self.create_player_interactive()
            elif choice == "2":
                self._delete_player_interactive()
            elif choice == "3":
                self._list_players()
            elif choice == "4":
                self._switch_board_style()
            elif choice == "5":
                self._clear_all_data()
            else:
                print("输入无效，请输入 0-5 之间的数字。")

    def _list_players(self):
        players = self.player_manager.list_players()
        if not players:
            print("暂无玩家档案。")
            return
        for index, player in enumerate(players, 1):
            print(f"{index}. {player.name} [{player.player_id}] 等级 {player.level} "
                  f"创建于 {_format_time(player.created_at)}")

    def _delete_player_interactive(self):
        players = self.player_manager.list_players()
        if not players:
            print("暂无玩家档案。")
            return
        self._list_players()
        text = input("请输入要删除的编号或玩家ID (b=返回): ").strip()
        if text.lower() == "b":
            return
        player = self._match_player(text, players)
        if player is None:
            print("未找到该玩家。")
            return
        if input(f"确认删除 {player.name}？(y/n): ").strip().lower() != "y":
            print("已取消删除。")
            return
        if self.player_manager.delete_player(player.player_id):
            print("玩家档案已删除。")
        else:
            print("删除失败。")

    def _switch_board_style(self):
        print(f"当前样式: {self.config.get_board_style()}")
        print("1. compact  2. standard  3. expanded  0. 返回")
        choice = input("请选择: ").strip()
        if choice == "0":
            return
        if choice in ("1", "2", "3"):
            style = BOARD_STYLES[int(choice) - 1]
            self.config.set_board_style(style)
            print(f"棋盘显示样式已切换为 {style}。")
        else:
            print("输入无效。")

    def _clear_all_data(self):
        print("警告：此操作将删除所有对局记录与玩家档案，并恢复默认配置。")
        if input("输入 CLEAR 确认清空: ").strip() != "CLEAR":
            print("已取消。")
            return
        self.db.clear_all()
        self.config.reset_to_defaults()
        print("系统数据已清空，已恢复默认状态。")
