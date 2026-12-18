"""Command line application: main menu, battle flow, history, analysis and configuration."""
from datetime import datetime

from data.analytics import AnalyticsCenter
from data.database import DatabaseManager, DEFAULT_DB_PATH, KEY_MOVE_COUNT
from game.gomoku import GomokuGame
from game.player import Player, PlayerManager
from game.xiangqi import XiangqiGame
from utils.config import ConfigManager, DISPLAY_STYLES
from utils.console import ask, confirm, ExitRequested

GAME_NAMES = {"gomoku": "五子棋", "xiangqi": "中国象棋"}
STYLE_NAMES = {"compact": "紧凑", "standard": "标准", "expanded": "扩展"}
MAIN_MENU_ITEMS = (
    "开始新对局 (Start New Battle)",
    "继续对局 (Continue Battle)",
    "查看历史数据 (View Historical Data)",
    "数据分析中心 (Data Analysis Center)",
    "退出系统 (Exit System)",
)
DEFAULT_EXPORT_PATH = "analysis_report.csv"


def format_time(timestamp):
    if not timestamp:
        return "-"
    return datetime.fromtimestamp(timestamp).strftime("%Y-%m-%d %H:%M:%S")


class GameApplication:
    """Top-level controller of the command line system."""

    def __init__(self, db_path=None, config_path=None):
        self.config = ConfigManager(config_path)
        self.db = DatabaseManager(db_path or DEFAULT_DB_PATH)
        self.players = PlayerManager(self.db, self.config)
        self.analytics = AnalyticsCenter(self.db)

    # ----- main loop -----
    def run(self):
        try:
            self._report_unfinished_on_startup()
            while True:
                self._show_main_menu()
                choice = ask("请输入功能编号 (1-5): ").strip()
                if choice == "1":
                    self.start_new_battle()
                elif choice == "2":
                    self.continue_battle()
                elif choice == "3":
                    self.view_history()
                elif choice == "4":
                    self.analysis_center()
                elif choice == "5":
                    if confirm("确认退出系统吗"):
                        break
                else:
                    print("输入无效：请输入 1 到 5 之间的数字。")
        except ExitRequested:
            print()
        finally:
            try:
                self.db.mark_all_unfinished_for_recovery()
            except Exception:
                pass
            self.db.close()
        print("已退出系统，感谢使用！")

    def _show_main_menu(self):
        print()
        print("=" * 50)
        print("   棋类对战与数据统计系统 (Board Game Battle System)")
        print("=" * 50)
        for index, item in enumerate(MAIN_MENU_ITEMS, start=1):
            print(f"  {index}. {item}")
        print("-" * 50)

    def _report_unfinished_on_startup(self):
        unfinished = self.db.get_unfinished_games()
        if not unfinished:
            return
        print(f"检测到 {len(unfinished)} 场未完成的对局，已自动记录，可通过【继续对局】恢复。")
        for game in unfinished:
            self.db.mark_recovered(game["game_id"])

    # ----- helpers -----
    def _player_or_placeholder(self, player_id):
        player = self.players.get_player(player_id)
        return player if player is not None else Player(player_id, player_id)

    def _create_game(self, game_type, player1, player2):
        if game_type == "gomoku":
            return GomokuGame(player1, player2, self.db, self.config)
        return XiangqiGame(player1, player2, self.db, self.config)

    def _select_player(self, title, exclude=None):
        while True:
            players = self.players.list_players()
            if not players:
                print("当前没有玩家档案，请先在【系统配置】中创建玩家。")
                return None
            print(title)
            for index, player in enumerate(players, start=1):
                print(f"  {index}. {player.name} ({player.player_id})")
            print("  0. 返回")
            choice = ask("请输入玩家编号: ").strip()
            if choice == "0":
                return None
            if not choice.isdigit() or not 1 <= int(choice) <= len(players):
                print("输入无效：请输入列表中的玩家编号。")
                continue
            selected = players[int(choice) - 1]
            if exclude is not None and selected.player_id == exclude:
                print("两名玩家不能相同，请重新选择。")
                continue
            return selected

    def _after_battle(self, game):
        if game.finished:
            if game.winner is not None:
                print(f"本局结果：{game.winner.name} 获胜。")
            else:
                print("本局结果：平局。")
        else:
            print("对局未结束，已保存进度。")

    # ----- 1. start new battle -----
    def start_new_battle(self):
        game_type = self._choose_game_type()
        if game_type is None:
            return
        player1 = self._select_player("选择玩家1（五子棋为黑方先手，象棋为红方先手）")
        if player1 is None:
            return
        player2 = self._select_player("选择玩家2", exclude=player1.player_id)
        if player2 is None:
            return
        game = self._create_game(game_type, player1, player2)
        game.start()
        self._after_battle(game)

    def _choose_game_type(self):
        while True:
            print("请选择对局类型：")
            print("  1. 五子棋 (Gomoku)")
            print("  2. 中国象棋 (Xiangqi)")
            print("  3. 系统配置")
            print("  0. 返回")
            choice = ask("请输入编号: ").strip()
            if choice == "0":
                return None
            if choice == "1":
                return "gomoku"
            if choice == "2":
                return "xiangqi"
            if choice == "3":
                self.system_config()
                continue
            print("输入无效：请输入 0 到 3 之间的数字。")

    # ----- 2. continue battle -----
    def continue_battle(self):
        unfinished = self.db.get_unfinished_games()
        if not unfinished:
            print("没有可继续的未完成对局。")
            return
        print("未完成的对局：")
        for index, record in enumerate(unfinished, start=1):
            print(f"  {index}. 对局#{record['game_id']} | {GAME_NAMES.get(record['game_type'], record['game_type'])} | "
                  f"已走 {record['total_moves']} 步 | 最后保存 {format_time(record['last_saved_at'])}")
        print("  0. 返回")
        choice = ask("请输入要继续的对局编号: ").strip()
        if choice == "0":
            return
        if not choice.isdigit() or not 1 <= int(choice) <= len(unfinished):
            print("输入无效：请输入列表中的对局编号。")
            return
        record = unfinished[int(choice) - 1]
        player1 = self._player_or_placeholder(record["player1_id"])
        player2 = self._player_or_placeholder(record["player2_id"])
        game = self._create_game(record["game_type"], player1, player2)
        try:
            game.resume(record["game_id"], record["move_sequence"], record["start_time"])
        except ValueError as error:
            print(f"对局数据损坏，无法恢复：{error}")
            return
        self._after_battle(game)

    # ----- 3. history -----
    def view_history(self):
        games = self.db.get_all_games()
        if not games:
            print("暂无历史对局记录。")
            return
        names = self.db.player_name_map()
        print("-" * 110)
        print("编号 | 类型 | 玩家1(黑/红) | 玩家2(白/黑) | 开始时间 | 结束时间 | 总步数 | 胜者 | 状态 | 认输 | 关键走法")
        print("-" * 110)
        for game in games:
            p1 = names.get(game["player1_id"], game["player1_id"])
            p2 = names.get(game["player2_id"], game["player2_id"])
            if game["winner_id"]:
                winner = names.get(game["winner_id"], game["winner_id"])
            else:
                winner = "平局/无" if game["status"] == "finished" else "-"
            status = "已结束" if game["status"] == "finished" else "进行中"
            forfeit = "是" if game["forfeited"] else "否"
            key_moves = " ".join((game["key_move_sequence"] or "").split()[:KEY_MOVE_COUNT])
            print(f"{game['game_id']} | {GAME_NAMES.get(game['game_type'], game['game_type'])} | {p1} | {p2} | "
                  f"{format_time(game['start_time'])} | {format_time(game['end_time'])} | "
                  f"{game['total_moves']} | {winner} | {status} | {forfeit} | {key_moves}")
        print("-" * 110)
        choice = ask("输入对局编号查看操作日志（直接回车返回）: ").strip()
        if not choice:
            return
        if not choice.isdigit():
            print("输入无效：请输入对局编号。")
            return
        logs = self.db.get_operation_logs(int(choice))
        if not logs:
            print("该对局没有操作日志。")
            return
        for log in logs:
            print(f"[{format_time(log['timestamp'])}] {log['operation_type']}: {log['details']}")

    # ----- 4. analysis center -----
    def analysis_center(self):
        while True:
            print()
            print("数据分析中心：")
            print("  1. 近7日对战频率排行")
            print("  2. 胜率统计（按类型/时间/对手等级）")
            print("  3. 开局分析（序列模式挖掘与热力图）")
            print("  4. 导出分析结果为 CSV")
            print("  0. 返回")
            choice = ask("请输入编号: ").strip()
            if choice == "0":
                return
            if choice == "1":
                self._show_activity_ranking()
            elif choice == "2":
                self._show_win_rate()
            elif choice == "3":
                self._show_opening_analysis()
            elif choice == "4":
                self._export_report()
            else:
                print("输入无效：请输入 0 到 4 之间的数字。")

    def _show_activity_ranking(self):
        ranking = self.analytics.get_activity_ranking(7)
        if not ranking:
            print("近7日暂无对战记录。")
            return
        print("排名 | 玩家 | 近7日对战次数")
        for position, (name, count) in enumerate(ranking, start=1):
            print(f"{position:>4} | {name} | {count}")

    def _choose_game_filter(self):
        print("选择对局类型：1. 全部  2. 五子棋  3. 中国象棋  0. 返回")
        choice = ask("请输入编号: ").strip()
        mapping = {"1": None, "2": "gomoku", "3": "xiangqi"}
        if choice == "0" or choice not in mapping:
            return "invalid" if choice not in ("0",) and choice not in mapping else None
        return mapping[choice]

    def _show_win_rate(self):
        player = self._select_player("选择要统计的玩家")
        if player is None:
            return
        game_filter = self._choose_game_filter()
        if game_filter == "invalid":
            print("输入无效。")
            return
        if game_filter is None and not self._last_filter_selected():
            return
        rate = self.analytics.get_win_rate(player.player_id, game_filter)
        print(f"总体胜率：{rate * 100:.1f}%")
        by_period = self.analytics.get_win_rate_by_period(player.player_id, "monthly", game_filter)
        if by_period:
            print("按月胜率：")
            for label, value in by_period.items():
                print(f"  {label}: {value * 100:.1f}%")
        by_level = self.analytics.get_win_rate_by_opponent_level(player.player_id, game_filter)
        print("按对手等级胜率（初级<5场，中级<20场，高级>=20场）：")
        for level, value in by_level.items():
            print(f"  {level}: {value * 100:.1f}%")

    def _last_filter_selected(self):
        return True

    def _show_opening_analysis(self):
        print("选择对局类型：1. 五子棋  2. 中国象棋  0. 返回")
        choice = ask("请输入编号: ").strip()
        if choice == "0":
            return
        if choice not in ("1", "2"):
            print("输入无效。")
            return
        game_type = "gomoku" if choice == "1" else "xiangqi"
        support_text = ask("请输入最小支持度（默认 2）: ").strip() or "2"
        if not support_text.isdigit() or int(support_text) < 1:
            print("输入无效：支持度必须为正整数。")
            return
        patterns = self.analytics.get_sequence_patterns(game_type, min_support=int(support_text))
        if not patterns:
            print("没有满足条件的高频开局序列。")
        else:
            print("高频开局序列（前20）：")
            print("序列 | 支持度 | 长度")
            for row in patterns[:20]:
                print(f"{row['patternSequence']} | {row['support']} | {row['length']}")
        print(self.analytics.get_opening_heatmap(game_type))

    def _export_report(self):
        path = ask(f"请输入导出文件路径（默认 {DEFAULT_EXPORT_PATH}）: ").strip() or DEFAULT_EXPORT_PATH
        try:
            report = self.analytics.export_csv(path)
        except OSError as error:
            print(f"导出失败：{error}")
            return
        print(f"导出成功：{report['filePath']}（格式 {report['format']}，包含表头说明）")

    # ----- 5. system configuration (reachable from the battle type menu) -----
    def system_config(self):
        while True:
            print()
            print("系统配置：")
            print("  1. 玩家档案管理")
            print(f"  2. 切换棋盘显示样式（当前：{STYLE_NAMES.get(self.config.get_display_style())}）")
            print("  3. 清空所有数据（恢复默认状态）")
            print("  0. 返回")
            choice = ask("请输入编号: ").strip()
            if choice == "0":
                return
            if choice == "1":
                self._manage_players()
            elif choice == "2":
                self._switch_display_style()
            elif choice == "3":
                self._clear_all_data()
            else:
                print("输入无效：请输入 0 到 3 之间的数字。")

    def _manage_players(self):
        while True:
            players = self.players.list_players()
            print(f"当前玩家档案（{len(players)}/{self.players.max_profiles()}）：")
            for player in players:
                print(f"  - {player.name} ({player.player_id})")
            print("  1. 创建玩家  2. 删除玩家  0. 返回")
            choice = ask("请输入编号: ").strip()
            if choice == "0":
                return
            if choice == "1":
                name = ask("请输入玩家名称（1-12个字符）: ")
                error = self.players.get_creation_error(name)
                if error:
                    print(error)
                    continue
                player = self.players.create_player(name)
                if player is None:
                    print("创建玩家失败，请重试。")
                else:
                    print(f"玩家创建成功：{player.name} ({player.player_id})")
            elif choice == "2":
                target = self._select_player("选择要删除的玩家")
                if target is None:
                    continue
                if confirm(f"确认删除玩家 {target.name} 吗"):
                    if self.players.delete_player(target.player_id):
                        print("玩家已删除。")
                    else:
                        print("删除失败。")
            else:
                print("输入无效：请输入 0 到 2 之间的数字。")

    def _switch_display_style(self):
        print("选择显示样式：1. 紧凑 (compact)  2. 标准 (standard)  3. 扩展 (expanded)")
        choice = ask("请输入编号: ").strip()
        mapping = {"1": "compact", "2": "standard", "3": "expanded"}
        if choice not in mapping:
            print("输入无效：请输入 1 到 3 之间的数字。")
            return
        style = mapping[choice]
        if style not in DISPLAY_STYLES or not self.config.set_display_style(style):
            print("保存显示样式失败。")
        else:
            print(f"显示样式已切换为：{STYLE_NAMES[style]}")

    def _clear_all_data(self):
        text = ask("此操作将删除所有玩家、对局与日志并恢复默认设置，输入 YES 确认: ").strip()
        if text != "YES":
            print("已取消清空操作。")
            return
        self.db.clear_all()
        self.config.reset_to_defaults()
        print("所有数据已清空，系统已恢复默认状态。")
