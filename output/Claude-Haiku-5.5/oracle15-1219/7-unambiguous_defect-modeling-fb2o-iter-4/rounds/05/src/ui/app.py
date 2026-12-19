"""Command-line application: lobby menu, battles, history, analytics and settings."""

from data.analytics import AnalyticsCenter
from data.database import DatabaseManager
from game.gomoku import GomokuGame
from game.player import PlayerManager
from game.xiangqi import XiangqiGame
from ui.console import ask, choose, choose_number, format_time, print_table
from utils.config import (
    ANALYSIS_EXPORT_FILE,
    DATABASE_FILE,
    DISPLAY_STYLES,
    ConfigManager,
)

MAIN_OPTIONS = ["1", "2", "3", "4", "5", "s"]
GAME_LABELS = {"gomoku": "五子棋", "xiangqi": "中国象棋"}
STATUS_LABELS = {
    "in_progress": "进行中",
    "finished": "已结束",
    "forfeited": "已认输",
}
STYLE_LABELS = {"compact": "紧凑", "standard": "标准", "expanded": "扩展"}


class GameApp:
    def __init__(self, db_path=DATABASE_FILE, config=None):
        self.config = config if config is not None else ConfigManager()
        self.db = DatabaseManager(db_path)
        self.players = PlayerManager(self.db, self.config)
        self.analytics = AnalyticsCenter(self.db)

    # ----- lifecycle -----

    def run(self):
        print("=" * 50)
        print("        棋类对战与数据统计系统")
        print("=" * 50)
        self._check_recovery()
        try:
            while True:
                self._show_main_menu()
                choice = choose("请输入功能编号", MAIN_OPTIONS)
                if choice == "1":
                    self._start_new_battle()
                elif choice == "2":
                    self._continue_battle()
                elif choice == "3":
                    self._view_history()
                elif choice == "4":
                    self._analytics_menu()
                elif choice == "5":
                    print("感谢使用，再见！")
                    break
                elif choice == "s":
                    self._system_settings()
        except (EOFError, KeyboardInterrupt):
            print("\n检测到中断，系统正在安全退出。")
        finally:
            self.shutdown()

    def shutdown(self):
        try:
            self.config.record_exit()
        finally:
            self.db.close()

    def _check_recovery(self):
        last_exit = self.config.get_last_exit_time()
        if last_exit:
            print(f"上次退出时间: {format_time(last_exit)}")
        unfinished = self.db.get_unfinished_games()
        if unfinished:
            print(f"提示: 发现 {len(unfinished)} 场未完成对局（可能因异常退出产生），"
                  "可通过【继续对局】恢复。")

    def _show_main_menu(self):
        print("\n========== 主菜单 ==========")
        print("1. 开始新对局")
        print("2. 继续对局")
        print("3. 查看历史数据")
        print("4. 数据分析中心")
        print("5. 退出系统")
        print("S. 系统设置（玩家管理 / 显示风格 / 清空数据）")

    # ----- battles -----

    def _choose_game_type(self):
        print("请选择棋类: 1. 五子棋  2. 中国象棋  0. 返回")
        choice = choose_number("请输入编号: ", 0, 2)
        return {0: None, 1: "gomoku", 2: "xiangqi"}[choice]

    def _select_player(self, title, players, exclude=None):
        candidates = [p for p in players
                      if exclude is None or p.player_id != exclude.player_id]
        print(title)
        for index, player in enumerate(candidates, 1):
            print(f"  {index}. {player.name} (等级 {player.level})")
        index = choose_number("请输入序号 (0 返回): ", 0, len(candidates))
        return None if index == 0 else candidates[index - 1]

    def _create_game(self, game_type, player1, player2):
        if game_type == "gomoku":
            return GomokuGame(player1, player2, self.db, self.config)
        return XiangqiGame(player1, player2, self.db, self.config)

    def _start_new_battle(self):
        game_type = self._choose_game_type()
        if game_type is None:
            return
        players = self.players.list_players()
        if len(players) < 2:
            print("对战至少需要两名玩家，请先在【系统设置】中创建玩家。")
            return
        first = self._select_player("请选择玩家1（五子棋黑子 / 象棋红方先手）:", players)
        if first is None:
            return
        second = self._select_player("请选择玩家2:", players, exclude=first)
        if second is None:
            return
        game = self._create_game(game_type, first, second)
        game.start()
        print(f"对局已创建，编号 {game.game_id}")
        self._run_battle(game)

    def _continue_battle(self):
        unfinished = self.db.get_unfinished_games()
        if not unfinished:
            print("没有未完成的对局。")
            return
        names = self._name_map()
        rows = []
        for index, record in enumerate(unfinished, 1):
            rows.append([
                index,
                record["battle_id"],
                GAME_LABELS.get(record["game_type"], record["game_type"]),
                names.get(record["player1_id"], record["player1_id"]),
                names.get(record["player2_id"], record["player2_id"]),
                record["total_moves"],
                format_time(record["start_time"]),
            ])
        print_table(["序号", "对局ID", "类型", "玩家1", "玩家2", "步数", "开始时间"], rows)
        index = choose_number("请输入要继续的序号 (0 返回): ", 0, len(unfinished))
        if index == 0:
            return
        record = unfinished[index - 1]
        player1 = self.players.get_player(record["player1_id"])
        player2 = self.players.get_player(record["player2_id"])
        if player1 is None or player2 is None:
            print("该对局的玩家信息已丢失，无法恢复。")
            return
        game = self._create_game(record["game_type"], player1, player2)
        tokens = record["key_move_sequence"].split()
        if not game.restore(record["game_id"], record["start_time"], tokens):
            print("对局数据损坏，无法恢复。")
            return
        print("对局已恢复。")
        self._run_battle(game)

    def _run_battle(self, game):
        help_text = ("指令: 直接输入落子（五子棋如 H8；象棋如 b2e2 或 b2-e2）| "
                     "undo 悔棋 | forfeit 认输 | save 保存退出")
        if game.GAME_TYPE == "xiangqi":
            help_text += " | tip 提示"
        try:
            while not game.finished:
                print()
                print(game.render())
                turn = game.current_player()
                print(f"轮到: {turn.name}")
                print(help_text)
                raw = ask("> ")
                if not raw:
                    continue
                command = raw.lower()
                if command in ("save", "exit", "quit", "退出", "暂存"):
                    game.suspend()
                    self.config.record_exit()
                    print("对局已保存，可在【继续对局】中恢复。")
                    return
                if command in ("undo", "悔棋"):
                    _, message = game.undo()
                    print(message)
                elif command in ("forfeit", "认输"):
                    _, message = game.forfeit(turn)
                    print(message)
                elif command in ("tip", "提示") and game.GAME_TYPE == "xiangqi":
                    print(game.get_tip())
                elif command in ("help", "帮助"):
                    print(help_text)
                else:
                    _, message = game.make_move_from_text(raw)
                    print(message)
            print("对局结束，数据已保存。")
        except KeyboardInterrupt:
            game.suspend()
            self.config.record_exit()
            print("\n检测到中断，对局已自动保存。")

    # ----- history -----

    def _name_map(self):
        return {p.player_id: p.name for p in self.players.list_players()}

    def _result_text(self, record, names):
        if record["status"] == "in_progress":
            return "-"
        victory = record["victory_result"]
        if victory == "draw":
            return "平局"
        if victory:
            return f"{names.get(victory, victory)} 获胜"
        return "-"

    def _view_history(self):
        records = self.db.get_all_games()
        if not records:
            print("暂无历史对局记录。")
            return
        names = self._name_map()
        rows = []
        for record in records:
            rows.append([
                record["game_id"],
                record["battle_id"],
                GAME_LABELS.get(record["game_type"], record["game_type"]),
                names.get(record["player1_id"], record["player1_id"]),
                names.get(record["player2_id"], record["player2_id"]),
                format_time(record["start_time"]),
                format_time(record["end_time"]),
                record["total_moves"],
                self._result_text(record, names),
                STATUS_LABELS.get(record["status"], record["status"]),
            ])
        print_table(["编号", "对局ID", "类型", "玩家1", "玩家2", "开始时间",
                     "结束时间", "步数", "结果", "状态"], rows)

    # ----- analytics -----

    def _analytics_menu(self):
        while True:
            print("\n========== 数据分析中心 ==========")
            print("1. 7日对局频次排名")
            print("2. 胜率统计（类型 / 周期 / 对手等级）")
            print("3. 高频走法挖掘与开局热力图")
            print("4. 导出分析结果（CSV）")
            print("0. 返回")
            choice = choose_number("请选择: ", 0, 4)
            if choice == 0:
                return
            if choice == 1:
                self._show_activity()
            elif choice == 2:
                self._show_win_rates()
            elif choice == 3:
                self._show_opening_analysis()
            elif choice == 4:
                self._export_analysis()

    def _show_activity(self):
        ranking = self.analytics.get_activity_ranking(7)
        if not ranking:
            print("暂无玩家数据。")
            return
        rows = [[index, name, count] for index, (name, count) in enumerate(ranking, 1)]
        print_table(["排名", "玩家", "7日对局数"], rows)

    def _show_win_rates(self):
        players = self.players.list_players()
        if players:
            rows = []
            for player in players:
                rate = self.analytics.get_win_rate(player.player_id)
                rows.append([player.name, f"{rate * 100:.1f}%"])
            print_table(["玩家", "总胜率"], rows)
        else:
            print("暂无玩家数据。")
        print("统计周期: 1. 按周  2. 按月")
        choice = choose_number("请选择: ", 1, 2)
        period = "weekly" if choice == 1 else "monthly"
        stats = self.analytics.get_win_rate_statistics(period=period)
        if not stats:
            print("暂无已结束对局的统计数据。")
            return
        rows = [[GAME_LABELS.get(s["gameType"], s["gameType"]), s["period"],
                 s["opponentLevel"], f"{s['winRate'] * 100:.1f}%", s["games"]]
                for s in stats]
        print_table(["类型", "周期", "对手等级", "胜率", "场次"], rows)

    def _choose_analysis_type(self):
        print("请选择棋类: 1. 五子棋  2. 中国象棋  0. 返回")
        choice = choose_number("请输入编号: ", 0, 2)
        return {0: None, 1: "gomoku", 2: "xiangqi"}[choice]

    def _show_opening_analysis(self):
        game_type = self._choose_analysis_type()
        if game_type is None:
            return
        patterns = self.analytics.mine_sequence_patterns(game_type)
        if patterns:
            rows = [[index, pattern, support]
                    for index, (pattern, support) in enumerate(patterns, 1)]
            print_table(["序号", "高频走法序列（开局）", "支持度"], rows)
        else:
            print("数据不足，暂无高频走法序列（需要更多已结束对局）。")
        print(self.analytics.generate_opening_heatmap(game_type))

    def _export_analysis(self):
        raw = ask(f"导出路径（回车默认 {ANALYSIS_EXPORT_FILE}）: ")
        path = raw or ANALYSIS_EXPORT_FILE
        try:
            self.analytics.export_csv(path)
            print(f"分析结果已导出至: {path}")
        except OSError as exc:
            print(f"导出失败: {exc}")

    # ----- system settings -----

    def _system_settings(self):
        while True:
            print("\n========== 系统设置 ==========")
            print("1. 玩家管理")
            print("2. 棋盘显示风格切换")
            print("3. 清空所有数据（恢复默认状态）")
            print("0. 返回")
            choice = choose_number("请选择: ", 0, 3)
            if choice == 0:
                return
            if choice == 1:
                self._manage_players()
            elif choice == 2:
                self._change_display_style()
            elif choice == 3:
                self._clear_all_data()

    def _manage_players(self):
        while True:
            players = self.players.list_players()
            print(f"\n当前玩家（{len(players)}/{self.players.max_profiles()}）:")
            if players:
                rows = [[index, p.player_id, p.name, p.level]
                        for index, p in enumerate(players, 1)]
                print_table(["序号", "玩家ID", "姓名", "等级"], rows)
            else:
                print("（暂无玩家）")
            print("1. 创建玩家  2. 删除玩家  0. 返回")
            choice = choose_number("请选择: ", 0, 2)
            if choice == 0:
                return
            if choice == 1:
                name = ask("请输入玩家姓名（1-12个字符，不可重复）: ")
                player = self.players.create_player(name)
                if player is None:
                    print("创建失败：姓名无效、重复或已达到玩家数量上限。")
                else:
                    print(f"创建成功: {player.name}（ID {player.player_id}）")
            else:
                if not players:
                    print("当前没有可删除的玩家。")
                    continue
                index = choose_number("请输入要删除的序号 (0 取消): ", 0, len(players))
                if index == 0:
                    continue
                target = players[index - 1]
                if self.players.delete_player(target.player_id):
                    print(f"已删除玩家 {target.name}。")

    def _change_display_style(self):
        current = self.config.get_display_style()
        print(f"当前显示风格: {STYLE_LABELS.get(current, current)}")
        print("1. 紧凑 (compact)  2. 标准 (standard)  3. 扩展 (expanded)  0. 返回")
        choice = choose_number("请选择: ", 0, 3)
        if choice == 0:
            return
        style = DISPLAY_STYLES[choice - 1]
        if self.config.set_display_style(style):
            print(f"显示风格已切换为: {STYLE_LABELS[style]}")
        else:
            print("切换失败，请稍后重试。")

    def _clear_all_data(self):
        confirm = ask("此操作将删除所有玩家与对局数据并恢复默认设置，输入 YES 确认: ")
        if confirm != "YES":
            print("已取消清空操作。")
            return
        self.db.clear_all_data()
        self.config.reset_to_defaults()
        print("系统数据已清空，已恢复默认状态。")
