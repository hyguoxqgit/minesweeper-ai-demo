"""Game 的单元测试：首击、BFS 展开、插旗、胜负与状态锁定。"""

import random

from src.game.board import CellState
from src.game.game import Game, GameState


def _mine_positions(game: Game) -> list[tuple[int, int]]:
    """取出当前盘面上所有地雷的坐标。"""
    return [
        (r, c)
        for r in range(game.board.rows)
        for c in range(game.board.cols)
        if game.board.cell(r, c).is_mine
    ]


def test_first_click_is_safe_and_starts_game():
    """首击不踩雷，盘面此时才布雷，状态从 READY 变为 PLAYING。"""
    game = Game(9, 9, 10, random.Random(0))
    assert game.state is GameState.READY
    assert game.board.mines_placed is False

    result = game.reveal(4, 4)

    assert result.hit_mine is False
    assert (4, 4) in result.revealed
    assert game.board.cell(4, 4).state is CellState.REVEALED
    assert game.board.mines_placed is True
    assert game.state is GameState.PLAYING
    assert len(_mine_positions(game)) == 10
    for r in range(3, 6):
        for c in range(3, 6):
            assert game.board.cell(r, c).is_mine is False


def test_bfs_expands_zero_region():
    """被揭开的 0 格，其 8 邻域都必须同时被揭开。"""
    game = Game(9, 9, 10, random.Random(0))
    result = game.reveal(4, 4)

    for r, c in result.revealed:
        if game.board.cell(r, c).adjacent == 0:
            for nr, nc in game.board.neighbors(r, c):
                assert game.board.cell(nr, nc).state is CellState.REVEALED


def test_flag_blocks_bfs_expansion():
    """位于 0 扩展区内的插旗格不会被 BFS 连带揭开。"""
    game = Game(9, 9, 10, random.Random(0))

    # (3, 3) 在首击 3×3 安全区内，必为非雷格；seed=0 时 (4, 4) 的周围雷数为 0
    game.toggle_flag(3, 3)
    result = game.reveal(4, 4)

    assert game.board.cell(4, 4).adjacent == 0
    assert (3, 3) not in result.revealed
    assert game.board.cell(3, 3).state is CellState.FLAGGED


def test_flag_toggle_and_remaining_mines():
    """右键插旗 / 取消旗，剩余雷数随插旗数变化，且可出现负数。"""
    game = Game(9, 9, 10, random.Random(1))

    assert game.toggle_flag(0, 0) is True
    assert game.board.cell(0, 0).state is CellState.FLAGGED
    assert game.remaining_mines == 9

    assert game.toggle_flag(0, 0) is True
    assert game.board.cell(0, 0).state is CellState.COVERED
    assert game.remaining_mines == 10


def test_flagged_cell_cannot_be_revealed():
    """已插旗的格子左键无效，旗子保持原样。"""
    game = Game(9, 9, 10, random.Random(1))
    game.toggle_flag(2, 2)

    result = game.reveal(2, 2)

    assert result.revealed == []
    assert result.hit_mine is False
    assert game.board.cell(2, 2).state is CellState.FLAGGED
    assert game.state is GameState.READY


def test_reveal_mine_loses_and_locks_board():
    """踩雷后进入 LOST，踩中的雷被揭开，之后所有操作失效。"""
    game = Game(9, 9, 10, random.Random(2))
    game.reveal(4, 4)
    mine = _mine_positions(game)[0]

    result = game.reveal(*mine)

    assert result.hit_mine is True
    assert game.state is GameState.LOST
    assert game.board.cell(*mine).state is CellState.REVEALED

    # 结束后不再接受揭开与插旗
    assert game.reveal(0, 0).revealed == []
    assert game.toggle_flag(0, 0) is False


def test_win_when_all_non_mines_revealed():
    """揭开所有非雷格即胜利，剩余雷自动补旗，之后棋盘锁定。"""
    game = Game(9, 9, 10, random.Random(4))
    game.reveal(4, 4)

    for r in range(9):
        for c in range(9):
            if not game.board.cell(r, c).is_mine:
                game.reveal(r, c)

    assert game.state is GameState.WON
    assert game.revealed_count == 81 - 10
    assert game.remaining_mines == 0
    assert all(
        game.board.cell(r, c).state is CellState.FLAGGED for r, c in _mine_positions(game)
    )

    # 胜利后再点地雷不应触发失败
    mine = _mine_positions(game)[0]
    result = game.reveal(*mine)
    assert result.hit_mine is False
    assert game.state is GameState.WON


def test_out_of_bounds_and_repeated_reveal_are_noops():
    """越界坐标与重复揭开都不改变盘面。"""
    game = Game(9, 9, 10, random.Random(5))

    assert game.reveal(-1, 0).revealed == []
    assert game.reveal(9, 0).revealed == []
    assert game.state is GameState.READY

    game.reveal(4, 4)
    repeated = game.reveal(4, 4)
    assert repeated.revealed == []
    assert game.board.cell(4, 4).state is CellState.REVEALED


def _find_revealed_number(game: Game) -> tuple[int, int] | None:
    """找一个已揭开、周围有雷、且还有未揭开非雷邻格的数字格（chord 目标格）。"""
    for r in range(game.board.rows):
        for c in range(game.board.cols):
            cell = game.board.cell(r, c)
            if cell.state is not CellState.REVEALED or cell.adjacent == 0:
                continue
            for nr, nc in game.board.neighbors(r, c):
                neighbor = game.board.cell(nr, nc)
                if neighbor.state is CellState.COVERED and not neighbor.is_mine:
                    return r, c
    return None


def _find_one_mine_number_cell(game: Game) -> tuple[int, int] | None:
    """找一个周围只有 1 颗雷、且存在未揭开非雷邻格的数字格。"""
    for r in range(game.board.rows):
        for c in range(game.board.cols):
            cell = game.board.cell(r, c)
            if cell.state is not CellState.REVEALED or cell.adjacent != 1:
                continue
            for nr, nc in game.board.neighbors(r, c):
                neighbor = game.board.cell(nr, nc)
                if neighbor.state is CellState.COVERED and not neighbor.is_mine:
                    return r, c
    return None


def test_chord_reveals_remaining_neighbors_when_flags_match():
    """旗数与数字一致时，chord 揭开所有未插旗的邻格。"""
    game = Game(9, 9, 10, random.Random(0))
    game.reveal(4, 4)
    target = _find_revealed_number(game)
    assert target is not None

    row, col = target
    for nr, nc in game.board.neighbors(row, col):
        if game.board.cell(nr, nc).is_mine:
            assert game.toggle_flag(nr, nc) is True

    result = game.chord(row, col)

    assert result.hit_mine is False
    assert result.revealed, "chord 应揭开至少一个邻格"
    for nr, nc in game.board.neighbors(row, col):
        cell = game.board.cell(nr, nc)
        if cell.is_mine:
            assert cell.state is CellState.FLAGGED
        else:
            assert cell.state is CellState.REVEALED


def test_chord_needs_matching_flag_count():
    """旗数不匹配时 chord 不产生任何变化。"""
    game = Game(9, 9, 10, random.Random(0))
    game.reveal(4, 4)
    target = _find_revealed_number(game)
    assert target is not None

    result = game.chord(*target)

    assert result.revealed == []
    assert result.hit_mine is False
    assert game.state is GameState.PLAYING


def test_chord_ignores_covered_or_empty_cell():
    """未揭开的格子、0 格都不能触发 chord。"""
    game = Game(9, 9, 10, random.Random(0))

    assert game.chord(0, 0).revealed == []
    assert game.state is GameState.READY

    game.reveal(4, 4)
    assert game.board.cell(4, 4).adjacent == 0
    assert game.chord(4, 4).revealed == []


def test_chord_with_wrong_flag_hits_mine():
    """旗子插错位置时，chord 会揭开真正的地雷并判负。"""
    target = None
    for seed in range(30):
        game = Game(9, 9, 10, random.Random(seed))
        game.reveal(4, 4)
        target = _find_one_mine_number_cell(game)
        if target is not None:
            break
    assert target is not None

    row, col = target
    wrong = next(
        (nr, nc)
        for nr, nc in game.board.neighbors(row, col)
        if game.board.cell(nr, nc).state is CellState.COVERED
        and not game.board.cell(nr, nc).is_mine
    )
    game.toggle_flag(*wrong)

    result = game.chord(row, col)

    assert result.hit_mine is True
    assert game.state is GameState.LOST
