"""Command-line application: main menu, battle flow, history, analysis and system configuration."""

import os
import time

from data.analytics import AnalyticsCenter, PERIOD_TYPES
from data.database import DatabaseManager
from game.base_game import RESULT_SUSPENDED
from game.gomoku import GomokuGame
from game.player import PlayerManager
from game.xiangqi import XiangqiGame
from utils.config import (
    DEFAULT_DB_PATH,
    DISPLAY_STYLES,
    PROJECT_ROOT,
    ConfigManager,
)

GAME_CLASSES = {"gomoku": GomokuGame, "xiangqi": XiangqiGame}
GAME_LABELS = {"gomoku": "五子棋", "xiangqi": "中国象棋"}
STYLE_LABELS = {"compact": "紧凑模式", "standard": "标准模式", "expanded": "扩展模式"}
RESULT_LABELS = {
    "five_in_a_row": "五连获胜",
    "checkmate": "将死",
    "stalemate": "困毙",
    "forfeit": "认输",
    "draw": "和棋",
    "move_limit": "回合上限和棋",
    "win": "获胜",
}
STATUS_LABELS = {"in_progress": "进行中", "finished": "已结束", "abandoned": "已放弃"}
MAIN_MENU_ITEMS = (
    ("1", "Start New Battle"),
    ("2", "Continue Battle"),
    ("3", "View Historical Data"),
    ("4", "Data Analysis Center"),
    ("5", "Exit System"),
)


def format_time(timestamp):
    if not timestamp:
        return "-"
    return time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(timestamp))


class BattleApp:
    """Top-level controller for the command-line application."""

    def __init__(self, db_path=None, config_path=None):
        self.config = ConfigManager(config_path)
        self.db = DatabaseManager(db_path or DEFAULT_DB_PATH)
        self.player_manager = PlayerManager(self.db)
        self.analytics = AnalyticsCenter(self.db)
        self.running = False

    # ------------------------------------------------------------ main loop
    def run(self):
        self.running = True
        try:
            self._report_unfinished()
            while self.running:
                self._print_main_menu()
                choice = self._read_main_choice()
                self._dispatch(choice)
        except (KeyboardInterrupt, EOFError):
            print("\n检测到中断，正在保存数据...")
        finally:
            self.shutdown()

    def shutdown(self):
        self.config.save()
        self.db.close()

    def _input(self, prompt):
        return input(prompt).strip()

    def _print_main_menu(self):
        print("\n==================== 棋类对战与数据统计系统 ====================")
        for key, label in MAIN_MENU_ITEMS:
            print(f"  {key}. {label}")
        print("  c. System Configuration")
        print("================================================================")

    def _read_main_choice(self):
        valid = {key for key, _ in MAIN_MENU_ITEMS} | {"c"}
        while True:
            raw = self._input("请选择功能编号: ").lower()
            if raw in valid:
                return raw
            print("输入错误：请输入菜单中的数字编号（1-5），或输入 c 进入系统配置。")

    def _dispatch(self, choice):
        if choice == "1":
            self._start_new_battle()
        elif choice == "2":
            self._continue_battle()
        elif choice == "3":
            self._view_history()
        elif choice == "4":
            self._analysis_center()
        elif choice == "5":
            self.running = False
            print("感谢使用，再见！")
        elif choice == "c":
            self._system_config()

    def _report_unfinished(self):
        unfinished = self.db.list_unfinished_games()
        if unfinished:
            print(
                f"检测到 {len(unfinished)} 场未完成的对局（上次退出时自动保存），"
                "可选择 2 Continue Battle 继续。"
            )

    # ------------------------------------------------------ battle selection
    def _ask_game_type(self, allow_all=False):
        """Return 'gomoku', 'xiangqi', 'all' (if allowed) or None to cancel."""
        options = {"1": "gomoku", "2": "xiangqi"}
        while True:
            print("  1. 五子棋 (Gomoku)")
            print("  2. 中国象棋 (Xiangqi)")
            if allow_all:
                print("  3. 全部")
            print("  0. 返回")
            raw = self._input("请选择游戏类型: ")
            if raw == "0":
                return None
            if raw in options:
                return options[raw]
            if allow_all and raw == "3":
                return "all"
            print("输入错误：请输入列表中的编号。")

    def _select_player(self, prompt, exclude_id=None):
        players = self.player_manager.list_players()
        if not players:
            print("当前没有玩家，请先在系统配置中创建玩家。")
            return None
        print("可选玩家:")
        for player in players:
            print(f"  {player.player_id}  {player.name}")
        while True:
            raw = self._input(prompt)
            if raw == "":
                return None
            player = self.player_manager.get_player(raw.upper())
            if player is None:
                print("未找到该玩家ID，请重新输入。")
                continue
            if exclude_id and player.player_id == exclude_id:
                print("两位玩家不能相同，请重新选择。")
                continue
            return player

    def _start_new_battle(self):
        game_type = self._ask_game_type()
        if game_type is None:
            return
        first = self._select_player("请输入第一位玩家ID（回车取消）: ")
        if first is None:
            return
        second = self._select_player("请输入第二位玩家ID（回车取消）: ", exclude_id=first.player_id)
        if second is None:
            return
        game = GAME_CLASSES[game_type](first, second, self.db, self.config)
        game.start_new()
        self._run_game(game)

    def _continue_battle(self):
        unfinished = self.db.list_unfinished_games()
        if not unfinished:
            print("没有未完成的对局。")
            return
        names = self.db.get_player_names()
        print(f"{'No.':>4} {'ID':>5} {'类型':<8} {'玩家1':<10} {'玩家2':<10} {'开始时间':<19} {'手数':>4}")
        for index, record in enumerate(unfinished, start=1):
            print(
                f"{index:>4} {record['battle_id']:>5} {GAME_LABELS.get(record['game_type'], record['game_type']):<8} "
                f"{names.get(record['player1_id'], record['player1_id']):<10} "
                f"{names.get(record['player2_id'], record['player2_id']):<10} "
                f"{format_time(record['start_time']):<19} {record['total_moves']:>4}"
            )
        while True:
            raw = self._input("请输入要继续的编号（回车取消）: ")
            if raw == "":
                return
            if raw.isdigit() and 1 <= int(raw) <= len(unfinished):
                break
            print("输入错误：请输入列表中的编号。")
        record = unfinished[int(raw) - 1]
        first = self.player_manager.get_player(record["player1_id"])
        second = self.player_manager.get_player(record["player2_id"])
        if first is None or second is None:
            print("该对局的玩家已被删除，无法恢复。")
            return
        game = GAME_CLASSES[record["game_type"]](first, second, self.db, self.config)
        try:
            game.resume(record["battle_id"], record["move_sequence"])
        except ValueError as error:
            print(f"对局记录无法恢复：{error}")
            self.db.mark_abandoned(record["battle_id"], int(time.time()))
            return
        self._run_game(game)

    def _run_game(self, game):
        result = game.play()
        if result == RESULT_SUSPENDED:
            print("对局已保存（未完成），可通过 2 Continue Battle 继续。")

    # --------------------------------------------------------------- history
    def _result_text(self, battle, names):
        if battle["status"] == "in_progress":
            return "进行中"
        if battle["status"] == "abandoned":
            return "已放弃"
        winner = battle["winner_id"]
        result = RESULT_LABELS.get(battle["victory_result"], battle["victory_result"] or "-")
        if winner:
            return f"{names.get(winner, winner)} {result}"
        return result

    def _view_history(self):
        battles = self.db.list_battles()
        if not battles:
            print("暂无历史对局记录。")
            return
        names = self.db.get_player_names()
        print(
            f"{'ID':>4} {'类型':<8} {'玩家1':<10} {'玩家2':<10} {'开始时间':<19} "
            f"{'手数':>4} {'结果':<18} {'状态':<8}"
        )
        for battle in battles:
            print(
                f"{battle['battle_id']:>4} {GAME_LABELS.get(battle['game_type'], battle['game_type']):<8} "
                f"{names.get(battle['player1_id'], battle['player1_id']):<10} "
                f"{names.get(battle['player2_id'], battle['player2_id']):<10} "
                f"{format_time(battle['start_time']):<19} {battle['total_moves']:>4} "
                f"{self._result_text(battle, names):<18} "
                f"{STATUS_LABELS.get(battle['status'], battle['status']):<8}"
            )
        raw = self._input("输入对局ID查看详情（回车返回）: ")
        if raw == "":
            return
        if not raw.isdigit():
            print("请输入有效的数字ID。")
            return
        battle = self.db.get_battle(int(raw))
        if battle is None:
            print("未找到该对局。")
            return
        print(f"对局ID: {battle['battle_id']}")
        print(f"游戏类型: {GAME_LABELS.get(battle['game_type'], battle['game_type'])}")
        print(f"玩家: {names.get(battle['player1_id'], battle['player1_id'])} vs "
              f"{names.get(battle['player2_id'], battle['player2_id'])}")
        print(f"开始时间: {format_time(battle['start_time'])}")
        print(f"结束时间: {format_time(battle['end_time'])}")
        print(f"总手数: {battle['total_moves']}")
        print(f"结果: {self._result_text(battle, names)}  认输: {'是' if battle['forfeited'] else '否'}")
        print(f"关键走法: {battle['key_move_sequence'] or '-'}")
        print(f"完整走法: {battle['move_sequence'] or '-'}")
        logs = self.db.list_operation_logs(battle["battle_id"])
        print("操作日志:")
        for log in logs:
            print(f"  [{format_time(log['timestamp'])}] {log['operation_type']}: {log['description']}")
        if not logs:
            print("  (无)")

    # -------------------------------------------------------------- analysis
    def _analysis_center(self):
        while True:
            print("\n---------------- 数据分析中心 ----------------")
            print("  1. 玩家活跃度排行（滑动窗口，默认 7 天）")
            print("  2. 胜率统计")
            print("  3. 开局热力图与高频走法模式")
            print("  4. 导出分析结果为 CSV")
            print("  0. 返回主菜单")
            raw = self._input("请选择: ")
            if raw == "0":
                return
            if raw == "1":
                self._show_ranking()
            elif raw == "2":
                self._show_win_rates()
            elif raw == "3":
                self._show_patterns()
            elif raw == "4":
                self._export_menu()
            else:
                print("输入错误：请输入菜单中的编号。")

    def _show_ranking(self):
        raw = self._input("统计窗口天数（回车默认 7）: ")
        days = 7
        if raw:
            if not raw.isdigit() or int(raw) < 1:
                print("请输入大于 0 的整数天数。")
                return
            days = int(raw)
        ranking = self.analytics.get_activity_ranking(days)
        if not ranking:
            print(f"最近 {days} 天内没有对战记录。")
            return
        print(f"最近 {days} 天对战频率排行:")
        for rank, (name, count) in enumerate(ranking, start=1):
            print(f"  第{rank}名  {name:<12} {count} 场")

    def _ask_optional_game_filter(self):
        choice = self._ask_game_type(allow_all=True)
        if choice is None:
            return False, None
        return True, (None if choice == "all" else choice)

    def _show_win_rates(self):
        ok, game_type = self._ask_optional_game_filter()
        if not ok:
            return
        table = self.analytics.get_player_win_table(game_type)
        if not table:
            print("暂无玩家数据。")
            return
        print(f"{'玩家ID':<8} {'玩家':<12} {'场次':>4} {'胜场':>4} {'胜率':>8}")
        for row in table:
            print(f"{row['player_id']:<8} {row['player_name']:<12} {row['games']:>4} "
                  f"{row['wins']:>4} {row['win_rate'] * 100:>7.2f}%")
        raw = self._input("输入玩家ID查看周期与对手等级统计（回车跳过）: ")
        if not raw:
            return
        player = self.player_manager.get_player(raw.upper())
        if player is None:
            print("未找到该玩家ID。")
            return
        period_choice = self._input("统计周期 1.每周 2.每月（回车默认每周）: ")
        period_type = "monthly" if period_choice == "2" else "weekly"
        if period_type not in PERIOD_TYPES:
            period_type = "weekly"
        print(f"{player.name} 按{'月' if period_type == 'monthly' else '周'}统计:")
        for row in self.analytics.get_win_rate_by_period(player.player_id, game_type, period_type):
            print(f"  {row['period']:<10} 场次 {row['games']:>3}  胜 {row['wins']:>3}  "
                  f"胜率 {row['win_rate'] * 100:6.2f}%")
        print(f"{player.name} 按对手等级统计:")
        levels = {"novice": "新手", "intermediate": "中级", "expert": "高手"}
        for level, stats in self.analytics.get_win_rate_by_opponent_level(player.player_id, game_type).items():
            print(f"  {levels[level]:<4} 场次 {stats['games']:>3}  胜 {stats['wins']:>3}  "
                  f"胜率 {stats['win_rate'] * 100:6.2f}%")

    def _ask_required_game_type(self):
        return self._ask_game_type(allow_all=False)

    def _show_patterns(self):
        game_type = self._ask_required_game_type()
        if game_type is None:
            return
        heatmap = self.analytics.get_opening_heatmap(game_type)
        print(f"{GAME_LABELS[game_type]} 开局热力图（前 10 手落点频次）:")
        print(heatmap["ascii"])
        patterns = self.analytics.mine_sequence_patterns(game_type)
        if not patterns:
            print("没有满足支持度阈值的高频走法序列。")
            return
        print("高频走法序列（前 15 条）:")
        for pattern, support in patterns[:15]:
            print(f"  {pattern:<30} 支持度 {support}")

    def _export_menu(self):
        print("  1. 活跃度排行")
        print("  2. 胜率统计")
        print("  3. 高频走法模式")
        print("  0. 返回")
        raw = self._input("请选择导出内容: ")
        if raw == "0":
            return
        names = {"1": "activity", "2": "winrate", "3": "patterns"}
        if raw not in names:
            print("输入错误：请输入菜单中的编号。")
            return
        kind = names[raw]
        default_path = os.path.join(PROJECT_ROOT, f"analysis_{kind}.csv")
        path = self._input(f"导出文件路径（回车默认 {default_path}）: ") or default_path
        try:
            if kind == "activity":
                self.analytics.export_activity_ranking_csv(path)
            elif kind == "winrate":
                self.analytics.export_win_rates_csv(path)
            else:
                game_type = self._ask_required_game_type()
                if game_type is None:
                    return
                self.analytics.export_sequence_patterns_csv(path, game_type)
        except OSError as error:
            print(f"导出失败：{error}")
            return
        print(f"分析结果已导出到: {path}")

    # ---------------------------------------------------- system configuration
    def _system_config(self):
        while True:
            print("\n---------------- 系统配置 ----------------")
            print("  1. 玩家管理")
            print("  2. 棋盘显示样式")
            print("  3. 清空所有数据（恢复默认状态）")
            print("  0. 返回主菜单")
            raw = self._input("请选择: ")
            if raw == "0":
                return
            if raw == "1":
                self._manage_players()
            elif raw == "2":
                self._set_display_style()
            elif raw == "3":
                self._clear_all_data()
            else:
                print("输入错误：请输入菜单中的编号。")

    def _manage_players(self):
        while True:
            players = self.player_manager.list_players()
            print("当前玩家:")
            if not players:
                print("  (无)")
            for player in players:
                print(f"  {player.player_id}  {player.name}")
            print("  c. 创建玩家    d. 删除玩家    0. 返回")
            raw = self._input("请选择: ").lower()
            if raw == "0":
                return
            if raw == "c":
                name = self._input("请输入玩家名称（1-12 个字符，名称唯一）: ")
                player = self.player_manager.create_player(name)
                if player is None:
                    print("创建失败：名称为空、过长或已存在。")
                else:
                    print(f"创建成功，玩家ID: {player.player_id}")
            elif raw == "d":
                pid = self._input("请输入要删除的玩家ID: ").upper()
                if not pid:
                    continue
                if self.player_manager.delete_player(pid):
                    print("玩家已删除。")
                else:
                    print("未找到该玩家ID。")
            else:
                print("输入错误：请输入菜单中的选项。")

    def _set_display_style(self):
        print(f"当前棋盘显示样式: {STYLE_LABELS.get(self.config.display_style, self.config.display_style)}")
        print("  1. 紧凑模式 (compact)")
        print("  2. 标准模式 (standard)")
        print("  3. 扩展模式 (expanded)")
        raw = self._input("请选择样式（回车取消）: ")
        mapping = {"1": "compact", "2": "standard", "3": "expanded"}
        if raw == "":
            return
        if raw not in mapping or mapping[raw] not in DISPLAY_STYLES:
            print("输入错误：请输入 1-3 之间的数字。")
            return
        self.config.set_display_style(mapping[raw])
        self.config.save()
        print(f"已切换为 {STYLE_LABELS[mapping[raw]]}。")

    def _clear_all_data(self):
        confirm = self._input("此操作将删除所有玩家、对局和日志，输入 YES 确认: ")
        if confirm != "YES":
            print("已取消清空操作。")
            return
        self.db.clear_all()
        self.config.reset_to_defaults()
        self.config.save()
        print("所有数据已清空，系统已恢复默认状态。")
