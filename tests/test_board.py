"""Board 的单元测试：布雷数量、首击安全区、周围雷数、参数校验。"""

import random

import pytest

from src.game.board import Board, CellState


def test_new_board_has_no_mines_and_all_covered():
    """刚创建的棋盘没有雷，所有格子都是未揭开状态。"""
    board = Board(9, 9, 10, random.Random(1))

    assert board.mines_placed is False
    assert board.total_cells == 81
    assert sum(cell.is_mine for row in board.grid for cell in row) == 0
    assert all(cell.state is CellState.COVERED for row in board.grid for cell in row)


def test_mine_count_and_first_click_safety():
    """布雷后雷数准确，且首击格与其 8 邻域绝不落雷。"""
    for seed in range(50):
        board = Board(9, 9, 10, random.Random(seed))
        board.place_mines(4, 4)

        mines = [
            (r, c) for r in range(9) for c in range(9) if board.cell(r, c).is_mine
        ]
        assert len(mines) == 10
        assert board.mines_placed is True
        for r, c in mines:
            assert max(abs(r - 4), abs(c - 4)) > 1, "首击安全区内不应有雷"


def test_first_click_on_corner_keeps_safe_area():
    """角上的首击同样保证 2×2 安全区无雷。"""
    board = Board(9, 9, 10, random.Random(7))
    board.place_mines(0, 0)

    assert sum(cell.is_mine for row in board.grid for cell in row) == 10
    for r in (0, 1):
        for c in (0, 1):
            assert board.cell(r, c).is_mine is False


def test_adjacent_counts_match_brute_force():
    """每个格子的周围雷数应与暴力统计结果一致，雷格恒为 0。"""
    board = Board(9, 9, 10, random.Random(3))
    board.place_mines(4, 4)

    for r in range(9):
        for c in range(9):
            cell = board.cell(r, c)
            if cell.is_mine:
                assert cell.adjacent == 0
            else:
                expected = sum(
                    1
                    for nr, nc in board.neighbors(r, c)
                    if board.cell(nr, nc).is_mine
                )
                assert cell.adjacent == expected


def test_neighbors_and_bounds():
    """角格 3 个邻居、中心格 8 个邻居，越界坐标被过滤。"""
    board = Board(3, 3, 1)

    assert board.in_bounds(0, 0) is True
    assert board.in_bounds(-1, 0) is False
    assert board.in_bounds(3, 0) is False
    assert len(board.neighbors(0, 0)) == 3
    assert len(board.neighbors(1, 1)) == 8
    assert (0, 0) not in board.neighbors(0, 0)


def test_place_mines_twice_raises():
    """重复布雷属于调用方错误，应抛出异常。"""
    board = Board(9, 9, 10, random.Random(1))
    board.place_mines(4, 4)

    with pytest.raises(RuntimeError):
        board.place_mines(4, 4)


def test_too_small_board_cannot_keep_safe_area():
    """3×3 棋盘扣除首击 3×3 安全区后没有候选格，布雷应失败。"""
    board = Board(3, 3, 1, random.Random(1))

    with pytest.raises(ValueError):
        board.place_mines(1, 1)


@pytest.mark.parametrize(
    "rows, cols, mine_count",
    [(0, 9, 1), (9, -1, 1), (9, 9, 0), (9, 9, 81)],
)
def test_invalid_board_arguments(rows, cols, mine_count):
    """非法尺寸或雷数应在构造时被拒绝。"""
    with pytest.raises(ValueError):
        Board(rows, cols, mine_count)
