"""Command line menus: main lobby, battle selection, history, analysis and system configuration."""

import os
import time

from data.analytics import AnalyticsCenter
from game.gomoku import GomokuGame
from game.player import PlayerManager
from game.xiangqi import XiangqiGame
from utils.config import DATA_DIR, DISPLAY_STYLES

MAIN_MENU_ITEMS = (
    "开始新对局",
    "继续对局",
    "查看历史数据",
    "数据分析中心",
    "退出系统",
)
GAME_TYPE_LABELS = {"gomoku": "五子棋", "xiangqi": "中国象棋"}
STATUS_LABELS = {"in_progress": "进行中", "finished": "已结束", "abandoned": "已放弃"}
STYLE_LABELS = {"compact": "紧凑", "standard": "标准", "expanded": "扩展"}


def _format_ts(timestamp):
    if timestamp is None or timestamp == "":
        return "-"
    try:
        return time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(float(timestamp)))
    except (TypeError, ValueError, OSError):
        return "-"


class MainMenu:
    def __init__(self, db_manager, config_manager, input_func=input, output_func=print, export_dir=None):
        self.db = db_manager
        self.config = config_manager
        self.input = input_func
        self.output = output_func
        self.players = PlayerManager(db_manager, config_manager.max_player_profiles)
        self.analytics = AnalyticsCenter(db_manager)
        self.export_dir = export_dir or os.path.join(DATA_DIR, "exports")

    # ------------------------------------------------------------------
    # input helpers
    # ------------------------------------------------------------------
    def _say(self, text=""):
        self.output(text)

    def _ask(self, prompt):
        return (self.input(prompt) or "").strip()

    def _ask_int(self, prompt, minimum, maximum):
        while True:
            raw = self._ask(prompt)
            if raw.isdigit() and minimum <= int(raw) <= maximum:
                return int(raw)
            self._say(f"输入无效，请输入 {minimum}-{maximum} 之间的数字。")

    # ------------------------------------------------------------------
    # lobby
    # ------------------------------------------------------------------
    def run(self):
        self._startup_notice()
        try:
            while True:
                self._print_main_menu()
                raw = self._ask("请选择功能编号 (1-5，输入 c 进入系统配置): ")
                if raw.lower() == "c":
                    self.system_config()
                    continue
                if not raw.isdigit() or not 1 <= int(raw) <= len(MAIN_MENU_ITEMS):
                    self._say("输入无效，请输入 1-5 之间的数字。")
                    continue
                choice = int(raw)
                if choice == 1:
                    self.start_new_battle()
                elif choice == 2:
                    self.continue_battle()
                elif choice == 3:
                    self.view_history()
                elif choice == 4:
                    self.analysis_center()
                else:
                    self._shutdown()
                    return
        except (EOFError, KeyboardInterrupt):
            self._say("")
            self._shutdown()

    def _print_main_menu(self):
        self._say("")
        self._say("========== 棋类对战与数据统计系统 ==========")
        for index, label in enumerate(MAIN_MENU_ITEMS, start=1):
            self._say(f"  {index}. {label}")
        self._say("=============================================")

    def _startup_notice(self):
        last_exit = self.db.get_state("last_exit_time")
        if last_exit:
            try:
                self._say(f"上次退出时间: {_format_ts(float(last_exit))}")
            except ValueError:
                pass
        unfinished = self.db.get_unfinished_battle()
        if unfinished:
            label = GAME_TYPE_LABELS.get(unfinished["game_type"], unfinished["game_type"])
            self._say(
                f"检测到未完成的对局 #{unfinished['battle_id']}（{label}，"
                f"已记录 {unfinished['total_moves']} 手）。选择 2 可继续对局，"
                "数据已恢复至最近一次缓存刷新（每 5 手）。"
            )

    def _shutdown(self):
        self.db.set_state("last_exit_time", str(time.time()))
        self.db.set_state(
            "has_unfinished_battle",
            "1" if self.db.get_unfinished_battle() is not None else "0",
        )
        self._say("感谢使用，再见！")

    # ------------------------------------------------------------------
    # player selection
    # ------------------------------------------------------------------
    def _select_player(self, title, exclude=None):
        while True:
            players = self.players.list_players()
            if not players:
                self._say("当前没有玩家，请先在系统配置中创建玩家。")
                return None
            self._say(title)
            for index, player in enumerate(players, start=1):
                self._say(f"  {index}. {player.name} ({player.player_id})")
            self._say("  0. 取消")
            choice = self._ask_int("请输入玩家编号: ", 0, len(players))
            if choice == 0:
                return None
            player = players[choice - 1]
            if exclude is not None and player == exclude:
                self._say("两名选手不能是同一人，请重新选择。")
                continue
            return player

    # ------------------------------------------------------------------
    # battles
    # ------------------------------------------------------------------
    def _create_game(self, game_type, player1, player2):
        if game_type == "gomoku":
            return GomokuGame(player1, player2, self.db, self.config)
        if game_type == "xiangqi":
            return XiangqiGame(player1, player2, self.db, self.config)
        raise ValueError(f"unsupported game type: {game_type}")

    def _play(self, game):
        result = game.run(self.input, self._say)
        self.db.set_state(
            "has_unfinished_battle", "0" if result == "finished" else "1"
        )
        if result == "suspended":
            self._say("对局已暂存，可通过“继续对局”恢复。")

    def start_new_battle(self):
        if self.db.count_players() < 2:
            self._say("至少需要两名玩家才能开始对局，请先通过 c 进入系统配置创建玩家。")
            return
        self._say("请选择棋类：")
        self._say("  1. 五子棋")
        self._say("  2. 中国象棋")
        self._say("  0. 返回")
        choice = self._ask_int("请输入编号: ", 0, 2)
        if choice == 0:
            return
        player1 = self._select_player("选择先手玩家（五子棋为黑方，象棋为红方）")
        if player1 is None:
            return
        player2 = self._select_player("选择后手玩家", exclude=player1)
        if player2 is None:
            return
        abandoned = self.db.abandon_unfinished_battles()
        if abandoned:
            self._say(f"已放弃 {abandoned} 个未完成的旧对局。")
        game_type = "gomoku" if choice == 1 else "xiangqi"
        self._play(self._create_game(game_type, player1, player2))

    def continue_battle(self):
        record = self.db.get_unfinished_battle()
        if record is None:
            self._say("没有可以继续的未完成对局。")
            return
        player1 = self.players.get_player(record["player1_id"])
        player2 = self.players.get_player(record["player2_id"])
        if player1 is None or player2 is None:
            self._say("该对局的玩家已被删除，无法恢复。")
            self.db.abandon_battle(record["battle_id"])
            return
        game = self._create_game(record["game_type"], player1, player2)
        try:
            game.restore(record)
        except ValueError as exc:
            self._say(f"数据恢复失败: {exc}")
            self.db.abandon_battle(record["battle_id"])
            return
        self._say(f"已恢复对局 #{record['battle_id']}，共 {len(game.move_tokens)} 手。")
        self._play(game)

    # ------------------------------------------------------------------
    # history
    # ------------------------------------------------------------------
    def view_history(self):
        battles = self.db.get_battles()
        if not battles:
            self._say("暂无历史对局记录。")
            return
        names = self.db.player_name_map()

        def _name(player_id):
            if player_id is None:
                return "-"
            return names.get(player_id, player_id)

        self._say(
            f"{'ID':>4}  {'类型':<8} {'先手':<10} {'后手':<10} {'开始时间':<19} "
            f"{'手数':>4}  {'胜者':<10} {'结果':<8} {'状态':<6} 关键走法"
        )
        for battle in battles:
            sequence = battle["key_move_sequence"] or ""
            if len(sequence) > 30:
                sequence = sequence[:27] + "..."
            self._say(
                f"{battle['battle_id']:>4}  "
                f"{GAME_TYPE_LABELS.get(battle['game_type'], battle['game_type']):<8} "
                f"{_name(battle['player1_id']):<10} {_name(battle['player2_id']):<10} "
                f"{_format_ts(battle['start_time']):<19} {battle['total_moves']:>4}  "
                f"{_name(battle['winner_id']):<10} {(battle['result'] or '-'):<8} "
                f"{STATUS_LABELS.get(battle['status'], battle['status']):<6} {sequence}"
            )
        raw = self._ask("输入对局ID查看操作日志，直接回车返回: ")
        if raw.isdigit():
            logs = self.db.get_operation_logs(int(raw))
            if not logs:
                self._say("该对局没有操作日志。")
            for log in logs:
                self._say(f"[{_format_ts(log['timestamp'])}] {log['operation_type']}: {log['details'] or ''}")

    # ------------------------------------------------------------------
    # analysis center
    # ------------------------------------------------------------------
    def analysis_center(self):
        while True:
            self._say("")
            self._say("---------- 数据分析中心 ----------")
            self._say("  1. 7 日对局活跃度排行")
            self._say("  2. 玩家胜率统计")
            self._say("  3. 开局热力图与高频走法")
            self._say("  4. 导出分析结果 (CSV)")
            self._say("  0. 返回")
            choice = self._ask_int("请输入编号: ", 0, 4)
            if choice == 0:
                return
            if choice == 1:
                self._activity_report()
            elif choice == 2:
                self._win_rate_report()
            elif choice == 3:
                self._opening_report()
            else:
                self._export_report()

    def _activity_report(self):
        ranking = self.analytics.get_activity_ranking(7)
        if not ranking:
            self._say("暂无玩家数据。")
            return
        self._say("7 日对局频率排行（滑动窗口）:")
        self._say(f"{'排名':>4}  {'玩家':<20} {'对局数':>6}")
        for rank, (name, count) in enumerate(ranking, start=1):
            self._say(f"{rank:>4}  {name:<20} {count:>6}")

    def _game_type_choice(self):
        self._say("请选择棋类: 1. 五子棋  2. 中国象棋  0. 全部")
        choice = self._ask_int("请输入编号: ", 0, 2)
        if choice == 0:
            return None
        return "gomoku" if choice == 1 else "xiangqi"

    def _win_rate_report(self):
        player = self._select_player("选择要统计的玩家")
        if player is None:
            return
        game_type = self._game_type_choice()
        label = GAME_TYPE_LABELS.get(game_type, "全部")
        self._say(f"玩家 {player.name} 的胜率（{label}）:")
        self._say(f"  总体胜率: {self.analytics.get_win_rate(player.player_id, game_type):.2%}")
        weekly = self.analytics.get_win_rate_by_period(player.player_id, "weekly", game_type)
        monthly = self.analytics.get_win_rate_by_period(player.player_id, "monthly", game_type)
        self._say("  周胜率:")
        for key, rate in weekly.items():
            self._say(f"    {key}: {rate:.2%}")
        if not weekly:
            self._say("    暂无数据")
        self._say("  月胜率:")
        for key, rate in monthly.items():
            self._say(f"    {key}: {rate:.2%}")
        if not monthly:
            self._say("    暂无数据")
        levels = {"strong": "强", "medium": "中", "weak": "弱"}
        self._say("  按对手水平:")
        by_level = self.analytics.get_win_rate_by_opponent_level(player.player_id, game_type)
        for key in ("strong", "medium", "weak"):
            if key in by_level:
                self._say(f"    {levels[key]}: {by_level[key]:.2%}")
        if not by_level:
            self._say("    暂无数据")

    def _opening_report(self):
        self._say("请选择棋类: 1. 五子棋  2. 中国象棋")
        choice = self._ask_int("请输入编号: ", 1, 2)
        game_type = "gomoku" if choice == 1 else "xiangqi"
        report = self.analytics.get_opening_heatmap(game_type)
        self._say(report["ascii"])
        self._say("高频开局走法（前 6 手，支持度 >= 2）:")
        if not report["patterns"]:
            self._say("  暂无满足支持度的走法序列。")
        for pattern, support in report["patterns"][:10]:
            self._say(f"  {pattern}  (support={support})")

    def _export_report(self):
        self._say("请选择导出内容: 1. 活跃度排行  2. 胜率统计  0. 返回")
        choice = self._ask_int("请输入编号: ", 0, 2)
        if choice == 0:
            return
        os.makedirs(self.export_dir, exist_ok=True)
        stamp = time.strftime("%Y%m%d_%H%M%S")
        if choice == 1:
            path = os.path.join(self.export_dir, f"activity_{stamp}.csv")
            self.analytics.export_activity_csv(path, 7)
        else:
            path = os.path.join(self.export_dir, f"win_rate_{stamp}.csv")
            self.analytics.export_win_rate_csv(path)
        self._say(f"分析结果已导出: {path}")

    # ------------------------------------------------------------------
    # system configuration
    # ------------------------------------------------------------------
    def system_config(self):
        while True:
            self._say("")
            self._say("---------- 系统配置 ----------")
            self._say("  1. 玩家管理")
            self._say(f"  2. 棋盘显示样式（当前: {STYLE_LABELS.get(self.config.display_style, '')}）")
            self._say("  3. 清空全部数据")
            self._say("  0. 返回主菜单")
            choice = self._ask_int("请输入编号: ", 0, 3)
            if choice == 0:
                return
            if choice == 1:
                self._manage_players()
            elif choice == 2:
                self._change_display_style()
            else:
                self._clear_all_data()

    def _manage_players(self):
        while True:
            self._say("")
            self._say("---------- 玩家管理 ----------")
            self._say("  1. 查看玩家")
            self._say("  2. 创建玩家")
            self._say("  3. 删除玩家")
            self._say("  0. 返回")
            choice = self._ask_int("请输入编号: ", 0, 3)
            if choice == 0:
                return
            if choice == 1:
                players = self.players.list_players()
                if not players:
                    self._say("暂无玩家。")
                for player in players:
                    self._say(f"  {player.player_id}  {player.name}")
            elif choice == 2:
                name = self._ask("请输入玩家名称（1-20 个字符）: ")
                player = self.players.create_player(name)
                if player is None:
                    self._say("创建失败：名称为空、重复、过长，或已达到 10 个玩家上限。")
                else:
                    self._say(f"玩家创建成功: {player.name} ({player.player_id})")
            else:
                player = self._select_player("选择要删除的玩家")
                if player is None:
                    continue
                if self.players.delete_player(player.player_id):
                    self._say(f"已删除玩家 {player.name}。")
                else:
                    self._say("删除失败。")

    def _change_display_style(self):
        self._say("请选择棋盘显示样式: 1. 紧凑  2. 标准  3. 扩展  0. 返回")
        choice = self._ask_int("请输入编号: ", 0, 3)
        if choice == 0:
            return
        style = DISPLAY_STYLES[choice - 1]
        self.config.set_display_style(style)
        self._say(f"已切换为{STYLE_LABELS[style]}显示模式。")

    def _clear_all_data(self):
        answer = self._ask("此操作将删除全部玩家与对局数据并恢复默认设置，输入 YES 确认: ")
        if answer != "YES":
            self._say("已取消清空操作。")
            return
        self.db.clear_all()
        self.config.reset_to_defaults()
        self._say("全部数据已清空，系统已恢复默认状态。")
