"""Unit tests for app.engines.fx.

The tests deliberately avoid hard-coding any policy values (currency codes,
tiers, rates, allowances, spreads, fees). Everything is derived dynamically
from ``app.engines.policy`` at test time so the suite stays valid if the
policy configuration changes.
"""
import pytest

from app.engines import fx, policy


CURRENCIES = list(policy.RATES_TO_EUR.keys())
CUR_A, CUR_B = CURRENCIES[0], CURRENCIES[1]
UNKNOWN_CURRENCY = "ZZZ"

TIERS = list(policy.TIERS)
TIER = TIERS[0]
UNKNOWN_TIER = "NOT_A_REAL_TIER"

TRANSFER_TYPES = list(policy.TRANSFER_FEES.keys())
UNKNOWN_TRANSFER_TYPE = "NOT_A_REAL_TRANSFER_TYPE"


def amount_for_eur(currency: str, target_eur: float) -> float:
    """Invert policy.to_eur (assumed linear in amount) to hit a target EUR value."""
    unit_eur = policy.to_eur(1.0, currency)
    return target_eur / unit_eur


# ---------------------------------------------------------------------------
# mid_rate
# ---------------------------------------------------------------------------

def test_mid_rate_known_pair():
    expected = policy.RATES_TO_EUR[CUR_A] / policy.RATES_TO_EUR[CUR_B]
    assert fx.mid_rate(CUR_A, CUR_B) == pytest.approx(expected)


def test_mid_rate_same_currency_is_one():
    assert fx.mid_rate(CUR_A, CUR_A) == pytest.approx(1.0)


def test_mid_rate_is_reciprocal():
    assert fx.mid_rate(CUR_A, CUR_B) * fx.mid_rate(CUR_B, CUR_A) == pytest.approx(1.0)


def test_mid_rate_unknown_from_currency_raises():
    with pytest.raises(ValueError):
        fx.mid_rate(UNKNOWN_CURRENCY, CUR_B)


def test_mid_rate_unknown_to_currency_raises():
    with pytest.raises(ValueError):
        fx.mid_rate(CUR_A, UNKNOWN_CURRENCY)


# ---------------------------------------------------------------------------
# quote - validation
# ---------------------------------------------------------------------------

def test_quote_unknown_tier_raises():
    with pytest.raises(ValueError):
        fx.quote(100.0, CUR_A, CUR_B, UNKNOWN_TIER)


def test_quote_unknown_currency_raises():
    with pytest.raises(ValueError):
        fx.quote(100.0, UNKNOWN_CURRENCY, CUR_B, TIER)


# ---------------------------------------------------------------------------
# quote - allowance behaviour, per tier
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("tier", TIERS)
def test_quote_within_allowance_has_no_spread(tier):
    allowance_total = policy.FX_FREE_MONTHLY_ALLOWANCE_EUR[tier]
    amount = amount_for_eur(CUR_A, allowance_total * 0.1)

    result = fx.quote(amount, CUR_A, CUR_B, tier)

    assert result.allowance_applied is True
    assert result.spread_pct == 0.0
    assert result.spread_amount == pytest.approx(0.0)
    assert result.gross_amount == pytest.approx(amount * fx.mid_rate(CUR_A, CUR_B))
    assert result.final_amount == pytest.approx(result.gross_amount)
    assert result.allowance_total_eur == pytest.approx(allowance_total)
    assert result.allowance_used_before_eur == 0.0


@pytest.mark.parametrize("tier", TIERS)
def test_quote_exceeding_allowance_applies_default_spread(tier):
    allowance_total = policy.FX_FREE_MONTHLY_ALLOWANCE_EUR[tier]
    spread_pct = policy.FX_SPREAD_PCT[tier]
    amount = amount_for_eur(CUR_A, allowance_total + max(allowance_total, 1.0) + 1.0)

    result = fx.quote(amount, CUR_A, CUR_B, tier)

    gross = amount * fx.mid_rate(CUR_A, CUR_B)
    expected_spread_amount = gross * spread_pct / 100.0

    assert result.allowance_applied is False
    assert result.spread_pct == pytest.approx(spread_pct)
    assert result.spread_amount == pytest.approx(expected_spread_amount)
    assert result.final_amount == pytest.approx(gross - expected_spread_amount)


def test_quote_exceeding_allowance_uses_spread_override():
    allowance_total = policy.FX_FREE_MONTHLY_ALLOWANCE_EUR[TIER]
    amount = amount_for_eur(CUR_A, allowance_total + max(allowance_total, 1.0) + 1.0)
    override = 12.34

    result = fx.quote(amount, CUR_A, CUR_B, TIER, spread_pct_override=override)

    gross = amount * fx.mid_rate(CUR_A, CUR_B)
    expected_spread_amount = gross * override / 100.0

    assert result.allowance_applied is False
    assert result.spread_pct == pytest.approx(override)
    assert result.spread_amount == pytest.approx(expected_spread_amount)


def test_quote_within_allowance_ignores_spread_override():
    allowance_total = policy.FX_FREE_MONTHLY_ALLOWANCE_EUR[TIER]
    amount = amount_for_eur(CUR_A, allowance_total * 0.1)

    result = fx.quote(amount, CUR_A, CUR_B, TIER, spread_pct_override=50.0)

    assert result.allowance_applied is True
    assert result.spread_pct == 0.0


def test_quote_allowance_used_before_is_recorded():
    used = 7.5
    result = fx.quote(1.0, CUR_A, CUR_B, TIER, allowance_used_eur=used)
    assert result.allowance_used_before_eur == used


# ---------------------------------------------------------------------------
# quote - partial_allowance behaviour
# ---------------------------------------------------------------------------

def test_quote_partial_allowance_within_allowance_behaves_like_normal():
    allowance_total = policy.FX_FREE_MONTHLY_ALLOWANCE_EUR[TIER]
    amount = amount_for_eur(CUR_A, allowance_total * 0.1)

    result = fx.quote(amount, CUR_A, CUR_B, TIER, partial_allowance=True)

    assert result.allowance_applied is True
    assert result.spread_pct == 0.0
    assert result.spread_amount == pytest.approx(0.0)


def test_quote_partial_allowance_charges_only_excess_share():
    allowance_total = policy.FX_FREE_MONTHLY_ALLOWANCE_EUR[TIER]
    spread_pct = policy.FX_SPREAD_PCT[TIER]
    used = allowance_total * 0.5
    amount = amount_for_eur(CUR_A, max(allowance_total, 1.0))

    result = fx.quote(
        amount, CUR_A, CUR_B, TIER,
        allowance_used_eur=used, partial_allowance=True,
    )

    amount_eur = policy.to_eur(amount, CUR_A)
    remaining_eur = max(0.0, allowance_total - used)
    charged_eur = max(0.0, amount_eur - remaining_eur)
    charged_share = charged_eur / amount_eur if amount_eur else 0.0
    gross = amount * fx.mid_rate(CUR_A, CUR_B)
    expected_spread_amount = gross * charged_share * spread_pct / 100.0

    assert result.allowance_applied is False
    assert 0.0 < charged_share < 1.0
    assert result.spread_amount == pytest.approx(expected_spread_amount)
    assert result.final_amount == pytest.approx(gross - expected_spread_amount)


def test_quote_partial_allowance_zero_amount_does_not_divide_by_zero():
    allowance_total = policy.FX_FREE_MONTHLY_ALLOWANCE_EUR[TIER]
    used = allowance_total + 1.0  # allowance already exhausted

    result = fx.quote(
        0.0, CUR_A, CUR_B, TIER,
        allowance_used_eur=used, partial_allowance=True,
    )

    assert result.allowance_applied is False
    assert result.gross_amount == 0.0
    assert result.spread_amount == pytest.approx(0.0)
    assert result.final_amount == pytest.approx(0.0)


# ---------------------------------------------------------------------------
# transfer_fee
# ---------------------------------------------------------------------------

def test_transfer_fee_unknown_type_raises():
    with pytest.raises(ValueError):
        fx.transfer_fee(100.0, UNKNOWN_TRANSFER_TYPE)


@pytest.mark.parametrize("transfer_type", TRANSFER_TYPES)
def test_transfer_fee_known_type(transfer_type):
    flat, pct = policy.TRANSFER_FEES[transfer_type]
    amount_eur = 250.0

    result = fx.transfer_fee(amount_eur, transfer_type)

    expected_fee = round(flat + amount_eur * pct / 100.0, 2)
    assert result == {
        "transfer_type": transfer_type,
        "amount_eur": amount_eur,
        "flat_fee_eur": flat,
        "percent_fee": pct,
        "total_fee_eur": expected_fee,
    }


def test_transfer_fee_zero_amount_charges_only_flat_fee():
    transfer_type = TRANSFER_TYPES[0]
    flat, _pct = policy.TRANSFER_FEES[transfer_type]

    result = fx.transfer_fee(0.0, transfer_type)

    assert result["total_fee_eur"] == pytest.approx(round(flat, 2))


# ---------------------------------------------------------------------------
# FxQuote.as_dict
# ---------------------------------------------------------------------------

def test_fxquote_as_dict_rounds_floats_but_not_other_types():
    q = fx.FxQuote(
        from_currency=CUR_A,
        to_currency=CUR_B,
        amount=1.0,
        mid_rate=1.0 / 3.0,
        tier=TIER,
        spread_pct=0.123456789,
        allowance_total_eur=100.0,
        allowance_used_before_eur=0.0,
        allowance_applied=True,
        gross_amount=0.3333333333,
        spread_amount=0.0,
        final_amount=0.3333333333,
    )

    d = q.as_dict()

    assert d["mid_rate"] == round(1.0 / 3.0, 6)
    assert d["spread_pct"] == round(0.123456789, 6)
    assert d["gross_amount"] == round(0.3333333333, 6)
    assert d["final_amount"] == round(0.3333333333, 6)
    assert d["from_currency"] == CUR_A
    assert d["to_currency"] == CUR_B
    assert d["tier"] == TIER
    assert d["allowance_applied"] is True


def test_quote_result_as_dict_roundtrips_fields():
    result = fx.quote(1.0, CUR_A, CUR_B, TIER)
    d = result.as_dict()

    assert d["from_currency"] == CUR_A
    assert d["to_currency"] == CUR_B
    assert d["tier"] == TIER
    assert isinstance(d["mid_rate"], float)
    assert d["mid_rate"] == round(result.mid_rate, 6)
