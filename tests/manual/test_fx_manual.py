"""Ручний baseline L11 (крок 1). Пишіть тести тут, асистента не відкривайте.

Модуль під тестом: app/engines/fx.py — функція fx.quote(...).
Очікувані значення беріть із таблиці тарифів app/engines/policy.py,
а не з виводу самої функції.

    fx.quote(amount, from_currency, to_currency, tier, allowance_used_eur=0.0)
    tier: "tier1" | "tier2" | "tier3"
    повертає FxQuote: spread_pct, allowance_applied, gross_amount,
                      spread_amount, final_amount, ...
"""
import pytest

from app.engines import fx


def test_tier1_within_allowance_is_spread_free():
    q = fx.quote(400, "EUR", "USD", "tier1")
    assert q.spread_pct == 0.0
    assert q.final_amount == pytest.approx(400 / 0.92)


def test_tier1_above_allowance_charges_1_5_percent():
    q = fx.quote(600, "EUR", "USD", "tier1")
    assert q.spread_pct == 1.5
    assert q.final_amount == pytest.approx(600 / 0.92 * (1 - 0.015))


def test_tier2_within_allowance_is_spread_free():
    q = fx.quote(800, "EUR", "USD", "tier2")
    assert q.spread_pct == 0.0
    assert q.final_amount == pytest.approx(800 / 0.92)


def test_tier2_above_allowance_charges_0_9_percent():
    q = fx.quote(1200, "EUR", "USD", "tier2")
    assert q.spread_pct == 0.9
    assert q.final_amount == pytest.approx(1200 / 0.92 * (1 - 0.009))


def test_tier3_within_allowance_is_spread_free():
    q = fx.quote(4000, "EUR", "USD", "tier3")
    assert q.spread_pct == 0.0
    assert q.final_amount == pytest.approx(4000 / 0.92)


def test_tier3_above_allowance_charges_0_5_percent():
    q = fx.quote(6000, "EUR", "USD", "tier3")
    assert q.spread_pct == 0.5
    assert q.final_amount == pytest.approx(6000 / 0.92 * (1 - 0.005))
