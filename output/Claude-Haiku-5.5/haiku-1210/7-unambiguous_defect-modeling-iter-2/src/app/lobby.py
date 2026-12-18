"""Command line lobby: main menu, battle flows, system configuration and the data centre."""

import time

from game.gomoku import GomokuGame
from game.xiangqi import XiangqiGame
from utils.config import VALID_BOARD_STYLES

GAME_BY_OPTION = {"1": "gomoku", "2": "xiangqi"}
GAME_INFO = {
    "gomoku": ("五子棋", GomokuGame),
    "xiangqi": ("中国象棋", XiangqiGame),
}
STYLE_BY_OPTION = {"1": "compact", "2": "standard", "3": "expanded"}
STYLE_NAMES = {"compact": "紧凑", "standard": "标准", "expanded": "扩展"}


def format_time(timestamp):
    if timestamp is None:
        return "-"
    return time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(timestamp))


class Lobby:
    def __init__(self, db_manager, config_manager, player_manager, analytics,
                 input_func=input, output_func=print, export_dir="exports"):
        self.db = db_manager
        self.config = config_manager
        self.player_manager = player_manager
        self.analytics = analytics
        self.input_func = input_func
        self.output_func = output_func
        self.export_dir = export_dir

    # ----- basic IO -----
    def say(self, text=""):
        self.output_func(text)

    def ask(self, prompt):
        return (self.input_func(prompt) or "").strip()

    def ask_choice(self, prompt, valid):
        while True:
            raw = self.ask(prompt)
            if raw in valid:
                return raw
            self.say("输入无效，请输入有效的选项编号。")

    # ----- main loop -----
    def run(self):
        self._show_recovery_notice()
        try:
            while True:
                self._print_main_menu()
                choice = self.ask_choice("请选择功能 [1-5]: ", ("1", "2", "3", "4", "5"))
                if choice == "1":
                    self.start_new_battle_menu()
                elif choice == "2":
                    self.continue_battle()
                elif choice == "3":
                    self.view_history()
                elif choice == "4":
                    self.analysis_center()
                elif choice == "5":
                    self.exit_system()
                    break
        except (EOFError, KeyboardInterrupt):
            self.say("\n检测到异常退出，正在保存状态...")
            self._save_state()

    def _print_main_menu(self):
        self.say("")
        self.say("========== 棋类对战与数据统计系统 ==========")
        self.say("1. 开始新对局")
        self.say("2. 继续对局")
        self.say("3. 查看历史数据")
        self.say("4. 数据分析中心")
        self.say("5. 退出系统")

    def _show_recovery_notice(self):
        state = self.db.get_system_state()
        unfinished = self.db.list_unfinished_battles()
        if state["hasUnfinishedBattle"] and unfinished:
            self.say(f"检测到上次未完成的对局（共 {len(unfinished)} 局），可通过“继续对局”恢复。")

    def _save_state(self):
        unfinished = self.db.list_unfinished_battles()
        self.db.set_system_state(bool(unfinished), unfinished[-1]["battle_id"] if unfinished else None)

    def exit_system(self):
        self._save_state()
        self.say("系统已退出，未完成的对局已记录。")

    # ----- start new battle -----
    def start_new_battle_menu(self):
        while True:
            self.say("")
            self.say("--- 开始新对局 ---")
            self.say("1. 对弈（五子棋 / 中国象棋）")
            self.say("2. 系统配置（玩家管理 / 显示风格 / 清空数据）")
            self.say("0. 返回主菜单")
            choice = self.ask_choice("请选择 [0-2]: ", ("0", "1", "2"))
            if choice == "0":
                return
            if choice == "1":
                self.start_battle()
            else:
                self.system_config_menu()

    def start_battle(self):
        self.say("请选择对局类型：1. 五子棋  2. 中国象棋  0. 返回")
        choice = self.ask_choice("请选择 [0-2]: ", ("0", "1", "2"))
        if choice == "0":
            return
        game_type = GAME_BY_OPTION[choice]
        label, game_cls = GAME_INFO[game_type]
        players = self.player_manager.list_players()
        if len(players) < 2:
            self.say("至少需要两名玩家，请先在“系统配置 -> 玩家管理”中创建玩家档案。")
            return
        self._print_players(players)
        player1 = self._choose_player("请输入玩家1的ID（直接回车取消）: ")
        if player1 is None:
            return
        player2 = self._choose_player("请输入玩家2的ID（直接回车取消）: ", exclude=player1.player_id)
        if player2 is None:
            return
        game = game_cls(player1, player2, self.db, self.config)
        self.say(f"开始{label}对局：{player1.name} vs {player2.name}")
        result = game.play(self.input_func, self.output_func)
        self._after_play(result)

    def _choose_player(self, prompt, exclude=None):
        while True:
            pid = self.ask(prompt)
            if not pid:
                return None
            if exclude is not None and pid == exclude:
                self.say("两名玩家不能相同，请重新选择。")
                continue
            player = self.player_manager.get_player(pid)
            if player is None:
                self.say("玩家ID不存在，请重新输入。")
                continue
            return player

    def _after_play(self, result):
        if result == "suspended":
            self.say("对局已保存为未完成状态，可通过“继续对局”恢复。")
        else:
            self.say("对局已结束，数据已记录。")

    # ----- continue battle -----
    def continue_battle(self):
        rows = self.db.list_unfinished_battles()
        if not rows:
            self.say("当前没有未完成的对局。")
            return
        self.say("未完成的对局：")
        for index, row in enumerate(rows, 1):
            label = GAME_INFO.get(row["game_type"], (row["game_type"], None))[0]
            p1 = self.player_manager.get_player(row["player1_id"])
            p2 = self.player_manager.get_player(row["player2_id"])
            names = f"{p1.name if p1 else row['player1_id']} vs {p2.name if p2 else row['player2_id']}"
            self.say(f"{index}. 编号 {row['battle_id']} | {label} | {names} | 已走 {row['total_moves']} 手 "
                     f"| 开始于 {format_time(row['start_time'])}")
        self.say("0. 返回")
        valid = tuple(str(i) for i in range(0, len(rows) + 1))
        choice = self.ask_choice(f"请选择对局 [0-{len(rows)}]: ", valid)
        if choice == "0":
            return
        row = rows[int(choice) - 1]
        p1 = self.player_manager.get_player(row["player1_id"])
        p2 = self.player_manager.get_player(row["player2_id"])
        if p1 is None or p2 is None:
            self.say("对局所涉及的玩家档案已丢失，无法恢复该对局。")
            return
        game_info = GAME_INFO.get(row["game_type"])
        if game_info is None:
            self.say("未知的对局类型，无法恢复。")
            return
        game = game_info[1](p1, p2, self.db, self.config)
        tokens = row["key_move_sequence"].split()
        try:
            game.restore(row["battle_id"], row["start_time"], tokens)
        except ValueError as exc:
            self.say(f"恢复失败：{exc}")
            return
        self.say(f"已恢复对局 {row['battle_id']}，共 {len(tokens)} 手。")
        result = game.play(self.input_func, self.output_func)
        self._after_play(result)

    # ----- history -----
    def view_history(self):
        battles = self.db.list_battles()
        if not battles:
            self.say("暂无历史对局记录。")
            return
        names = {p.player_id: p.name for p in self.player_manager.list_players()}

        def name_of(pid):
            return names.get(pid, f"{pid}(已删除)") if pid else "-"

        self.say(f"共 {len(battles)} 条对局记录：")
        for b in battles:
            label = GAME_INFO.get(b["game_type"], (b["game_type"], None))[0]
            self.say("-" * 60)
            self.say(f"对局编号: {b['battle_id']}")
            self.say(f"对局类型: {label} ({b['game_type']})")
            self.say(f"玩家1: {name_of(b['player1_id'])} [{b['player1_id']}]")
            self.say(f"玩家2: {name_of(b['player2_id'])} [{b['player2_id']}]")
            self.say(f"开始时间: {format_time(b['start_time'])}")
            self.say(f"结束时间: {format_time(b['end_time'])}")
            self.say(f"总步数: {b['total_moves']}")
            self.say(f"胜者: {name_of(b['winner_id'])}")
            self.say(f"结果: {b['result'] or '-'}")
            self.say(f"状态: {b['status']}")
            self.say(f"棋盘风格: {b['board_style']}")
            self.say(f"关键走法序列: {b['key_move_sequence'] or '-'}")
        self.say("-" * 60)

    # ----- analysis centre -----
    def analysis_center(self):
        while True:
            self.say("")
            self.say("--- 数据分析中心 ---")
            self.say("1. 7日对局活跃度排名")
            self.say("2. 胜率统计")
            self.say("3. 高频走法与开局热力图")
            self.say("4. 导出分析结果为CSV")
            self.say("0. 返回主菜单")
            choice = self.ask_choice("请选择 [0-4]: ", ("0", "1", "2", "3", "4"))
            if choice == "0":
                return
            if choice == "1":
                self._show_activity_ranking()
            elif choice == "2":
                self._show_win_rates()
            elif choice == "3":
                self._show_sequences_and_heatmap()
            else:
                self._export_csv()

    def _show_activity_ranking(self):
        ranking = self.analytics.get_activity_ranking(7)
        if not ranking:
            self.say("最近7天没有对局记录。")
            return
        self.say("排名 | 玩家 | 对局数（最近7天）")
        for index, (name, count) in enumerate(ranking, 1):
            self.say(f"{index:>4} | {name} | {count}")

    def _choose_game_type(self):
        self.say("对局类型：1. 全部  2. 五子棋  3. 中国象棋  0. 返回")
        choice = self.ask_choice("请选择 [0-3]: ", ("0", "1", "2", "3"))
        if choice == "0":
            return "cancel"
        return {"1": None, "2": "gomoku", "3": "xiangqi"}[choice]

    def _show_win_rates(self):
        game_type = self._choose_game_type()
        if game_type == "cancel":
            return
        pid = self.ask("请输入玩家ID: ")
        player = self.player_manager.get_player(pid)
        if player is None:
            self.say("玩家ID不存在。")
            return
        overall = self.analytics.get_win_rate(pid, game_type)
        self.say(f"{player.name} 总胜率: {overall:.2%}")
        for period in ("weekly", "monthly"):
            stats = self.analytics.get_win_rate_by_period(pid, period, game_type)
            self.say(f"按{'周' if period == 'weekly' else '月'}统计:")
            if not stats:
                self.say("  暂无数据")
            for item in stats:
                self.say(f"  {item['periodStart']}: 对局 {item['totalGames']}, 胜率 {item['winRate']:.2%}")
        levels = self.analytics.get_win_rate_by_opponent_level(pid, game_type)
        level_names = {"novice": "新手", "intermediate": "中级", "advanced": "高手"}
        self.say("按对手水平统计:")
        if not levels:
            self.say("  暂无数据")
        for level, data in levels.items():
            self.say(f"  {level_names.get(level, level)}: 对局 {data['totalGames']}, 胜率 {data['winRate']:.2%}")

    def _show_sequences_and_heatmap(self):
        game_type = self._choose_game_type()
        if game_type == "cancel" or game_type is None:
            if game_type is None:
                self.say("请选择具体的对局类型（五子棋或中国象棋）。")
            return
        patterns = self.analytics.mine_sequence_patterns(game_type)
        self.say("高频开局走法序列（Top 10）:")
        if not patterns:
            self.say("  暂无足够数据。")
        for item in patterns[:10]:
            self.say(f"  {item['sequence']} | 长度 {item['length']} | 支持度 {item['support']}")
        heatmap = self.analytics.generate_opening_heatmap(game_type)
        self.say("开局热力图:")
        self.say(heatmap["gridData"])

    def _export_csv(self):
        default_path = f"{self.export_dir}/analysis.csv"
        path = self.ask(f"请输入导出路径（默认 {default_path}）: ") or default_path
        try:
            result = self.analytics.export_analysis_csv(path)
        except OSError as exc:
            self.say(f"导出失败：{exc}")
            return
        self.say(f"导出成功：{result['filePath']}")

    # ----- system configuration -----
    def system_config_menu(self):
        while True:
            self.say("")
            self.say("--- 系统配置 ---")
            self.say(f"当前棋盘显示风格: {STYLE_NAMES.get(self.config.get_board_style(), '标准')}")
            self.say("1. 切换棋盘显示风格")
            self.say("2. 玩家管理")
            self.say("3. 清空所有数据")
            self.say("0. 返回")
            choice = self.ask_choice("请选择 [0-3]: ", ("0", "1", "2", "3"))
            if choice == "0":
                return
            if choice == "1":
                self._switch_style()
            elif choice == "2":
                self.player_management_menu()
            else:
                self._clear_all_data()

    def _switch_style(self):
        self.say("1. 紧凑(compact)  2. 标准(standard)  3. 扩展(expanded)  0. 返回")
        choice = self.ask_choice("请选择 [0-3]: ", ("0", "1", "2", "3"))
        if choice == "0":
            return
        style = STYLE_BY_OPTION[choice]
        if self.config.set_board_style(style):
            self.say(f"棋盘显示风格已切换为：{STYLE_NAMES[style]}")

    def _clear_all_data(self):
        self.say("警告：此操作将删除所有玩家、对局与日志数据，并恢复默认配置。")
        if self.ask("请输入 YES 确认清空: ") != "YES":
            self.say("已取消清空操作。")
            return
        self.db.clear_all_data()
        self.config.reset_to_defaults()
        self.say("所有数据已清空，系统已恢复默认状态。")

    def player_management_menu(self):
        while True:
            players = self.player_manager.list_players()
            self.say("")
            self.say("--- 玩家管理 ---")
            self._print_players(players)
            self.say("1. 创建玩家")
            self.say("2. 删除玩家")
            self.say("0. 返回")
            choice = self.ask_choice("请选择 [0-2]: ", ("0", "1", "2"))
            if choice == "0":
                return
            if choice == "1":
                name = self.ask("请输入玩家名称: ")
                player = self.player_manager.create_player(name)
                if player is None:
                    self.say(self.player_manager.last_error)
                else:
                    self.say(f"创建成功，玩家ID: {player.player_id}，名称: {player.name}")
            else:
                pid = self.ask("请输入要删除的玩家ID: ")
                if self.player_manager.delete_player(pid):
                    self.say("玩家已删除。")
                else:
                    self.say(self.player_manager.last_error)

    def _print_players(self, players):
        if not players:
            self.say("当前没有玩家档案。")
            return
        self.say("玩家列表：")
        for player in players:
            self.say(f"  {player.player_id} | {player.name} | 创建于 {format_time(player.created_at)}")
