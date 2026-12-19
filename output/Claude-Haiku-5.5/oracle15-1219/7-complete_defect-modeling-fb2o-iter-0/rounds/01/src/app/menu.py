"""Command line application: main menu, battle entry, history and analysis center."""

import os
from datetime import datetime

from data.analytics import AnalyticsCenter
from data.database import DatabaseManager
from game.gomoku import GomokuGame
from game.player import Player, PlayerManager
from game.xiangqi import XiangqiGame
from utils.config import DEFAULT_DATA_DIR, DISPLAY_STYLES, ConfigManager

GAME_CLASSES = {"gomoku": GomokuGame, "xiangqi": XiangqiGame}
GAME_NAMES = {"gomoku": "五子棋", "xiangqi": "中国象棋"}
STYLE_NAMES = {"COMPACT": "紧凑", "STANDARD": "标准", "EXPANDED": "扩展"}

MAIN_MENU = (
    "\n========== 棋类对战与数据统计系统 ==========\n"
    "1. 开始新对局\n"
    "2. 继续对局\n"
    "3. 查看历史数据\n"
    "4. 数据分析中心\n"
    "5. 退出系统\n"
    "============================================"
)


def format_time(timestamp):
    if timestamp is None:
        return "-"
    return datetime.fromtimestamp(timestamp).strftime("%Y-%m-%d %H:%M:%S")


class Application:
    """Top-level controller for the command line interface."""

    def __init__(self, config=None, db_path=None):
        self.config = config or ConfigManager()
        self.db = DatabaseManager(db_path or self.config.db_path)
        self.player_manager = PlayerManager(self.db)
        self.analytics = AnalyticsCenter(self.db)

    @staticmethod
    def _ask(prompt):
        return input(prompt).strip()

    # ----- main loop -----

    def run(self):
        self._check_unfinished()
        while True:
            print(MAIN_MENU)
            choice = self._ask("请输入功能编号 (1-5)：")
            if choice == "1":
                self.start_new_battle()
            elif choice == "2":
                self.continue_battle()
            elif choice == "3":
                self.view_history()
            elif choice == "4":
                self.analysis_center()
            elif choice == "5":
                self.exit_system()
                return
            else:
                print("输入错误：请输入 1-5 之间的数字。")

    def _check_unfinished(self):
        unfinished = self.db.list_unfinished_games()
        if unfinished:
            print("检测到 %d 局未完成的对局，可通过【2. 继续对局】恢复。" % len(unfinished))
        last_id = self.config.last_exit_battle_id
        if last_id:
            print("上次退出时保存的对局编号：#%s" % last_id)

    def exit_system(self):
        self.config.save()
        self.db.close()
        print("感谢使用，再见！")

    def shutdown(self):
        """Persist configuration and close the database (used on abnormal termination)."""
        try:
            self.config.save()
        finally:
            self.db.close()

    # ----- start new battle -----

    def start_new_battle(self):
        while True:
            print(
                "\n---------- 开始新对局 ----------\n"
                "1. 五子棋\n"
                "2. 中国象棋\n"
                "3. 玩家管理\n"
                "4. 显示风格设置\n"
                "5. 清空所有数据\n"
                "0. 返回主菜单"
            )
            choice = self._ask("请输入选项：")
            if choice == "1":
                self._start_game("gomoku")
                return
            if choice == "2":
                self._start_game("xiangqi")
                return
            if choice == "3":
                self.manage_players()
            elif choice == "4":
                self.set_display_style()
            elif choice == "5":
                self.clear_all_data()
            elif choice == "0":
                return
            else:
                print("输入错误：请输入列表中的编号。")

    def _start_game(self, game_type):
        player1 = self._select_player("请选择先手玩家")
        if player1 is None:
            return
        player2 = self._select_player("请选择后手玩家", exclude_id=player1.player_id)
        if player2 is None:
            return
        game = GAME_CLASSES[game_type](player1, player2, self.db, self.config)
        game.play()

    def _select_player(self, title, exclude_id=None):
        while True:
            players = self.player_manager.list_players()
            print("\n%s：" % title)
            for index, player in enumerate(players, start=1):
                print("  %d. %s [%s]" % (index, player.name, player.player_id))
            print("  n. 新建玩家    0. 取消")
            choice = self._ask("请输入编号：").lower()
            if choice == "0":
                return None
            if choice == "n":
                name = self._ask("请输入新玩家名称：")
                selected = self.player_manager.create_player(name)
                if selected is None:
                    print("创建失败：名称为空、超过长度限制或已存在。")
                    continue
                print("已创建玩家：%s" % selected.name)
            elif choice.isdigit() and 1 <= int(choice) <= len(players):
                selected = players[int(choice) - 1]
            else:
                print("输入错误：请输入列表中的编号。")
                continue
            if exclude_id is not None and selected.player_id == exclude_id:
                print("同一玩家不能同时参与对局。")
                continue
            return selected

    # ----- continue battle -----

    def _load_player(self, player_id):
        player = self.player_manager.get_player(player_id)
        return player if player is not None else Player(player_id, "(已删除玩家)")

    def continue_battle(self):
        records = self.db.list_unfinished_games()
        if not records:
            print("没有可恢复的未完成对局。")
            return
        names = self._player_names()
        print("\n未完成的对局：")
        print("%-5s %-8s %-24s %-20s %-6s %-10s" % ("ID", "类型", "对局双方", "开始时间", "步数", "状态"))
        for record in records:
            print("%-5s %-8s %-24s %-20s %-6s %-10s" % (
                record["game_id"],
                GAME_NAMES.get(record["game_type"], record["game_type"]),
                "%s vs %s" % (names.get(record["player1_id"], "?"), names.get(record["player2_id"], "?")),
                format_time(record["start_time"]),
                record["total_moves"],
                record["status"],
            ))
        choice = self._ask("请输入要恢复的对局ID（0 返回）：")
        if choice == "0" or not choice:
            return
        record = next((r for r in records if str(r["game_id"]) == choice), None)
        if record is None:
            print("输入错误：没有该未完成对局。")
            return
        game_class = GAME_CLASSES.get(record["game_type"])
        if game_class is None:
            print("无法识别的游戏类型。")
            return
        game = game_class(
            self._load_player(record["player1_id"]),
            self._load_player(record["player2_id"]),
            self.db,
            self.config,
        )
        tokens = record["move_sequence"].split()
        try:
            game.restore(record["game_id"], tokens, record["start_time"])
        except ValueError as exc:
            print("恢复失败：%s" % exc)
            return
        game.play()

    # ----- history -----

    def _player_names(self):
        return {row["player_id"]: row["name"] for row in self.db.list_players()}

    def _result_text(self, record, names):
        result = record["result"]
        winner = names.get(record["winner_id"], "未知") if record["winner_id"] else None
        if result == "WIN":
            return "%s胜" % winner
        if result == "FORFEIT":
            return "%s胜（对方认输）" % winner
        if result == "DRAW":
            return "和棋"
        return "未完成"

    def view_history(self):
        records = self.db.list_games()
        if not records:
            print("暂无历史对局记录。")
            return
        names = self._player_names()
        print("\n历史对局列表：")
        print("%-5s %-8s %-24s %-20s %-20s %-5s %-16s %-10s" % (
            "ID", "类型", "对局双方", "开始时间", "结束时间", "步数", "结果", "状态"))
        for record in records:
            print("%-5s %-8s %-24s %-20s %-20s %-5s %-16s %-10s" % (
                record["game_id"],
                GAME_NAMES.get(record["game_type"], record["game_type"]),
                "%s vs %s" % (names.get(record["player1_id"], "?"), names.get(record["player2_id"], "?")),
                format_time(record["start_time"]),
                format_time(record["end_time"]),
                record["total_moves"],
                self._result_text(record, names),
                record["status"],
            ))
        choice = self._ask("输入对局ID查看详情（回车返回）：")
        if not choice:
            return
        if not choice.isdigit():
            print("输入错误：对局ID必须为数字。")
            return
        self._show_game_detail(int(choice), names)

    def _show_game_detail(self, game_id, names):
        record = self.db.get_game(game_id)
        if record is None:
            print("未找到该对局。")
            return
        print("\n对局 #%d 详情" % game_id)
        print("类型：%s" % GAME_NAMES.get(record["game_type"], record["game_type"]))
        print("对局双方：%s vs %s" % (names.get(record["player1_id"], "?"), names.get(record["player2_id"], "?")))
        print("结果：%s  状态：%s" % (self._result_text(record, names), record["status"]))
        print("关键走法序列：%s" % (record["move_sequence"] or "(无)"))
        logs = self.db.get_operation_logs(game_id)
        print("操作日志：")
        if not logs:
            print("  (无)")
        for log in logs:
            print("  [%s] %s: %s" % (format_time(log["timestamp"]), log["operation_type"], log["details"]))

    # ----- analysis center -----

    def analysis_center(self):
        while True:
            print(
                "\n---------- 数据分析中心 ----------\n"
                "1. 七日对局频次排行\n"
                "2. 胜率统计\n"
                "3. 开局热力图与高频走法序列\n"
                "4. 导出分析结果 (CSV)\n"
                "0. 返回主菜单"
            )
            choice = self._ask("请输入选项：")
            if choice == "1":
                self._show_frequency()
            elif choice == "2":
                self._show_win_rate()
            elif choice == "3":
                self._show_behavior()
            elif choice == "4":
                self._export_report()
            elif choice == "0":
                return
            else:
                print("输入错误：请输入列表中的编号。")

    def _show_frequency(self):
        ranking = self.analytics.get_activity_ranking(7)
        print("\n七日对局频次排行：")
        if not ranking:
            print("暂无玩家数据。")
            return
        for rank, (name, count) in enumerate(ranking, start=1):
            print("  %2d. %-20s %d 局" % (rank, name, count))

    def _choose_game_scope(self):
        choice = self._ask("对局类型：1. 全部  2. 五子棋  3. 中国象棋  （回车默认全部）：")
        return {"2": "gomoku", "3": "xiangqi"}.get(choice)

    def _show_win_rate(self):
        players = self.player_manager.list_players()
        if not players:
            print("暂无玩家数据。")
            return
        for index, player in enumerate(players, start=1):
            print("  %d. %s" % (index, player.name))
        choice = self._ask("请选择玩家编号：")
        if not (choice.isdigit() and 1 <= int(choice) <= len(players)):
            print("输入错误：请输入列表中的编号。")
            return
        player = players[int(choice) - 1]
        scope = self._choose_game_scope()
        print("\n%s 的胜率统计（%s）" % (player.name, GAME_NAMES.get(scope, "全部")))
        print("  总体胜率：%.2f%%" % (self.analytics.get_win_rate(player.player_id, scope) * 100))
        print("  按周：")
        for label, rate in self.analytics.get_period_win_rates(player.player_id, "WEEKLY", scope).items():
            print("    %s  %.2f%%" % (label, rate * 100))
        print("  按月：")
        for label, rate in self.analytics.get_period_win_rates(player.player_id, "MONTHLY", scope).items():
            print("    %s  %.2f%%" % (label, rate * 100))
        print("  按对手水平：")
        for level, rate in self.analytics.get_win_rate_by_opponent_level(player.player_id, scope).items():
            print("    %s  %.2f%%" % (level, rate * 100))

    def _choose_board_game(self):
        choice = self._ask("请选择游戏类型：1. 五子棋  2. 中国象棋：")
        return {"1": "gomoku", "2": "xiangqi"}.get(choice)

    def _show_behavior(self):
        game_type = self._choose_board_game()
        if game_type is None:
            print("输入错误：请输入 1 或 2。")
            return
        heatmap = self.analytics.build_opening_heatmap(game_type)
        print("\n统计对局数：%d" % heatmap["games"])
        print(heatmap["ascii"])
        patterns = self.analytics.mine_sequence_patterns(game_type)
        print("\n高频走法序列：")
        if not patterns:
            print("  (暂无满足最小支持度的序列)")
        for pattern in patterns[:20]:
            print("  %s  支持度=%d  %s" % (pattern["pattern_id"], pattern["support"], pattern["move_sequence"]))

    def _export_report(self):
        print("报表类型：1. 频次排行  2. 胜率统计  3. 行为序列")
        choice = self._ask("请选择报表类型：")
        report = {"1": "FREQUENCY", "2": "WIN_RATE", "3": "BEHAVIOR"}.get(choice)
        if report is None:
            print("输入错误：请输入 1-3。")
            return
        game_type = "gomoku"
        if report == "BEHAVIOR":
            game_type = self._choose_board_game()
            if game_type is None:
                print("输入错误：请输入 1 或 2。")
                return
        default_path = os.path.join(
            DEFAULT_DATA_DIR, "exports", "%s_%s.csv" % (report.lower(), datetime.now().strftime("%Y%m%d_%H%M%S"))
        )
        path = self._ask("导出路径（回车使用 %s）：" % default_path) or default_path
        try:
            written = self.analytics.export_csv(report, path, game_type)
        except (OSError, ValueError) as exc:
            print("导出失败：%s" % exc)
            return
        print("已导出：%s" % written)

    # ----- system configuration -----

    def manage_players(self):
        while True:
            players = self.player_manager.list_players()
            print("\n玩家列表：")
            if not players:
                print("  (暂无玩家)")
            for index, player in enumerate(players, start=1):
                print("  %d. %s [%s]" % (index, player.name, player.player_id))
            print("1. 新建玩家  2. 删除玩家  0. 返回")
            choice = self._ask("请输入选项：")
            if choice == "1":
                name = self._ask("请输入玩家名称：")
                player = self.player_manager.create_player(name)
                print("已创建玩家：%s" % player.name if player else "创建失败：名称为空、过长或已存在。")
            elif choice == "2":
                index = self._ask("请输入要删除的玩家编号：")
                if not (index.isdigit() and 1 <= int(index) <= len(players)):
                    print("输入错误：请输入列表中的编号。")
                    continue
                target = players[int(index) - 1]
                if self._ask("确认删除玩家 %s？(y/n)：" % target.name).lower() == "y":
                    self.player_manager.delete_player(target.player_id)
                    print("已删除玩家：%s" % target.name)
            elif choice == "0":
                return
            else:
                print("输入错误：请输入列表中的编号。")

    def set_display_style(self):
        print("\n显示风格：1. 紧凑  2. 标准  3. 扩展  0. 返回")
        print("当前风格：%s" % STYLE_NAMES.get(self.config.display_style, self.config.display_style))
        choice = self._ask("请选择：")
        mapping = {"1": "COMPACT", "2": "STANDARD", "3": "EXPANDED"}
        if choice == "0":
            return
        if choice not in mapping:
            print("输入错误：请输入 0-3。")
            return
        self.config.set_display_style(mapping[choice])
        self.config.save()
        print("已切换为%s模式。" % STYLE_NAMES[mapping[choice]])

    def clear_all_data(self):
        confirm = self._ask("此操作将删除所有玩家与对局数据并恢复默认设置，输入 YES 确认：")
        if confirm != "YES":
            print("已取消清空操作。")
            return
        self.db.clear_all_data()
        self.config.reset()
        self.config.save()
        print("系统数据已清空，配置已恢复默认。")
