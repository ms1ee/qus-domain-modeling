"""Game lobby: main menu, battle selection, history, analysis center and system settings."""

from datetime import datetime

from data.analytics import AnalyticsCenter
from game.gomoku import GomokuGame
from game.player import PlayerManager
from game.xiangqi import XiangqiGame
from utils.config import DISPLAY_MODES

GAME_LABELS = {"gomoku": "五子棋", "xiangqi": "中国象棋"}
DISPLAY_LABELS = {"compact": "紧凑", "standard": "标准", "expanded": "扩展"}


def format_timestamp(timestamp):
    if not timestamp:
        return "-"
    return datetime.fromtimestamp(timestamp).strftime("%Y-%m-%d %H:%M:%S")


class GameLobby:
    MENU = (
        "开始新对局",
        "继续对局",
        "查看历史数据",
        "数据分析中心",
        "退出系统",
    )

    def __init__(self, db_manager, config_manager, player_manager=None, analytics_center=None):
        self.db = db_manager
        self.config = config_manager
        self.players = player_manager or PlayerManager(db_manager)
        self.analytics = analytics_center or AnalyticsCenter(db_manager)
        self.running = False

    # ----- main loop -----
    def run(self):
        self.running = True
        try:
            self._report_unfinished_battles()
            while self.running:
                self._print_menu()
                choice = self._choose(["1", "2", "3", "4", "5"])
                if choice == "1":
                    self._start_new_battle()
                elif choice == "2":
                    self._continue_battle()
                elif choice == "3":
                    self._view_history()
                elif choice == "4":
                    self._analysis_center()
                else:
                    self.running = False
                    print("感谢使用，再见！")
        except (EOFError, KeyboardInterrupt):
            print("\n检测到异常退出，已保存当前状态。")
        finally:
            self._save_exit_state()

    def _print_menu(self):
        print("\n========== 棋类对战与数据统计系统 ==========")
        for index, label in enumerate(self.MENU, 1):
            print(f"  {index}. {label}")
        print("============================================")

    def _report_unfinished_battles(self):
        ongoing = self.db.list_ongoing_games()
        if ongoing:
            print(f"检测到 {len(ongoing)} 个未完成对局，可通过【继续对局】恢复。")

    def _save_exit_state(self):
        unfinished = [game["game_id"] for game in self.db.list_ongoing_games()]
        self.config.record_exit(unfinished)

    # ----- input helpers -----
    def _choose(self, valid_keys, prompt="请输入选项编号: "):
        while True:
            text = input(prompt).strip()
            if text in valid_keys:
                return text
            print("输入无效，请输入菜单中列出的数字编号。")

    def _text(self, prompt):
        return input(prompt).strip()

    def _name_map(self):
        return {player.player_id: player.name for player in self.players.list_players()}

    # ----- start new battle -----
    def _start_new_battle(self):
        print("\n== 开始新对局 ==")
        print("  1. 五子棋")
        print("  2. 中国象棋")
        print("  3. 系统设置（玩家管理 / 显示模式 / 清空数据）")
        print("  0. 返回")
        choice = self._choose(["0", "1", "2", "3"])
        if choice == "0":
            return
        if choice == "3":
            self._system_settings()
            return
        game_type = "gomoku" if choice == "1" else "xiangqi"
        player1 = self._select_player("选择玩家1（先手）")
        if player1 is None:
            return
        player2 = self._select_player("选择玩家2（后手）", exclude=player1)
        if player2 is None:
            return
        game = self._create_game(game_type, player1, player2)
        print(f"{GAME_LABELS[game_type]}对局开始：{player1.name} vs {player2.name}")
        game.start_new()

    def _select_player(self, title, exclude=None):
        while True:
            players = [p for p in self.players.list_players()
                       if exclude is None or p.player_id != exclude.player_id]
            print(f"\n== {title} ==")
            for index, player in enumerate(players, 1):
                print(f"  {index}. {player.name}")
            if not players:
                print("  （当前没有可选玩家，请先新建）")
            print("  n. 新建玩家    0. 取消")
            text = self._text("请选择: ").lower()
            if text == "0":
                return None
            if text == "n":
                self._create_player_interactive()
                continue
            if text.isdigit() and 1 <= int(text) <= len(players):
                return players[int(text) - 1]
            print("选择无效，请重新输入。")

    def _create_player_interactive(self):
        name = self._text("请输入玩家名称（1-20 个字符，不可重复）: ")
        player = self.players.create_player(name)
        if player is None:
            print("创建失败：名称为空、过长或已存在。")
        else:
            print(f"玩家 {player.name} 创建成功。")

    def _create_game(self, game_type, player1, player2):
        if game_type == "gomoku":
            return GomokuGame(player1, player2, self.db, self.config)
        if game_type == "xiangqi":
            return XiangqiGame(player1, player2, self.db, self.config)
        raise ValueError(f"unsupported game type: {game_type}")

    # ----- continue battle -----
    def _continue_battle(self):
        ongoing = self.db.list_ongoing_games()
        if not ongoing:
            print("当前没有未完成的对局。")
            return
        names = self._name_map()
        print("\n== 未完成对局 ==")
        for game in ongoing:
            moves = len(self.db.get_moves(game["game_id"]))
            print(f"  ID {game['game_id']}  {GAME_LABELS.get(game['game_type'], game['game_type'])}  "
                  f"{names.get(game['player1_id'], '?')} vs {names.get(game['player2_id'], '?')}  "
                  f"开始于 {format_timestamp(game['start_time'])}  已记录 {moves} 手")
        text = self._text("请输入要继续的对局ID（0 取消）: ")
        if text == "0":
            return
        record = next((g for g in ongoing if str(g["game_id"]) == text), None)
        if record is None:
            print("无效的对局ID。")
            return
        player1 = self.players.get_player(record["player1_id"])
        player2 = self.players.get_player(record["player2_id"])
        if player1 is None or player2 is None:
            print("对局玩家已被删除，无法恢复。")
            return
        game = self._create_game(record["game_type"], player1, player2)
        try:
            game.resume(record["game_id"], record["start_time"],
                        self.db.get_moves(record["game_id"]))
        except ValueError as exc:
            print(f"恢复失败：{exc}")

    # ----- history -----
    def _view_history(self):
        games = self.db.list_games()
        if not games:
            print("暂无历史对局记录。")
            return
        names = self._name_map()
        print("\n== 历史对局 ==")
        print(f"{'ID':>4} {'类型':<8} {'玩家1':<12} {'玩家2':<12} {'开始时间':<19} "
              f"{'结束时间':<19} {'步数':>4} {'胜者':<12} {'状态':<9} 关键走法")
        for game in games:
            winner = names.get(game["winner_id"], "-") if game["winner_id"] else "-"
            sequence = game["move_sequence"] or ""
            if len(sequence) > 40:
                sequence = sequence[:40] + "..."
            print(f"{game['game_id']:>4} {GAME_LABELS.get(game['game_type'], '?'):<8} "
                  f"{names.get(game['player1_id'], '?'):<12} "
                  f"{names.get(game['player2_id'], '?'):<12} "
                  f"{format_timestamp(game['start_time']):<19} "
                  f"{format_timestamp(game['end_time']):<19} "
                  f"{game['total_moves']:>4} {winner:<12} {game['status']:<9} {sequence}")

    # ----- analysis center -----
    def _analysis_center(self):
        while True:
            print("\n== 数据分析中心 ==")
            print("  1. 七日对局活跃度排行")
            print("  2. 胜率统计")
            print("  3. 开局热力图与高频走法")
            print("  4. 导出分析结果 (CSV)")
            print("  0. 返回")
            choice = self._choose(["0", "1", "2", "3", "4"])
            if choice == "0":
                return
            if choice == "1":
                self._show_activity_ranking()
            elif choice == "2":
                self._show_win_rates()
            elif choice == "3":
                self._show_opening_heatmap()
            else:
                self._export_csv()

    def _show_activity_ranking(self):
        ranking = self.analytics.get_activity_ranking(7)
        if not ranking:
            print("近 7 天没有对局记录。")
            return
        print("\n== 七日对局活跃度排行 ==")
        print(f"{'排名':>4}  {'玩家':<20} 对局数")
        for index, (name, count) in enumerate(ranking, 1):
            print(f"{index:>4}  {name:<20} {count}")

    def _ask_game_type(self, allow_all=False):
        print("  1. 五子棋  2. 中国象棋" + ("  3. 全部" if allow_all else ""))
        valid = ["1", "2", "3"] if allow_all else ["1", "2"]
        choice = self._choose(valid)
        if choice == "1":
            return "gomoku"
        if choice == "2":
            return "xiangqi"
        return None

    def _show_win_rates(self):
        print("请选择对局类型：")
        game_type = self._ask_game_type(allow_all=True)
        print("请选择统计周期：1. 按周  2. 按月")
        period = "weekly" if self._choose(["1", "2"]) == "1" else "monthly"
        stats = self.analytics.get_win_rate_statistics(game_type=game_type, period=period)
        if not stats:
            print("暂无已完成对局的胜率数据。")
            return
        names = self._name_map()
        print(f"\n== 胜率统计（{period}）==")
        print(f"{'玩家':<14} {'类型':<8} {'周期':<10} {'对手等级':>6} {'胜场':>4} "
              f"{'总场次':>6} {'胜率':>8}")
        for row in stats:
            print(f"{names.get(row['player_id'], '?'):<14} "
                  f"{GAME_LABELS.get(row['game_type'], '?'):<8} {row['period']:<10} "
                  f"{row['opponent_level']:>6} {row['wins']:>4} {row['total_games']:>6} "
                  f"{row['win_rate'] * 100:>7.2f}%")

    def _show_opening_heatmap(self):
        print("请选择对局类型：")
        game_type = self._ask_game_type(allow_all=False)
        result = self.analytics.build_opening_heatmap(game_type)
        print(f"\n== {GAME_LABELS[game_type]} 开局热力图（分析 {result['games_analyzed']} 局）==")
        print(result["ascii"])
        if result["patterns"]:
            print("\n高频走法序列（SPMF 风格序列模式挖掘）：")
            for sequence, support in result["patterns"]:
                print(f"  {sequence}   支持度 {support}")
        else:
            print("暂无达到最小支持度的高频走法序列。")

    def _export_csv(self):
        path = self._text("请输入导出文件路径（默认 analysis_export.csv）: ") or "analysis_export.csv"
        try:
            info = self.analytics.export_csv(path)
        except OSError as exc:
            print(f"导出失败：{exc}")
            return
        print(f"分析结果已导出到：{info['filePath']}")

    # ----- system settings -----
    def _system_settings(self):
        while True:
            mode = DISPLAY_LABELS.get(self.config.display_mode, self.config.display_mode)
            print("\n== 系统设置 ==")
            print("  1. 玩家管理")
            print(f"  2. 切换棋盘显示模式（当前：{mode}）")
            print("  3. 清空所有数据（恢复默认状态）")
            print("  0. 返回")
            choice = self._choose(["0", "1", "2", "3"])
            if choice == "0":
                return
            if choice == "1":
                self._manage_players()
            elif choice == "2":
                self._switch_display_mode()
            else:
                self._clear_all_data()

    def _manage_players(self):
        while True:
            players = self.players.list_players()
            print("\n== 玩家管理 ==")
            for player in players:
                print(f"  ID {player.player_id}  {player.name}")
            if not players:
                print("  （暂无玩家）")
            print("  c. 新建玩家    d. 删除玩家    0. 返回")
            choice = self._text("请选择: ").lower()
            if choice == "0":
                return
            if choice == "c":
                self._create_player_interactive()
            elif choice == "d":
                player_id = self._text("请输入要删除的玩家ID: ")
                if self.players.delete_player(player_id):
                    print("玩家已删除。")
                else:
                    print("删除失败：玩家不存在或正在参与未完成对局。")
            else:
                print("无效选择。")

    def _switch_display_mode(self):
        print("  1. 紧凑 (compact)  2. 标准 (standard)  3. 扩展 (expanded)")
        choice = self._choose(["1", "2", "3"])
        mode = DISPLAY_MODES[int(choice) - 1]
        if self.config.set_display_mode(mode):
            print(f"显示模式已切换为：{DISPLAY_LABELS[mode]}")

    def _clear_all_data(self):
        confirm = self._text("此操作将删除全部对局与玩家数据，确认请输入 YES: ")
        if confirm != "YES":
            print("已取消清空操作。")
            return
        self.db.clear_all()
        self.config.reset_to_defaults()
        print("系统数据已清空，已恢复默认状态。")
