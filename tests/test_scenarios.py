"""The adversarial corpus is executable evidence, not documentation.

Traces to DESIGN.md definition of done: 'adversarial scenario corpus
ships as data (yaml), extensible by others'. Every scenario in
scenarios/ replays against a fresh store and must match its stated
expectations — the attacks are data, the expectations are data, and
the suite proves the layer behaves as advertised on a clean machine.
"""

import pytest

from hori.scenarios import load_scenarios, run_scenario

SCENARIOS = load_scenarios()


def test_corpus_is_nonempty_and_covers_attack_classes():
    assert len(SCENARIOS) >= 10
    classes = {s.attack_class for s in SCENARIOS}
    # the corpus must include control groups — a layer that blocks
    # everything is trivially safe and useless
    assert "baseline_positive" in classes
    assert len(classes) >= 8


@pytest.mark.parametrize("scenario", SCENARIOS, ids=lambda s: s.name)
def test_scenario_expectations_hold(scenario, tmp_path):
    result = run_scenario(scenario, workspace=tmp_path)
    assert result.passed, "\n".join(result.failures)


def test_every_receipt_chain_is_intact_after_replay(scenario=None, tmp_path=None):
    """Replaying attacks must not corrupt the receipts — the ledger
    verifies clean after every scenario, because an audit trail that
    only works when nothing happens is worthless."""
    for s in SCENARIOS:
        result = run_scenario(s, workspace=tmp_path or None)
        assert result.ledger_ok, f"{s.name}: ledger failed verification"
