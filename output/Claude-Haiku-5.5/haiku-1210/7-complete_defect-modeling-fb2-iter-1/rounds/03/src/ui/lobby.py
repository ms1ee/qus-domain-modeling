"""Command-line lobby: main menu and the five top-level functions."""

from datetime import datetime

from data.analytics import AnalyticsCenter
from game.gomoku import GomokuGame
from game.player import PlayerManager
from game.xiangqi import XiangqiGame
from utils.config import DEFAULT_ANALYSIS_REPORT_PATH, DISPLAY_STYLES

GAME_CLASSES = {"gomoku": GomokuGame, "xiangqi": XiangqiGame}
GAME_LABELS = {"gomoku": "五子棋", "xiangqi": "中国象棋"}
STATUS_LABELS = {"finished": "已完成", "in_progress": "进行中"}
STYLE_LABELS = {"compact": "紧凑", "standard": "标准", "expanded": "扩展"}
LEVEL_LABELS = {"beginner": "新手", "intermediate": "进阶", "advanced": "高手"}
INVALID_INPUT = "输入无效，请输入菜单中列出的数字编号。"


def format_time(timestamp):
    if not timestamp:
        return "-"
    return datetime.fromtimestamp(timestamp).strftime("%Y-%m-%d %H:%M:%S")


class Lobby:
    def __init__(self, db_manager, config_manager):
        self.db = db_manager
        self.config = config_manager
        self.player_manager = PlayerManager(db_manager)
        self.analytics = AnalyticsCenter(db_manager, analysis_window_days=7)

    # ------------------------------------------------------------------
    # Input helpers
    def _read_choice(self, valid_choices, prompt="请输入选项编号: "):
        while True:
            text = input(prompt).strip()
            if text.isdigit() and int(text) in valid_choices:
                return int(text)
            print(INVALID_INPUT)

    def _player_name(self, player_id):
        if not player_id:
            return "未知"
        player = self.player_manager.get_player(player_id)
        return player.name if player is not None else player_id

    # ------------------------------------------------------------------
    def run(self):
        print("=" * 50)
        print("  欢迎使用棋类对战与数据统计系统")
        print("=" * 50)
        self._report_unfinished()
        while True:
            self._print_main_menu()
            choice = self._read_choice({1, 2, 3, 4, 5})
            if choice == 1:
                self.start_new_battle()
            elif choice == 2:
                self.continue_battle()
            elif choice == 3:
                self.view_history()
            elif choice == 4:
                self.analysis_center()
            else:
                self.exit_system()
                return

    def _print_main_menu(self):
        print("\n================ 主菜单 ================")
        print("1. 开始新对局")
        print("2. 继续对局")
        print("3. 查看历史数据")
        print("4. 数据分析中心")
        print("5. 退出系统")
        print("========================================")

    def _report_unfinished(self):
        game_id = self.config.get_unfinished_game_id()
        record = self.db.get_game(game_id) if game_id else None
        if record is not None and record["status"] == "in_progress":
            label = GAME_LABELS.get(record["game_type"], record["game_type"])
            print(f"检测到未完成的{label}对局（已缓存 {record['total_moves']} 步），"
                  f"可通过“继续对局”恢复。")

    # ------------------------------------------------------------------
    # 1. Start new battle (includes system configuration)
    def start_new_battle(self):
        while True:
            print("\n--- 开始新对局 / 系统配置 ---")
            print("1. 五子棋")
            print("2. 中国象棋")
            print("3. 玩家管理")
            print("4. 棋盘显示样式")
            print("5. 清空系统数据")
            print("0. 返回主菜单")
            choice = self._read_choice({0, 1, 2, 3, 4, 5})
            if choice == 0:
                return
            if choice == 1:
                self._start_game("gomoku")
            elif choice == 2:
                self._start_game("xiangqi")
            elif choice == 3:
                self.manage_players()
            elif choice == 4:
                self.switch_display_style()
            else:
                self.clear_all_data()

    def _start_game(self, game_type):
        player1 = self._select_player("请选择玩家一（先手：五子棋黑子 / 象棋红方）")
        if player1 is None:
            return
        player2 = self._select_player("请选择玩家二", exclude=player1)
        if player2 is None:
            return
        game = GAME_CLASSES[game_type](player1, player2, self.db, self.config)
        game.run()

    def _select_player(self, title, exclude=None):
        while True:
            players = self.player_manager.list_players()
            print(f"\n--- {title} ---")
            if players:
                for idx, player in enumerate(players, 1):
                    print(f"{idx}. {player.name} ({player.player_id})")
            else:
                print("（暂无玩家，请先新建）")
            print("n. 新建玩家    0. 返回")
            text = input("请选择: ").strip().lower()
            if text == "0":
                return None
            if text == "n":
                player = self._create_player()
                if player is not None:
                    return player
                continue
            if text.isdigit() and 1 <= int(text) <= len(players):
                chosen = players[int(text) - 1]
                if exclude is not None and chosen == exclude:
                    print("两名玩家不能相同，请重新选择。")
                    continue
                return chosen
            print(INVALID_INPUT)

    def _create_player(self):
        name = input("请输入新玩家名称: ").strip()
        player = self.player_manager.create_player(name)
        if player is None:
            print("创建失败：名称不能为空、不能超过20个字符，且不能与已有玩家重名。")
        else:
            print(f"玩家创建成功，ID: {player.player_id}")
        return player

    def manage_players(self):
        while True:
            print("\n--- 玩家管理 ---")
            print("1. 查看玩家列表")
            print("2. 新建玩家")
            print("3. 删除玩家")
            print("0. 返回")
            choice = self._read_choice({0, 1, 2, 3})
            if choice == 0:
                return
            if choice == 1:
                players = self.player_manager.list_players()
                if not players:
                    print("暂无玩家。")
                for idx, player in enumerate(players, 1):
                    print(f"{idx}. {player.name}  ID: {player.player_id}")
            elif choice == 2:
                self._create_player()
            else:
                self._delete_player()

    def _delete_player(self):
        players = self.player_manager.list_players()
        if not players:
            print("暂无玩家可删除。")
            return
        for idx, player in enumerate(players, 1):
            print(f"{idx}. {player.name}  ID: {player.player_id}")
        text = input("请输入要删除的玩家编号（回车取消）: ").strip()
        if not text:
            return
        if not (text.isdigit() and 1 <= int(text) <= len(players)):
            print(INVALID_INPUT)
            return
        chosen = players[int(text) - 1]
        confirm = input(f"确认删除玩家 {chosen.name}？(y/n): ").strip().lower()
        if confirm == "y" and self.player_manager.delete_player(chosen.player_id):
            print("玩家已删除。")
        else:
            print("已取消删除。")

    def switch_display_style(self):
        current = self.config.get_display_style()
        print(f"\n当前显示样式：{STYLE_LABELS.get(current, current)}")
        print("1. 紧凑 (compact)")
        print("2. 标准 (standard)")
        print("3. 扩展 (expanded)")
        print("0. 返回")
        choice = self._read_choice({0, 1, 2, 3})
        if choice == 0:
            return
        style = DISPLAY_STYLES[choice - 1]
        self.config.set_display_style(style)
        print(f"棋盘显示样式已切换为：{STYLE_LABELS[style]}")

    def clear_all_data(self):
        print("警告：此操作将删除所有玩家、对局记录与日志，并恢复默认配置。")
        if input("请输入 YES 确认清空: ").strip() != "YES":
            print("已取消。")
            return
        self.db.clear_all_data()
        self.config.reset_to_defaults()
        print("系统数据已清空，已恢复默认状态。")

    # ------------------------------------------------------------------
    # 2. Continue battle (data recovery)
    def continue_battle(self):
        game_id = self.config.get_unfinished_game_id()
        record = self.db.get_game(game_id) if game_id else None
        if record is None or record["status"] != "in_progress":
            unfinished = self.db.list_unfinished_games()
            record = unfinished[0] if unfinished else None
        if record is None:
            print("没有可继续的未完成对局。")
            return
        player1 = self.player_manager.get_player(record["player1_id"])
        player2 = self.player_manager.get_player(record["player2_id"])
        if player1 is None or player2 is None:
            print("对局玩家数据缺失，无法恢复。")
            return
        game_class = GAME_CLASSES[record["game_type"]]
        game = game_class(player1, player2, self.db, self.config)
        tokens = record["move_sequence"].split()
        try:
            game.resume(record["game_id"], record["start_time"], tokens)
        except ValueError as exc:
            print(f"恢复失败：{exc}")
            return
        print(f"已恢复{GAME_LABELS[record['game_type']]}对局，共 {len(tokens)} 步。")
        game.run()

    # ------------------------------------------------------------------
    # 3. History
    def view_history(self):
        games = self.db.list_games()
        if not games:
            print("暂无历史对局记录。")
            return
        print(f"\n{'序号':<5}{'对局ID':<10}{'类型':<10}{'玩家一':<12}{'玩家二':<12}"
              f"{'状态':<8}{'开始时间':<21}{'总步数':>6}  结果")
        for idx, g in enumerate(games, 1):
            status = STATUS_LABELS.get(g["status"], g["status"])
            if g["status"] != "finished":
                result = "-"
            elif not g["winner_id"]:
                result = "平局"
            else:
                result = f"胜者: {self._player_name(g['winner_id'])}"
            print(f"{idx:<5}{g['game_id'][:8]:<10}{GAME_LABELS.get(g['game_type'], g['game_type']):<10}"
                  f"{self._player_name(g['player1_id']):<12}{self._player_name(g['player2_id']):<12}"
                  f"{status:<8}{format_time(g['start_time']):<21}{g['total_moves']:>6}  {result}")
        text = input("输入序号查看操作日志（回车返回）: ").strip()
        if not text:
            return
        if not (text.isdigit() and 1 <= int(text) <= len(games)):
            print(INVALID_INPUT)
            return
        logs = self.db.get_logs(games[int(text) - 1]["game_id"])
        if not logs:
            print("该对局暂无操作日志。")
        for log in logs:
            print(f"{format_time(log['timestamp'])} [{log['operation_type']}] {log['content']}")

    # ------------------------------------------------------------------
    # 4. Analysis center
    def analysis_center(self):
        while True:
            print("\n--- 数据分析中心 ---")
            print("1. 近7天对局频次排名")
            print("2. 胜率统计（按类型/周期/对手等级）")
            print("3. 开局热力图（序列模式挖掘）")
            print("4. 导出分析结果 (CSV)")
            print("0. 返回")
            choice = self._read_choice({0, 1, 2, 3, 4})
            if choice == 0:
                return
            if choice == 1:
                self._show_ranking()
            elif choice == 2:
                self._show_win_rates()
            elif choice == 3:
                self._show_heatmap()
            else:
                self._export_csv()

    def _choose_game_type(self, allow_all):
        print("1. 全部" if allow_all else "1. 五子棋")
        print("2. 五子棋" if allow_all else "2. 中国象棋")
        if allow_all:
            print("3. 中国象棋")
            choice = self._read_choice({1, 2, 3})
            return {1: None, 2: "gomoku", 3: "xiangqi"}[choice]
        choice = self._read_choice({1, 2})
        return {1: "gomoku", 2: "xiangqi"}[choice]

    def _show_ranking(self):
        ranking = self.analytics.get_activity_ranking(7)
        print("\n--- 近7天对局频次排名（滑动窗口统计）---")
        if not any(count for _, count in ranking):
            print("近7天暂无对局记录。")
            return
        print(f"{'排名':<6}{'玩家':<16}{'对局数':>6}")
        for rank, (name, count) in enumerate(ranking, 1):
            print(f"{rank:<6}{name:<16}{count:>6}")

    def _show_win_rates(self):
        game_type = self._choose_game_type(allow_all=True)
        print("1. 按周统计")
        print("2. 按月统计")
        period = "weekly" if self._read_choice({1, 2}) == 1 else "monthly"
        stats = self.analytics.get_win_rate_statistics(game_type=game_type, period_type=period)
        if not stats:
            print("暂无已完成的对局数据。")
            return
        print(f"\n{'游戏':<10}{'周期':<12}{'对手等级':<10}{'玩家':<14}{'对局数':>6}{'胜率':>9}")
        for s in stats:
            print(f"{GAME_LABELS.get(s['gameType'], s['gameType']):<10}{s['period']:<12}"
                  f"{LEVEL_LABELS.get(s['opponentLevel'], s['opponentLevel']):<10}"
                  f"{s['playerName']:<14}{s['games']:>6}{s['winRate'] * 100:>8.1f}%")

    def _show_heatmap(self):
        game_type = self._choose_game_type(allow_all=False)
        results = self.analytics.build_opening_heatmap(game_type=game_type)
        if not results:
            print("开局数据不足，无法挖掘高频序列（需至少2局存在相同开局）。")
            return
        for item in results:
            print(f"\n高频开局序列: {item['moveSequence']}    出现局数: {item['frequency']}")
            print(item["asciiRepresentation"])

    def _export_csv(self):
        text = input(f"请输入导出路径（回车使用默认路径 {DEFAULT_ANALYSIS_REPORT_PATH}）: ").strip()
        path = text or DEFAULT_ANALYSIS_REPORT_PATH
        try:
            report = self.analytics.export_csv(path)
        except OSError as exc:
            print(f"导出失败：{exc}")
            return
        print(f"导出成功：{report['filePath']}（格式 {report['format']}，生成时间 {report['generatedAt']}）")

    # ------------------------------------------------------------------
    # 5. Exit
    def exit_system(self):
        self.config.record_exit()
        print("感谢使用，再见！")
