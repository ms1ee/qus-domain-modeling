"""Command line lobby: main menu, battle management, history, analysis center
and system configuration."""
import os
import time

from data.analytics import AnalyticsCenter
from data.database import DatabaseManager
from game.gomoku import GomokuGame
from game.player import PlayerManager
from game.xiangqi import XiangqiGame
from utils.config import DEFAULT_DATA_DIR, DISPLAY_STYLE_NAMES, DISPLAY_STYLES, ConfigManager

GAME_NAMES = {"gomoku": "五子棋", "xiangqi": "中国象棋"}
EXPORT_DIR = os.path.join(DEFAULT_DATA_DIR, "exports")


def read_int(prompt, minimum, maximum):
    """Read an integer in [minimum, maximum], re-prompting on invalid input."""
    while True:
        text = input(prompt).strip()
        if not text.lstrip("-").isdigit():
            print("输入无效，请输入数字编号。")
            continue
        value = int(text)
        if minimum <= value <= maximum:
            return value
        print(f"输入超出范围，请输入 {minimum} 到 {maximum} 之间的数字。")


def format_time(timestamp):
    if timestamp is None:
        return "-"
    return time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(float(timestamp)))


class Lobby:
    def __init__(self):
        self.config = ConfigManager()
        self.db = DatabaseManager(self.config.database_path)
        self.player_manager = PlayerManager(self.db, self.config.max_player_profiles)
        self.analytics = AnalyticsCenter(self.db)

    # ------------------------------------------------------------ utilities
    def name_map(self):
        return {row["player_id"]: row["name"] for row in self.db.list_players()}

    def shutdown(self):
        try:
            self.config.record_exit()
        finally:
            self.db.close()

    def print_main_menu(self):
        print("\n====== 棋类对战与数据统计系统 ======")
        print("1. 开始新对局")
        print("2. 继续对局")
        print("3. 查看历史数据")
        print("4. 数据分析中心")
        print("5. 退出系统")
        print("（输入 C 进入系统配置）")

    def show_recovery_notice(self):
        record = self.db.get_unfinished_game()
        if record is not None:
            name = GAME_NAMES.get(record["game_type"], record["game_type"])
            print(f"检测到未完成的对局（编号 {record['battle_id']}，{name}），可选择 2 继续对局。")

    def select_player(self, title, exclude_id=None):
        while True:
            players = self.player_manager.list_players()
            if not players:
                print("当前没有玩家档案。")
                return None
            print(title)
            for index, player in enumerate(players, 1):
                print(f"  {index}. {player.name} ({player.player_id}, 等级 {player.level})")
            print("  0. 返回")
            choice = read_int("请输入玩家编号: ", 0, len(players))
            if choice == 0:
                return None
            player = players[choice - 1]
            if exclude_id is not None and player.player_id == exclude_id:
                print("不能选择同一名玩家，请重新选择。")
                continue
            return player

    def choose_game_type(self, allow_all=False):
        print("棋种: 1. 五子棋  2. 中国象棋" + ("  3. 全部" if allow_all else "") + "  0. 返回")
        maximum = 3 if allow_all else 2
        choice = read_int("请输入棋种编号: ", 0, maximum)
        if choice == 0:
            return None
        if choice == 1:
            return "gomoku"
        if choice == 2:
            return "xiangqi"
        return None  # "all"

    # ------------------------------------------------------------ main flows
    def run(self):
        self.show_recovery_notice()
        while True:
            self.print_main_menu()
            choice = input("请输入功能编号: ").strip()
            if choice.lower() == "c":
                self.system_config()
            elif choice == "1":
                self.start_new_battle()
            elif choice == "2":
                self.continue_battle()
            elif choice == "3":
                self.view_history()
            elif choice == "4":
                self.analysis_center()
            elif choice == "5":
                print("感谢使用，再见！")
                return
            else:
                print("输入无效：请输入 1-5 之间的数字编号（系统配置请输入 C）。")

    def start_new_battle(self):
        players = self.player_manager.list_players()
        if len(players) < 2:
            print("玩家数量不足（至少需要 2 名玩家），请先在系统配置中创建玩家。")
            return
        game_type = self.choose_game_type()
        if game_type is None:
            return
        first = self.select_player("请选择第一位玩家（五子棋为黑方，象棋为红方）:")
        if first is None:
            return
        second = self.select_player("请选择第二位玩家（五子棋为白方，象棋为黑方）:",
                                    exclude_id=first.player_id)
        if second is None:
            return
        if game_type == "gomoku":
            game = GomokuGame(first, second, self.db, self.config)
        else:
            game = XiangqiGame(first, second, self.db, self.config)
        game.run()

    def continue_battle(self):
        record = self.db.get_unfinished_game()
        if record is None:
            print("没有可继续的未完成对局。")
            return
        first = self.player_manager.get_player(record["player1_id"])
        second = self.player_manager.get_player(record["player2_id"])
        if first is None or second is None:
            print("该对局的玩家档案已被删除，无法继续。")
            return
        if record["game_type"] == "gomoku":
            game = GomokuGame(first, second, self.db, self.config)
        else:
            game = XiangqiGame(first, second, self.db, self.config)
        try:
            game.resume(record["battle_id"])
        except ValueError as exc:
            print(f"恢复对局失败：{exc}")
            return
        print(f"已恢复对局（编号 {record['battle_id']}）。")
        game.run()

    def view_history(self):
        rows = self.db.list_battles()
        if not rows:
            print("暂无历史对局记录。")
            input("按回车返回...")
            return
        names = self.name_map()
        print(f"\n{'编号':>4} {'棋种':<8} {'红/先手':<12} {'黑/后手':<12} {'开始时间':<19} "
              f"{'结束时间':<19} {'步数':>4} {'胜者':<10} {'状态':<6} 关键走法")
        for row in rows:
            winner = names.get(row["winner_id"], row["winner_id"]) if row["winner_id"] else "-"
            status = "已结束" if row["status"] == "finished" else "进行中"
            sequence = (row["key_move_sequence"] or "")[:30]
            print(f"{row['battle_id']:>4} {GAME_NAMES.get(row['game_type'], row['game_type']):<8} "
                  f"{names.get(row['player1_id'], row['player1_id']):<12} "
                  f"{names.get(row['player2_id'], row['player2_id']):<12} "
                  f"{format_time(row['start_time']):<19} {format_time(row['end_time']):<19} "
                  f"{row['total_moves']:>4} {winner:<10} {status:<6} {sequence}")
        input("\n按回车返回...")

    # ------------------------------------------------------------ analysis
    def analysis_center(self):
        while True:
            print("\n====== 数据分析中心 ======")
            print("1. 7日活跃度排行（滑动窗口）")
            print("2. 胜率统计")
            print("3. 开局热力图与高频走法")
            print("4. 导出分析结果为 CSV")
            print("0. 返回主菜单")
            choice = read_int("请输入编号: ", 0, 4)
            if choice == 0:
                return
            if choice == 1:
                self.show_activity_ranking()
            elif choice == 2:
                self.show_win_rates()
            elif choice == 3:
                self.show_heatmap()
            elif choice == 4:
                self.export_analysis()

    def show_activity_ranking(self):
        ranking = self.analytics.get_activity_ranking(7)
        if not ranking:
            print("最近 7 天没有对局记录。")
            return
        print("\n最近 7 天对战频率排行:")
        print(f"{'排名':>4}  {'玩家':<12} 对局次数")
        for rank, (name, count) in enumerate(ranking, 1):
            print(f"{rank:>4}  {name:<12} {count}")

    def show_win_rates(self):
        player = self.select_player("请选择玩家:")
        if player is None:
            return
        game_type = self.choose_game_type(allow_all=True)
        if game_type is None and not self._confirm_all_types():
            return
        rate = self.analytics.get_win_rate(player.player_id, game_type)
        print(f"\n{player.name} 的总胜率: {rate * 100:.2f}%")
        for period in ("weekly", "monthly"):
            stats = self.analytics.get_period_win_rates(player.player_id, game_type, period)
            print(f"\n按{'周' if period == 'weekly' else '月'}统计:")
            for item in stats:
                print(f"  {item.period_label}: {item.wins}/{item.total_games} "
                      f"胜率 {item.win_rate * 100:.2f}%")
            if not stats:
                print("  暂无数据")
        print("\n按对手等级统计:")
        for item in self.analytics.get_opponent_level_win_rates(player.player_id, game_type):
            print(f"  对手{item.period_label}: {item.wins}/{item.total_games} "
                  f"胜率 {item.win_rate * 100:.2f}%")

    def _confirm_all_types(self):
        return True

    def show_heatmap(self):
        game_type = self.choose_game_type()
        if game_type is None:
            return
        heatmap = self.analytics.build_opening_heatmap(game_type)
        print(f"\n生成时间: {format_time(heatmap.generated_at)}")
        print(heatmap.ascii_rendering)
        print("\n高频走法序列（支持度 = 出现的对局数）:")
        if not heatmap.patterns:
            print("  暂无满足最小支持度的高频序列。")
        for pattern in heatmap.patterns:
            print(f"  {pattern.sequence}  支持度={pattern.support}")

    def export_analysis(self):
        print("导出内容: 1. 活跃度排行  2. 胜率统计  3. 高频走法序列  0. 返回")
        choice = read_int("请输入编号: ", 0, 3)
        if choice == 0:
            return
        stamp = time.strftime("%Y%m%d_%H%M%S")
        if choice == 1:
            path = os.path.join(EXPORT_DIR, f"activity_ranking_{stamp}.csv")
            result = self.analytics.export_activity_ranking(path, days=7)
        elif choice == 2:
            player = self.select_player("请选择玩家:")
            if player is None:
                return
            game_type = self.choose_game_type(allow_all=True)
            path = os.path.join(EXPORT_DIR, f"win_rate_{player.player_id}_{stamp}.csv")
            result = self.analytics.export_win_rates(path, player.player_id, game_type)
        else:
            game_type = self.choose_game_type()
            if game_type is None:
                return
            path = os.path.join(EXPORT_DIR, f"opening_patterns_{game_type}_{stamp}.csv")
            result = self.analytics.export_opening_patterns(path, game_type)
        print(f"已导出到: {result.file_path}")

    # ------------------------------------------------------------ system config
    def system_config(self):
        while True:
            print("\n====== 系统配置 ======")
            print("1. 玩家管理")
            print("2. 切换棋盘显示样式（当前: "
                  f"{DISPLAY_STYLE_NAMES.get(self.config.board_display_style)}）")
            print("3. 清空所有数据（恢复默认状态）")
            print("0. 返回主菜单")
            choice = read_int("请输入编号: ", 0, 3)
            if choice == 0:
                return
            if choice == 1:
                self.manage_players()
            elif choice == 2:
                self.switch_display_style()
            elif choice == 3:
                self.clear_all_data()

    def manage_players(self):
        while True:
            players = self.player_manager.list_players()
            print(f"\n当前玩家（{len(players)}/{self.config.max_player_profiles}）:")
            for index, player in enumerate(players, 1):
                print(f"  {index}. {player.name} ({player.player_id})")
            print("1. 创建玩家  2. 删除玩家  0. 返回")
            choice = read_int("请输入编号: ", 0, 2)
            if choice == 0:
                return
            if choice == 1:
                name = input("请输入玩家昵称（1-12 个字符，不可重复）: ").strip()
                player = self.player_manager.create_player(name)
                if player is None:
                    print("创建失败：昵称为空/过长、昵称已存在，或已达到玩家上限。")
                else:
                    print(f"已创建玩家 {player.name}（编号 {player.player_id}）。")
            else:
                target = self.select_player("请选择要删除的玩家:")
                if target is None:
                    continue
                confirm = input(f"确认删除玩家 {target.name}？(y/n): ").strip().lower()
                if confirm == "y":
                    if self.player_manager.delete_player(target.player_id):
                        print("玩家已删除。")
                    else:
                        print("删除失败。")

    def switch_display_style(self):
        print("显示样式: 1. 紧凑  2. 标准  3. 扩展  0. 返回")
        choice = read_int("请输入编号: ", 0, 3)
        if choice == 0:
            return
        style = DISPLAY_STYLES[choice - 1]
        self.config.set_display_style(style)
        print(f"已切换为{DISPLAY_STYLE_NAMES[style]}模式。")

    def clear_all_data(self):
        confirm = input("此操作将清空所有对局、玩家与配置数据，输入 YES 确认: ").strip()
        if confirm != "YES":
            print("已取消。")
            return
        self.db.clear_all_data()
        self.config.reset_to_defaults()
        print("系统数据已清空，恢复为默认状态。")


def run_app():
    lobby = Lobby()
    try:
        lobby.run()
    except (EOFError, KeyboardInterrupt):
        print("\n系统已退出。")
    finally:
        lobby.shutdown()
