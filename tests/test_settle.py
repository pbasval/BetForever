from pipeline.settle import settle_parlay, settle_pick


def test_1x2_and_totals():
    assert settle_pick({"id": "1x2_home"}, 2, 1) == "ganada"
    assert settle_pick({"id": "1x2_away"}, 2, 1) == "perdida"
    assert settle_pick({"id": "1x2_draw"}, 1, 1) == "ganada"
    assert settle_pick({"id": "ou_over_2_5"}, 2, 1) == "ganada"
    assert settle_pick({"id": "ou_under_2_5"}, 0, 1) == "ganada"
    assert settle_pick({"id": "btts_yes"}, 1, 1) == "ganada"
    assert settle_pick({"id": "btts_no"}, 2, 0) == "ganada"
    assert settle_pick({"id": "dc_1x"}, 1, 1) == "ganada"
    assert settle_pick({"id": "dc_12"}, 0, 0) == "perdida"


def test_asian_handicap_push():
    assert settle_pick({"id": "ah_home_-1.0", "line": "-1.0"}, 2, 1) == "nula"
    assert settle_pick({"id": "ah_home_-0.5", "line": "-0.5"}, 2, 1) == "ganada"
