"""Main menu, system configuration, history and analysis menus."""

import os
import time
from datetime import datetime

from game.gomoku import GomokuGame
from game.xiangqi import XiangqiGame
from utils.config import DISPLAY_STYLES, EXPORT_DIR
from utils.console import (
    print_separator,
    prompt,
    prompt_choice,
    prompt_int,
    prompt_yes_no,
)

GAME_CLASSES = {"gomoku": GomokuGame, "xiangqi": XiangqiGame}
GAME_LABELS = {"gomoku": "五子棋", "xiangqi": "中国象棋"}
STYLE_LABELS = {"compact": "紧凑模式", "standard": "标准模式", "expanded": "扩展模式"}
RESULT_LABELS = {"win": "胜", "draw": "和", "forfeit": "认输"}
STATUS_LABELS = {"in_progress": "进行中", "finished": "已结束", "abandoned": "已放弃"}


def _fmt_time(timestamp):
    if not timestamp:
        return "-"
    return datetime.fromtimestamp(timestamp).strftime("%Y-%m-%d %H:%M")


class Lobby:
    def __init__(self, db_manager, config_manager, player_manager, analytics):
        self.db_manager = db_manager
        self.config = config_manager
        self.player_manager = player_manager
        self.analytics = analytics

    # ---------- entry ----------
    def run(self):
        previous_clean = self.db_manager.get_state("clean_exit")
        self.db_manager.set_state("clean_exit", "0")
        self._check_recovery(previous_clean)
        while True:
            self._print_main_menu()
            try:
                choice = prompt("请选择功能编号: ").lower()
            except (EOFError, KeyboardInterrupt):
                choice = "5"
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
                break
            elif choice == "c":
                self.system_config()
            else:
                print("输入无效，请输入 1-5 之间的数字（或输入 c 进入系统配置）。")

    def _check_recovery(self, previous_clean):
        unfinished = self.db_manager.get_unfinished_game()
        if previous_clean != "1" and unfinished is not None:
            print("检测到上次未正常退出，存在未完成的对局。已缓存的走法已恢复至最近一次保存点，"
                  "请选择“2. 继续对局”恢复。")

    def _print_main_menu(self):
        print_separator("=")
        print("          棋类对战与数据统计系统")
        print_separator("-")
        print("1. 开始新对局")
        print("2. 继续对局")
        print("3. 查看历史数据")
        print("4. 数据分析中心")
        print("5. 退出系统")
        print("c. 系统配置（玩家管理 / 显示样式 / 清空数据）")
        print_separator("-")

    # ---------- battles ----------
    def _select_player(self, title, candidates):
        print(title)
        for index, player in enumerate(candidates, 1):
            print(f"  {index}. {player.name} ({player.player_id})")
        index = prompt_int("请输入玩家编号: ", 1, len(candidates))
        return candidates[index - 1]

    def start_new_battle(self):
        print("请选择棋类： 1. 五子棋  2. 中国象棋  0. 返回")
        choice = prompt_choice("请输入编号: ", ["0", "1", "2"])
        if choice == "0":
            return
        game_type = "gomoku" if choice == "1" else "xiangqi"

        players = self.player_manager.list_players()
        if len(players) < 2:
            print("玩家数量不足两名，请先在“系统配置”中创建玩家。")
            return

        unfinished = self.db_manager.get_unfinished_game()
        if unfinished is not None:
            if not prompt_yes_no("存在未完成的对局，开始新对局将放弃它，是否继续?"):
                return
            self.db_manager.mark_abandoned(unfinished["game_id"])

        player1 = self._select_player("请选择玩家1（五子棋执黑●，象棋执红先手）", players)
        others = [p for p in players if p.player_id != player1.player_id]
        player2 = self._select_player("请选择玩家2", others)

        game = GAME_CLASSES[game_type](player1, player2, self.db_manager, self.config)
        game.run()

    def continue_battle(self):
        record = self.db_manager.get_unfinished_game()
        if record is None:
            print("当前没有未完成的对局。")
            return
        player1 = self.player_manager.get_player(record["player1_id"])
        player2 = self.player_manager.get_player(record["player2_id"])
        if player1 is None or player2 is None:
            print("对局玩家信息已不存在，无法继续该对局。")
            self.db_manager.mark_abandoned(record["game_id"])
            return
        game_class = GAME_CLASSES.get(record["game_type"])
        if game_class is None:
            print("未知的棋类类型，无法继续该对局。")
            return
        game = game_class(player1, player2, self.db_manager, self.config)
        try:
            game.resume_from_record(record)
        except ValueError as exc:
            print(f"对局数据恢复失败：{exc}")
            self.db_manager.mark_abandoned(record["game_id"])
            return
        game.run()

    # ---------- history ----------
    def view_history(self):
        games = self.db_manager.list_games()
        if not games:
            print("暂无历史对局记录。")
            return
        names = {p["player_id"]: p["name"] for p in self.db_manager.get_players()}
        print_separator("-", 90)
        print(f"{'ID':>4}  {'类型':<8}{'玩家1':<10}{'玩家2':<10}{'开始时间':<18}"
              f"{'手数':>5}  {'结果':<8}{'状态':<8}")
        print_separator("-", 90)
        for game in games:
            winner = names.get(game["winner_id"], "") if game["winner_id"] else ""
            result = RESULT_LABELS.get(game["result"], "-") if game["result"] else "-"
            if winner:
                result = f"{winner}{result}"
            print(f"{game['game_id']:>4}  {GAME_LABELS.get(game['game_type'], game['game_type']):<8}"
                  f"{names.get(game['player1_id'], '?'):<10}{names.get(game['player2_id'], '?'):<10}"
                  f"{_fmt_time(game['start_time']):<18}{game['total_moves']:>5}  "
                  f"{result:<8}{STATUS_LABELS.get(game['status'], game['status']):<8}")
        print_separator("-", 90)

        detail = prompt("输入对局ID查看详情（直接回车返回）: ")
        if detail.isdigit():
            self._show_game_detail(int(detail), names)

    def _show_game_detail(self, game_id, names):
        game = self.db_manager.get_game(game_id)
        if game is None:
            print("未找到该对局。")
            return
        print_separator("-")
        print(f"对局ID: {game['game_id']}  类型: {GAME_LABELS.get(game['game_type'], game['game_type'])}")
        print(f"玩家: {names.get(game['player1_id'], '?')} vs {names.get(game['player2_id'], '?')}")
        print(f"开始: {_fmt_time(game['start_time'])}  结束: {_fmt_time(game['end_time'])}")
        print(f"总手数: {game['total_moves']}  状态: {STATUS_LABELS.get(game['status'], game['status'])}")
        print(f"关键走法序列: {game['key_move_sequence'] or '-'}")
        print("操作日志:")
        for log in self.db_manager.get_operation_logs(game_id):
            print(f"  [{_fmt_time(log['timestamp'])}] {log['operation_type']}: {log['description']}")
        print_separator("-")

    # ---------- analysis center ----------
    def analysis_center(self):
        while True:
            print_separator("-")
            print("数据分析中心")
            print("1. 七日活跃度排行")
            print("2. 胜率统计")
            print("3. 开局热力图与高频走法")
            print("4. 导出分析结果为 CSV")
            print("0. 返回主菜单")
            choice = prompt_choice("请选择: ", ["0", "1", "2", "3", "4"])
            if choice == "0":
                return
            if choice == "1":
                self._show_activity()
            elif choice == "2":
                self._show_win_rate()
            elif choice == "3":
                self._show_opening()
            elif choice == "4":
                self._export()

    def _select_game_type_optional(self):
        print("请选择棋类： 1. 五子棋  2. 中国象棋  0. 全部")
        choice = prompt_choice("请输入编号: ", ["0", "1", "2"])
        if choice == "1":
            return "gomoku"
        if choice == "2":
            return "xiangqi"
        return None

    def _show_activity(self):
        ranking = self.analytics.get_activity_ranking(7)
        if not ranking:
            print("近7天内没有对局记录。")
            return
        print("近7天对战频次排行：")
        for rank, (name, count) in enumerate(ranking, 1):
            print(f"  第{rank}名  {name}: {count} 场")

    def _show_win_rate(self):
        players = self.player_manager.list_players()
        if not players:
            print("暂无玩家数据。")
            return
        player = self._select_player("请选择玩家", players)
        game_type = self._select_game_type_optional()
        details = self.analytics.get_win_rate_details(player.player_id, game_type)
        print(f"总场次: {details['total_games']}  胜场: {details['wins']}  "
              f"胜率: {details['win_rate']:.2%}")
        for period in ("weekly", "monthly"):
            label = "按周" if period == "weekly" else "按月"
            data = self.analytics.get_win_rate_by_period(player.player_id, period, game_type)
            print(f"{label}胜率:")
            if not data:
                print("  无数据")
            for key, rate in data.items():
                print(f"  {key}: {rate:.2%}")
        print("按对手等级胜率:")
        by_level = self.analytics.get_win_rate_by_opponent_level(player.player_id, game_type)
        if not by_level:
            print("  无数据")
        for level, rate in by_level.items():
            print(f"  对手等级 {level}: {rate:.2%}")

    def _show_opening(self):
        print("请选择棋类： 1. 五子棋  2. 中国象棋")
        choice = prompt_choice("请输入编号: ", ["1", "2"])
        game_type = "gomoku" if choice == "1" else "xiangqi"
        print(self.analytics.build_opening_heatmap(game_type))
        patterns = self.analytics.get_opening_patterns(game_type)
        print("高频开局走法模式（支持度>=20%）:")
        if not patterns:
            print("  暂无满足条件的走法模式。")
        for pattern in patterns:
            print(f"  {pattern.sequence}  频次={pattern.frequency}  支持度={pattern.support:.2%}")

    def _export(self):
        os.makedirs(EXPORT_DIR, exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        win_path = os.path.join(EXPORT_DIR, f"win_rate_{stamp}.csv")
        info = self.analytics.export_win_rate_csv(win_path)
        print(f"胜率统计已导出: {info.filePath}")
        for game_type in GAME_CLASSES:
            path = os.path.join(EXPORT_DIR, f"opening_patterns_{game_type}_{stamp}.csv")
            info = self.analytics.export_pattern_csv(path, game_type)
            print(f"开局走法模式已导出: {info.filePath}")

    # ---------- system configuration ----------
    def system_config(self):
        while True:
            print_separator("-")
            print("系统配置")
            print("1. 玩家管理")
            print(f"2. 切换棋盘显示样式（当前：{STYLE_LABELS.get(self.config.get_display_style())}）")
            print("3. 清空全部系统数据")
            print("0. 返回主菜单")
            choice = prompt_choice("请选择: ", ["0", "1", "2", "3"])
            if choice == "0":
                return
            if choice == "1":
                self._manage_players()
            elif choice == "2":
                self._switch_display_style()
            elif choice == "3":
                self._clear_all_data()

    def _manage_players(self):
        while True:
            print("玩家管理： 1. 列出玩家  2. 创建玩家  3. 删除玩家  0. 返回")
            choice = prompt_choice("请选择: ", ["0", "1", "2", "3"])
            if choice == "0":
                return
            if choice == "1":
                players = self.player_manager.list_players()
                if not players:
                    print("暂无玩家。")
                for player in players:
                    print(f"  {player.player_id}  {player.name}  等级 {player.level}")
            elif choice == "2":
                name = prompt("请输入玩家名称（1-20字符，不可重复）: ")
                player = self.player_manager.create_player(name)
                if player is None:
                    print("创建失败：玩家数量已达上限（10人）、名称为空/过长，或名称已存在。")
                else:
                    print(f"创建成功，玩家ID: {player.player_id}")
            elif choice == "3":
                players = self.player_manager.list_players()
                if not players:
                    print("暂无玩家可删除。")
                    continue
                target = self._select_player("请选择要删除的玩家（历史对局记录将保留）", players)
                if prompt_yes_no(f"确认删除玩家 {target.name}?"):
                    if self.player_manager.delete_player(target.player_id):
                        print("删除成功。")
                    else:
                        print("删除失败。")

    def _switch_display_style(self):
        print("请选择棋盘显示样式： 1. 紧凑模式  2. 标准模式  3. 扩展模式  0. 返回")
        choice = prompt_choice("请输入编号: ", ["0", "1", "2", "3"])
        if choice == "0":
            return
        style = list(DISPLAY_STYLES)[int(choice) - 1]
        if self.config.set_display_style(style):
            print(f"已切换为{STYLE_LABELS[style]}。")
        else:
            print("保存显示样式失败。")

    def _clear_all_data(self):
        if not prompt_yes_no("警告：将清空所有对局、玩家、日志数据并恢复默认配置，且不可恢复。是否继续?"):
            return
        confirm = prompt("请输入 CONFIRM 以确认清空: ")
        if confirm != "CONFIRM":
            print("确认文本不匹配，已取消清空。")
            return
        self.db_manager.clear_all_data()
        self.config.reset_to_defaults()
        print("系统数据已清空，配置已恢复默认。")

    # ---------- exit ----------
    def exit_system(self):
        unfinished = self.db_manager.get_unfinished_game()
        self.db_manager.set_state("last_exit_time", str(time.time()))
        self.db_manager.set_state("has_unfinished_battle", "1" if unfinished else "0")
        self.db_manager.set_state("clean_exit", "1")
        print("已退出系统，感谢使用！")
