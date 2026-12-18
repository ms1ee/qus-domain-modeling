"""Command line lobby: main menu, battle selection, history and analysis."""
import datetime
import os

from game.gomoku import GomokuGame
from game.player import Player
from game.xiangqi import XiangqiGame
from utils.config import DATA_DIR, DISPLAY_STYLES

MAIN_MENU_ITEMS = ["开始新对局", "继续对局", "查看历史数据", "数据分析中心", "退出系统"]
NEW_BATTLE_ITEMS = ["五子棋", "中国象棋", "玩家管理与系统配置"]
CONFIG_ITEMS = ["创建玩家", "删除玩家", "查看玩家列表", "切换棋盘显示样式", "清空所有系统数据"]
ANALYSIS_ITEMS = ["7日对局频率排行", "胜率统计", "高频走法序列挖掘", "开局热力图", "导出分析结果（CSV）"]
GAME_TYPE_NAMES = {"gomoku": "五子棋", "xiangqi": "中国象棋"}
STYLE_LABELS = {"compact": "紧凑", "standard": "标准", "expanded": "扩展"}


def _fmt_time(timestamp):
    if timestamp is None:
        return "-"
    return datetime.datetime.fromtimestamp(timestamp).strftime("%Y-%m-%d %H:%M:%S")


class Lobby:
    def __init__(self, db_manager, config_manager, player_manager, analytics_center, export_dir=None):
        self.db = db_manager
        self.config = config_manager
        self.players = player_manager
        self.analytics = analytics_center
        self.export_dir = export_dir or os.path.join(DATA_DIR, "exports")
        self.input = input
        self.output = print

    # ----- helpers -----
    def _print_menu(self, title, items, zero_label=None):
        self.output(f"\n==== {title} ====")
        for index, item in enumerate(items, 1):
            self.output(f"{index}. {item}")
        if zero_label:
            self.output(f"0. {zero_label}")

    def _read_choice(self, max_choice, allow_zero=False):
        while True:
            raw = self.input("请输入选项编号: ").strip()
            if not raw:
                self.output("输入不能为空，请重新输入。")
                continue
            if not raw.isdigit():
                self.output("输入无效，请输入数字编号。")
                continue
            value = int(raw)
            if allow_zero and value == 0:
                return 0
            if 1 <= value <= max_choice:
                return value
            self.output(f"输入无效，请输入 1 至 {max_choice} 之间的数字。")

    def _names(self):
        return {p["player_id"]: p["name"] for p in self.db.list_players()}

    def _load_player(self, player_id):
        player = self.players.get_player(player_id)
        return player if player is not None else Player(player_id, player_id)

    def _select_player(self, title, exclude=None):
        candidates = [p for p in self.players.list_players()
                      if exclude is None or p.player_id != exclude.player_id]
        if not candidates:
            self.output("没有可选择的玩家。")
            return None
        self.output(title)
        for index, player in enumerate(candidates, 1):
            self.output(f"{index}. {player.name}（{player.player_id}）")
        self.output("0. 取消")
        choice = self._read_choice(len(candidates), allow_zero=True)
        if choice == 0:
            return None
        return candidates[choice - 1]

    def _select_game_type(self, allow_all=False):
        """Returns (ok, value); value is 'gomoku', 'xiangqi' or None (all types)."""
        items = [("gomoku", "五子棋"), ("xiangqi", "中国象棋")]
        if allow_all:
            items.append(("all", "全部类型"))
        self._print_menu("选择游戏类型", [label for _, label in items], zero_label="取消")
        choice = self._read_choice(len(items), allow_zero=True)
        if choice == 0:
            return False, None
        key = items[choice - 1][0]
        return True, (None if key == "all" else key)

    # ----- main flow -----
    def run(self, input_func=input, output_func=print):
        self.input = input_func
        self.output = output_func
        try:
            self._show_recovery_notice()
            while True:
                self._print_menu("主菜单", MAIN_MENU_ITEMS)
                choice = self._read_choice(len(MAIN_MENU_ITEMS))
                if choice == 1:
                    self._new_battle_menu()
                elif choice == 2:
                    self._continue_battle()
                elif choice == 3:
                    self._view_history()
                elif choice == 4:
                    self._analysis_menu()
                elif choice == 5:
                    self.output("感谢使用，再见！")
                    return
        except (EOFError, KeyboardInterrupt):
            self.output("\n检测到退出信号，系统已退出。")

    def _show_recovery_notice(self):
        state = self.config.get_last_exit_state()
        if not state:
            return
        battle = self.db.get_battle(int(state)) if state.isdigit() else None
        if battle and battle["status"] == "in_progress":
            name = GAME_TYPE_NAMES.get(battle["game_type"], battle["game_type"])
            moves = len([m for m in battle["move_sequence"].split(",") if m])
            self.output(f"检测到上次退出时未完成的对局（编号 {battle['battle_id']}，{name}，"
                        f"已走 {moves} 步），可通过【继续对局】恢复。")
        else:
            self.config.set_last_exit_state("")

    def _new_battle_menu(self):
        self._print_menu("开始新对局", NEW_BATTLE_ITEMS, zero_label="返回")
        choice = self._read_choice(len(NEW_BATTLE_ITEMS), allow_zero=True)
        if choice == 0:
            return
        if choice == 1:
            self._start_game(GomokuGame)
        elif choice == 2:
            self._start_game(XiangqiGame)
        elif choice == 3:
            self._config_menu()

    def _start_game(self, game_class):
        if len(self.players.list_players()) < 2:
            self.output("玩家数量不足两人，请先在【玩家管理与系统配置】中创建玩家。")
            return
        first = self._select_player("请选择先手玩家（五子棋为黑方，象棋为红方）:")
        if first is None:
            return
        second = self._select_player("请选择后手玩家:", exclude=first)
        if second is None:
            return
        game = game_class(first, second, self.db, self.config)
        result = game.run(self.input, self.output)
        self._after_game(game, result)

    def _after_game(self, game, result):
        if result == "suspended":
            self.config.set_last_exit_state(str(game.game_id))
            self.output(f"对局已保存（编号 {game.game_id}），可通过【继续对局】恢复。")
        elif self.config.get_last_exit_state() == str(game.game_id):
            self.config.set_last_exit_state("")

    def _continue_battle(self):
        unfinished = self.db.list_battles(status="in_progress")
        if not unfinished:
            self.output("没有未完成的对局。")
            return
        self.output("未完成的对局：")
        for index, record in enumerate(unfinished, 1):
            moves = len([m for m in record["move_sequence"].split(",") if m])
            self.output(f"{index}. 编号 {record['battle_id']} | {GAME_TYPE_NAMES.get(record['game_type'])} | "
                        f"已走 {moves} 步 | 开始于 {_fmt_time(record['start_time'])}")
        self.output("0. 返回")
        choice = self._read_choice(len(unfinished), allow_zero=True)
        if choice == 0:
            return
        record = unfinished[choice - 1]
        player1 = self._load_player(record["player1_id"])
        player2 = self._load_player(record["player2_id"])
        game_class = GomokuGame if record["game_type"] == "gomoku" else XiangqiGame
        game = game_class(player1, player2, self.db, self.config)
        notations = [m for m in record["move_sequence"].split(",") if m]
        try:
            game.resume(record["battle_id"], notations, record["start_time"])
        except ValueError as error:
            self.output(f"恢复对局失败：{error}")
            return
        result = game.run(self.input, self.output)
        self._after_game(game, result)

    def _view_history(self):
        battles = self.db.list_battles()
        if not battles:
            self.output("暂无历史对局记录。")
            return
        names = self._names()

        def name_of(pid):
            return names.get(pid, pid) if pid else "-"

        self.output("编号 | 类型 | 先手/红方 | 后手/黑方 | 开始时间 | 结束时间 | 步数 | 胜者 | 状态 | 关键走法")
        for b in battles:
            key_moves = b["key_move_sequence"] or ""
            if len(key_moves) > 40:
                key_moves = key_moves[:37] + "..."
            self.output(
                f"{b['battle_id']} | {GAME_TYPE_NAMES.get(b['game_type'], b['game_type'])} | "
                f"{name_of(b['player1_id'])} | {name_of(b['player2_id'])} | "
                f"{_fmt_time(b['start_time'])} | {_fmt_time(b['end_time'])} | {b['total_moves']} | "
                f"{name_of(b['winner_id'])} | {b['status']} | {key_moves or '-'}"
            )

    # ----- configuration -----
    def _config_menu(self):
        while True:
            self._print_menu("玩家管理与系统配置", CONFIG_ITEMS, zero_label="返回")
            choice = self._read_choice(len(CONFIG_ITEMS), allow_zero=True)
            if choice == 0:
                return
            if choice == 1:
                self._create_player()
            elif choice == 2:
                self._delete_player()
            elif choice == 3:
                self._list_players()
            elif choice == 4:
                self._switch_style()
            elif choice == 5:
                self._clear_all_data()

    def _create_player(self):
        name = self.input("请输入玩家名称（1-20 个字符，不可重复）: ")
        player = self.players.create_player(name)
        if player is None:
            self.output(f"创建失败：名称为空、重复或超过长度，或已达到玩家数量上限"
                        f"（{self.config.get_max_player_profiles()}）。")
        else:
            self.output(f"创建成功：{player.name}（编号 {player.player_id}）")

    def _delete_player(self):
        players = self.players.list_players()
        if not players:
            self.output("当前没有玩家。")
            return
        self.output("请选择要删除的玩家：")
        for index, player in enumerate(players, 1):
            self.output(f"{index}. {player.name}（{player.player_id}）")
        self.output("0. 取消")
        choice = self._read_choice(len(players), allow_zero=True)
        if choice == 0:
            return
        player = players[choice - 1]
        if self.players.delete_player(player.player_id):
            self.output(f"已删除玩家 {player.name}。")
        else:
            self.output("删除失败。")

    def _list_players(self):
        players = self.players.list_players()
        if not players:
            self.output("当前没有玩家档案。")
            return
        for player in players:
            self.output(f"{player.player_id} | {player.name}")

    def _switch_style(self):
        self.output(f"当前棋盘样式：{STYLE_LABELS.get(self.config.get_display_style())}")
        self._print_menu("选择棋盘显示样式", [STYLE_LABELS[s] for s in DISPLAY_STYLES], zero_label="取消")
        choice = self._read_choice(len(DISPLAY_STYLES), allow_zero=True)
        if choice == 0:
            return
        style = DISPLAY_STYLES[choice - 1]
        self.config.set_display_style(style)
        self.output(f"棋盘样式已切换为：{STYLE_LABELS[style]}")

    def _clear_all_data(self):
        confirm = self.input("该操作将清空所有对局、玩家与配置数据。输入 YES 确认: ").strip()
        if confirm != "YES":
            self.output("已取消清空操作。")
            return
        self.db.clear_all()
        self.config.reset()
        self.output("系统数据已清空，已恢复默认配置。")

    # ----- analysis -----
    def _analysis_menu(self):
        while True:
            self._print_menu("数据分析中心", ANALYSIS_ITEMS, zero_label="返回")
            choice = self._read_choice(len(ANALYSIS_ITEMS), allow_zero=True)
            if choice == 0:
                return
            if choice == 1:
                self._show_activity()
            elif choice == 2:
                self._show_win_rates()
            elif choice == 3:
                self._show_patterns()
            elif choice == 4:
                self._show_heatmap()
            elif choice == 5:
                self._export_analysis()

    def _show_activity(self):
        ranking = self.analytics.get_activity_ranking(7)
        if not ranking:
            self.output("近7日暂无对局记录。")
            return
        self.output("排名 | 玩家 | 近7日对局数")
        for rank, (name, count) in enumerate(ranking, 1):
            self.output(f"{rank} | {name} | {count}")

    def _show_win_rates(self):
        self._print_menu("统计周期", ["按周", "按月"], zero_label="取消")
        choice = self._read_choice(2, allow_zero=True)
        if choice == 0:
            return
        period = "weekly" if choice == 1 else "monthly"
        ok, game_type = self._select_game_type(allow_all=True)
        if not ok:
            return
        self.output("玩家胜率：")
        for player in self.players.list_players():
            rate = self.analytics.get_win_rate(player.player_id, game_type)
            self.output(f"  {player.name}: {rate * 100:.2f}%")
        stats = self.analytics.get_win_rate_statistics(period, game_type)
        if not stats:
            self.output("暂无已完成对局的统计数据。")
            return
        self.output("周期 | 游戏类型 | 对手等级 | 胜率")
        for s in stats:
            self.output(f"{s['periodValue']} | {GAME_TYPE_NAMES.get(s['gameType'], s['gameType'])} | "
                        f"{s['opponentLevel']} | {s['winRate'] * 100:.2f}%")

    def _show_patterns(self):
        ok, game_type = self._select_game_type(allow_all=False)
        if not ok:
            return
        patterns = self.analytics.mine_move_patterns(game_type, min_support=2, max_length=4)
        if not patterns:
            self.output("数据不足，未挖掘到满足最小支持度的高频走法序列。")
            return
        self.output("序列 | 支持度（对局数）")
        for pattern in patterns[:20]:
            self.output(f"{pattern.sequence} | {pattern.support}")

    def _show_heatmap(self):
        ok, game_type = self._select_game_type(allow_all=False)
        if not ok:
            return
        heatmap = self.analytics.build_opening_heatmap(game_type, opening_moves=6)
        self.output(heatmap.ascii_output)

    def _export_analysis(self):
        self._print_menu("选择导出内容", ["7日对局频率排行", "胜率统计", "高频走法序列"], zero_label="取消")
        choice = self._read_choice(3, allow_zero=True)
        if choice == 0:
            return
        kinds = {1: "activity", 2: "winrate", 3: "patterns"}
        kind = kinds[choice]
        timestamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
        default_path = os.path.join(self.export_dir, f"{kind}_{timestamp}.csv")
        game_type = None
        if choice == 3:
            ok, game_type = self._select_game_type(allow_all=False)
            if not ok:
                return
        raw_path = self.input(f"导出路径（直接回车使用 {default_path}）: ").strip()
        path = raw_path or default_path
        try:
            if choice == 1:
                result = self.analytics.export_activity_csv(path)
            elif choice == 2:
                result = self.analytics.export_win_rate_csv(path, "monthly", None)
            else:
                result = self.analytics.export_pattern_csv(path, game_type)
        except OSError as error:
            self.output(f"导出失败：{error}")
            return
        self.output(f"导出成功：{result}")
