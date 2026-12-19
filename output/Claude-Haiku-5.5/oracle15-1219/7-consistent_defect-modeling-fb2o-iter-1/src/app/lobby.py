"""Game lobby: main menu, battle launching, history viewing, analysis and configuration UI."""
import os
import time

from data.analytics import AnalyticsCenter
from game.gomoku import GomokuGame
from game.player import PlayerManager
from game.xiangqi import XiangqiGame
from utils.config import DATA_DIR, DISPLAY_STYLES

MENU_OPTIONS = [
    "开始新对局 (Start New Battle)",
    "继续对局 (Continue Battle)",
    "查看历史数据 (View Historical Data)",
    "数据分析中心 (Data Analysis Center)",
    "退出系统 (Exit System)",
]
GAME_CLASSES = {"gomoku": GomokuGame, "xiangqi": XiangqiGame}
GAME_NAMES = {"gomoku": "五子棋 (Gomoku)", "xiangqi": "中国象棋 (Chinese Chess)"}
STYLE_CHOICES = {"1": "compact", "2": "standard", "3": "expanded"}


def ask(prompt):
    return input(prompt).strip()


def format_time(timestamp):
    if not timestamp:
        return "-"
    return time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(timestamp))


class GameLobby:
    """Main menu controller."""

    def __init__(self, db_manager, config_manager):
        self.db = db_manager
        self.config = config_manager
        self.players = PlayerManager(db_manager)
        self.analytics = AnalyticsCenter(db_manager)
        self.menu_options = list(MENU_OPTIONS)
        self.selected_option = None
        self.unfinished_battle_exists = False

    # ----- main loop -----------------------------------------------------
    def show_menu(self):
        print("\n==============================")
        print("   命令行棋类对战与数据系统")
        print("==============================")
        for index, option in enumerate(self.menu_options, start=1):
            print(f"{index}. {option}")
        print("C. 系统配置 (System Configuration)")
        print("------------------------------")

    def run(self):
        self.unfinished_battle_exists = self.db.get_unfinished_game() is not None
        if self.unfinished_battle_exists:
            print("提示：检测到未完成的对局，可选择「继续对局」恢复。")
        while True:
            self.show_menu()
            raw = ask("请输入功能编号 (1-5): ")
            if raw.lower() == "c":
                self.system_config()
                continue
            if not raw.isdigit() or not 1 <= int(raw) <= len(self.menu_options):
                print("输入错误：请输入 1 到 5 之间的数字。")
                continue
            self.selected_option = int(raw)
            if self.selected_option == 1:
                self.start_new_battle()
            elif self.selected_option == 2:
                self.continue_battle()
            elif self.selected_option == 3:
                self.view_history()
            elif self.selected_option == 4:
                self.analysis_center()
            else:
                print("感谢使用，再见！")
                break
            self.unfinished_battle_exists = self.db.get_unfinished_game() is not None

    # ----- player helpers ------------------------------------------------
    def _show_players(self, players):
        print("当前玩家档案：")
        for index, player in enumerate(players, start=1):
            print(f"  {index}. {player.name} (ID: {player.player_id})")

    def _create_player_interactive(self):
        name = ask("请输入新玩家名称(1-12字符，不可重复，回车取消): ")
        if not name:
            return None
        player = self.players.create_player(name)
        if player is None:
            print("创建失败：名称为空、过长或已存在。")
        else:
            print(f"已创建玩家 {player.name}（ID: {player.player_id}）")
        return player

    # ----- battles -------------------------------------------------------
    def start_new_battle(self):
        print("请选择棋种：1. 五子棋  2. 中国象棋  0. 返回")
        choice = ask("请选择: ")
        if choice == "0":
            return
        if choice not in GAME_CLASSES and choice not in ("1", "2"):
            print("输入错误：请输入 0、1 或 2。")
            return
        game_type = "gomoku" if choice == "1" else "xiangqi"

        players = self.players.list_players()
        while len(players) < 2:
            print("至少需要两名玩家档案，请先创建。")
            if self._create_player_interactive() is None:
                print("已取消开始对局。")
                return
            players = self.players.list_players()

        self._show_players(players)
        while True:
            raw = ask("请输入两名玩家编号(如 1 2)，0 返回: ").split()
            if raw == ["0"]:
                return
            if (len(raw) != 2 or not all(item.isdigit() for item in raw)
                    or not all(1 <= int(item) <= len(players) for item in raw)):
                print("输入错误：请输入两个有效的玩家编号。")
                continue
            if raw[0] == raw[1]:
                print("输入错误：两名玩家不能相同。")
                continue
            break
        player1 = players[int(raw[0]) - 1]
        player2 = players[int(raw[1]) - 1]

        game = GAME_CLASSES[game_type](player1, player2, self.db, self.config)
        game.run()

    def continue_battle(self):
        record = self.db.get_unfinished_game()
        if record is None:
            print("没有未完成的对局。")
            return
        player1 = self.players.get_player(record["player1_id"])
        player2 = self.players.get_player(record["player2_id"])
        if player1 is None or player2 is None:
            print("无法恢复：对局玩家档案已被删除。")
            return
        game_class = GAME_CLASSES.get(record["game_type"])
        if game_class is None:
            print("无法恢复：未知棋种。")
            return
        try:
            game = game_class(player1, player2, self.db, self.config)
            game.resume(record)
        except ValueError as error:
            print(f"恢复失败：{error}")
            return
        print(f"已恢复对局 #{record['game_id']}（{GAME_NAMES[record['game_type']]}）。")
        game.run()

    # ----- history -------------------------------------------------------
    def view_history(self):
        names = {p.player_id: p.name for p in self.players.list_players()}
        games = self.db.list_games()
        if not games:
            print("暂无历史对局记录。")
            return
        print(f"{'ID':>4} {'棋种':<12} {'玩家1':<10} {'玩家2':<10} {'开始时间':<20} "
              f"{'结束时间':<20} {'步数':>5} {'结果':<12} {'状态':<8}")
        for g in games:
            if g["status"] != "finished":
                result = "进行中"
            elif g["winner_id"] is None:
                result = "平局"
            else:
                result = f"胜: {names.get(g['winner_id'], g['winner_id'])}"
            print(f"{g['game_id']:>4} {GAME_NAMES.get(g['game_type'], g['game_type']):<12} "
                  f"{names.get(g['player1_id'], g['player1_id']):<10} "
                  f"{names.get(g['player2_id'], g['player2_id']):<10} "
                  f"{format_time(g['start_time']):<20} {format_time(g['end_time']):<20} "
                  f"{g['total_moves']:>5} {result:<12} {g['status']:<8}")

    # ----- analysis ------------------------------------------------------
    def analysis_center(self):
        while True:
            print("\n===== 数据分析中心 =====")
            print("1. 七日对局频次排行 (Activity Ranking)")
            print("2. 胜率统计 (Win Rate)")
            print("3. 开局热力图 (Opening Heatmap)")
            print("4. 高频走法序列 (Sequence Patterns)")
            print("5. 导出分析结果 CSV (Export)")
            print("0. 返回主菜单")
            choice = ask("请选择: ")
            if choice == "0":
                return
            if choice == "1":
                self._show_ranking()
            elif choice == "2":
                self._show_win_rates()
            elif choice == "3":
                self._show_heatmaps()
            elif choice == "4":
                self._show_sequences()
            elif choice == "5":
                self._export()
            else:
                print("输入无效，请重新选择。")

    def _show_ranking(self):
        ranking = self.analytics.get_activity_ranking(7)
        if not ranking:
            print("最近七天没有对局记录。")
            return
        print("最近七天对局频次排行：")
        for rank, (name, count) in enumerate(ranking, start=1):
            print(f"  第{rank}名  {name:<12} 对局数: {count}")

    def _show_win_rates(self):
        players = self.players.list_players()
        if not players:
            print("暂无玩家。")
            return
        print("玩家总体胜率：")
        for player in players:
            overall = self.analytics.get_win_rate(player.player_id)
            by_type = {gt: self.analytics.get_win_rate(player.player_id, gt)
                       for gt in GAME_CLASSES}
            print(f"  {player.name:<12} 总胜率 {overall * 100:6.2f}%  "
                  f"五子棋 {by_type['gomoku'] * 100:6.2f}%  "
                  f"象棋 {by_type['xiangqi'] * 100:6.2f}%")
        period = ask("按时间段统计：1. 周  2. 月  (回车跳过): ")
        if period not in ("1", "2"):
            return
        period_type = "week" if period == "1" else "month"
        stats = self.analytics.get_win_rate_statistics(None, period_type)
        if not stats:
            print("暂无已完成的对局数据。")
            return
        print(f"{'棋种':<10} {'周期':<10} {'对手等级':>8} {'场次':>6} {'胜场':>6} {'胜率':>8}")
        for s in stats:
            print(f"{s['gameType']:<10} {s['period']:<10} {s['opponentLevel']:>8} "
                  f"{s['games']:>6} {s['wins']:>6} {s['winRate'] * 100:>7.2f}%")

    def _show_heatmaps(self):
        for game_type in GAME_CLASSES:
            print(f"--- {GAME_NAMES[game_type]} 开局热力图 ---")
            print(self.analytics.render_heatmap(game_type))

    def _show_sequences(self):
        print("1. 五子棋  2. 中国象棋")
        game_type = "gomoku" if ask("请选择棋种: ") != "2" else "xiangqi"
        patterns = self.analytics.mine_frequent_sequences(game_type)
        if not patterns:
            print("没有达到最小支持度的高频走法序列。")
            return
        print("高频走法序列 (序列 -> 支持度):")
        for sequence, support in patterns:
            print(f"  {sequence:<20} {support}")

    def _export(self):
        default_name = f"analysis_{time.strftime('%Y%m%d_%H%M%S')}.csv"
        default_path = os.path.join(DATA_DIR, "exports", default_name)
        path = ask(f"请输入导出路径(回车使用 {default_path}): ") or default_path
        try:
            report = self.analytics.export_csv(path)
        except OSError as error:
            print(f"导出失败：{error}")
            return
        print(f"导出成功：{report['filePath']}（含字段说明表头）")

    # ----- configuration -------------------------------------------------
    def system_config(self):
        while True:
            print("\n===== 系统配置 =====")
            print("1. 玩家档案管理")
            print(f"2. 棋盘显示样式（当前: {self.config.display_style}）")
            print("3. 清空所有数据（恢复默认状态）")
            print("0. 返回主菜单")
            choice = ask("请选择: ")
            if choice == "0":
                return
            if choice == "1":
                self._manage_players()
            elif choice == "2":
                self._switch_style()
            elif choice == "3":
                self._clear_all()
            else:
                print("输入无效，请重新选择。")

    def _manage_players(self):
        while True:
            players = self.players.list_players()
            print(f"\n玩家档案（{len(players)} 个，配置参考上限 {self.config.max_player_profiles}）：")
            self._show_players(players)
            print("1. 新建玩家  2. 删除玩家  0. 返回")
            choice = ask("请选择: ")
            if choice == "0":
                return
            if choice == "1":
                self._create_player_interactive()
            elif choice == "2":
                pid = ask("请输入要删除的玩家ID(如 P001)，回车取消: ")
                if not pid:
                    continue
                if self.players.get_player(pid) is None:
                    print("未找到该玩家ID。")
                    continue
                confirm = ask("确认删除？(y/N): ")
                if confirm.lower() == "y":
                    self.players.delete_player(pid)
                    print("玩家档案已删除（历史对局记录保留）。")
            else:
                print("输入无效。")

    def _switch_style(self):
        print("1. compact（紧凑）  2. standard（标准）  3. expanded（扩展）")
        choice = ask("请选择显示样式: ")
        style = STYLE_CHOICES.get(choice)
        if style is None or style not in DISPLAY_STYLES:
            print("输入无效，样式未修改。")
            return
        self.config.set_display_style(style)
        print(f"棋盘显示样式已切换为 {style}。")

    def _clear_all(self):
        confirm = ask("此操作将删除所有玩家与对局数据并恢复默认配置，输入 YES 确认: ")
        if confirm != "YES":
            print("已取消清空。")
            return
        self.db.clear_all_data()
        self.config.reset_to_defaults()
        print("所有数据已清空，系统已恢复默认状态。")
