"""R-01: ручне переписування G-15 — нульова сума з частковим лімітом."""

import pytest
from app.engines import fx


def test_partial_allowance_zero_amount_does_not_divide_by_zero():
    used = 100000.0

    result = fx.quote(
        amount=0.0,
        from_currency="EUR",
        to_currency="USD",
        tier="tier1",
        allowance_used_eur=used,
        partial_allowance=True,
    )

    assert result.allowance_applied is False
    assert result.allowance_used_before_eur == used
    assert result.gross_amount == 0.0
    assert result.spread_amount == pytest.approx(0.0)
    assert result.final_amount == pytest.approx(0.0)
