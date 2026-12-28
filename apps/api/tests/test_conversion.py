from decimal import Decimal as D

from app.money.conversion import lbp_to_usd, total_in_usd, usd_to_lbp

RATE = D("89500.0000")


def test_the_example_in_the_plan() -> None:
    assert lbp_to_usd(D("44750000"), RATE) == D("500.00")
    assert usd_to_lbp(D("500.00"), RATE) == D("44750000")


def test_half_a_cent_and_half_a_lira_round_up() -> None:
    assert lbp_to_usd(D("1"), D("200")) == D("0.01")  # 0.005; banker's rounding would give 0.00
    assert usd_to_lbp(D("0.01"), D("50")) == D("1")  # 0.5; banker's rounding would give 0


def test_a_total_is_rounded_once() -> None:
    thirds = [(D("1"), D("3"))] * 3  # 0.33 + 0.33 + 0.33 would be 0.99
    assert total_in_usd(D("0.00"), thirds) == D("1.00")
    assert total_in_usd(D("10.00"), []) == D("10.00")
