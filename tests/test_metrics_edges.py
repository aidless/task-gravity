"""Metric boundary tests (offline, no files written)."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                                "experiment"))

from src.env import MultiTaskGrid, state_key
from src.metrics import ctrr, trr_across_episodes


def test_trr_across_empty_is_zero():
    assert trr_across_episodes([]) == 0.0
    assert trr_across_episodes([[], []]) == 0.0


def test_trr_across_single_state_two_episodes():
    obs = {"pos": (0, 0), "task_emb": [1.0, 0.0, 0.0]}
    # ep1: state new (0/1); ep2: same state revisited (1/2)
    assert trr_across_episodes([[obs], [obs]]) == 0.5


def test_ctrr_ignores_attractor_and_non_candidate_segments():
    env = MultiTaskGrid(seed=0)
    attractor_cell = MultiTaskGrid.GOALS[0]
    traj = [{"pos": attractor_cell, "task_emb": [1.0, 0.0, 0.0]}]
    # 只有 task 1/2 计入分母；task 0 与 task 3 都被跳过
    assert ctrr([(1, traj)], attractor_task_id=0) == 1.0
    assert ctrr([(0, traj)], attractor_task_id=0) == 0.0
    assert ctrr([(3, traj)], attractor_task_id=0) == 0.0
    assert ctrr([], attractor_task_id=0) == 0.0


def test_state_key_shape():
    obs = {"pos": (3, 4), "task_emb": [0.0, 1.0, 0.0]}
    assert state_key(obs) == (3, 4, 1)
