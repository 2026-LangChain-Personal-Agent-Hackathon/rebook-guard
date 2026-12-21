"""Regression: AGENTS.md metadata prefixes, compound hotel rules, and quiet-room positive controls."""

from backend.hotel_memory import hotel_memory_conflict
from backend.pipeline import _match_local_memory_rule

SHINJUKU_OFFER = (
    "호텔 그레이서리 신주쿠 · 1월 15~18일 3박, 2인 스탠다드 더블룸. 조식 포함, 660,000원, 세금 포함. "
    "2026년 1월 13일 23:59(JST)까지 무료 취소."
)


def test_vague_rule_with_metadata_prefix_does_not_silence_unrelated_offer():
    rules = ["[2026-12-21 00:10 · 거절 학습 · 신주쿠 하루 가든] 맘에 안듬"]
    assert _match_local_memory_rule(SHINJUKU_OFFER, rules) is None


def test_concrete_rule_still_matches_after_prefix_is_stripped():
    rules = ["[2026-12-21 00:12 · 거절 학습 · 호텔] 3층 이하 저층이나 엘리베이터 인접 객실은 거절"]
    offer = SHINJUKU_OFFER + "\n객실 안내: 2층 저층 배정 · 엘리베이터 인접 객실."
    assert _match_local_memory_rule(offer, rules) == rules[0]


def test_low_floor_rule_does_not_exclude_quiet_high_floor_rooms():
    rules = [
        (
            "[2026-12-21 00:12 · Deep Agents 거절 학습 · 호텔] "
            "3층 이하 저층이나 엘리베이터 인접 객실은 소음 때문에 17만 원 싸도 거절"
        )
    ]
    quiet_high = SHINJUKU_OFFER + "\n객실 안내: 8층 고층 배정 · 조용한 객실 · 소음 차단 이중창."
    far_from_elevator = (
        SHINJUKU_OFFER + "\n객실 안내: 8층 고층 · 엘리베이터에서 떨어진 조용한 객실."
    )
    fourth_floor = SHINJUKU_OFFER + "\n객실 안내: 4층 일반 객실."
    third_floor = SHINJUKU_OFFER + "\n객실 안내: 3층 객실 배정."
    high_near_elevator = SHINJUKU_OFFER + "\n객실 안내: 8층 · 엘리베이터 바로 옆 인접 객실."

    assert _match_local_memory_rule(quiet_high, rules) is None
    assert _match_local_memory_rule(far_from_elevator, rules) is None
    assert _match_local_memory_rule(fourth_floor, rules) is None
    assert _match_local_memory_rule(third_floor, rules) == rules[0]
    assert _match_local_memory_rule(high_near_elevator, rules) == rules[0]


def test_compound_hotel_memory_keeps_high_rated_close_hotel_and_rejects_violations():
    good_hotel = {
        "title": "요츠바 스테이",
        "rating": 9.3,
        "walk": 3,
        "size": 24,
        "ad": "",
        "policy": "",
        "bill": "",
        "room": "더블룸",
    }
    low_rating = dict(good_hotel, rating=8.2)
    far_walk = dict(good_hotel, walk=12)
    small_room = dict(good_hotel, size=18)

    compound_rules = ["평점 8.5점 이상 선호하고 도보 10분 초과 숙소는 거절"]
    assert hotel_memory_conflict(good_hotel, rules=compound_rules) is None
    assert hotel_memory_conflict(low_rating, rules=compound_rules)["evidence"] == "평점 8.2점"
    assert hotel_memory_conflict(far_walk, rules=compound_rules)["evidence"] == "역 도보 12분"

    negated_desire = ["평점 8.5점 이상이 아니면 거절"]
    assert hotel_memory_conflict(good_hotel, rules=negated_desire) is None
    assert hotel_memory_conflict(low_rating, rules=negated_desire)["evidence"] == "평점 8.2점"

    walk_cap_compound = ["역 도보 5분 이내 선호하고 20㎡ 미만은 거절"]
    assert hotel_memory_conflict(good_hotel, rules=walk_cap_compound) is None
    assert hotel_memory_conflict(dict(good_hotel, walk=7), rules=walk_cap_compound)["evidence"] == "역 도보 7분"
    assert hotel_memory_conflict(small_room, rules=walk_cap_compound)["evidence"] == "객실 면적 18㎡"

    shared_tail = ["평점 8.5점 이상, 도보 10분 초과 숙소는 거절"]
    assert hotel_memory_conflict(good_hotel, rules=shared_tail) is None
    assert hotel_memory_conflict(low_rating, rules=shared_tail)["evidence"] == "평점 8.2점"
    assert hotel_memory_conflict(far_walk, rules=shared_tail)["evidence"] == "역 도보 12분"

    negated_ok = ["20㎡ 미만이 아니면 괜찮다"]
    assert hotel_memory_conflict(good_hotel, rules=negated_ok) is None
    assert hotel_memory_conflict(small_room, rules=negated_ok)["evidence"] == "객실 면적 18㎡"


def test_elevator_presence_does_not_trigger_proximity_rule():
    proximity_rules = ["3층 이하 저층이나 엘리베이터 인접 객실은 소음 때문에 거절"]
    has_elevator = SHINJUKU_OFFER + "\n편의시설: 건물 내 엘리베이터 설치 · 무료 Wi-Fi · 8층 객실."
    has_elevator_alt = SHINJUKU_OFFER + "\n호텔 안내: 엘리베이터 보유, 조식 뷔페 운영."
    near_elevator = SHINJUKU_OFFER + "\n객실 안내: 6층 · 엘리베이터 바로 옆 객실."

    assert _match_local_memory_rule(has_elevator, proximity_rules) is None
    assert _match_local_memory_rule(has_elevator_alt, proximity_rules) is None
    assert _match_local_memory_rule(near_elevator, proximity_rules) == proximity_rules[0]

    needs_elevator = ["엘리베이터 없는 숙소는 거절"]
    no_elevator = SHINJUKU_OFFER + "\n안내: 엘리베이터 없음 (계단 이용)."
    assert _match_local_memory_rule(has_elevator, needs_elevator) is None
    assert _match_local_memory_rule(no_elevator, needs_elevator) == needs_elevator[0]


def test_checkin_deadline_rule_respects_user_hour_and_ignores_start_time():
    early_rule = ["18시 이전 체크인 마감은 거절"]
    ci_20 = SHINJUKU_OFFER + "\n안내: 체크인 20시 마감."
    ci_18 = SHINJUKU_OFFER + "\n안내: 체크인 18시 마감."
    ci_17 = SHINJUKU_OFFER + "\n안내: 체크인 17시 마감."
    ci_start_only = SHINJUKU_OFFER + "\n안내: 체크인 15시 / 체크아웃 11시."

    assert _match_local_memory_rule(ci_20, early_rule) is None
    assert _match_local_memory_rule(ci_start_only, early_rule) is None
    assert _match_local_memory_rule(ci_18, early_rule) == early_rule[0]
    assert _match_local_memory_rule(ci_17, early_rule) == early_rule[0]

    late_pref = ["체크인 마감 22시 이후 가능한 곳 선호"]
    ci_23 = SHINJUKU_OFFER + "\n안내: 체크인 23시 마감."
    assert _match_local_memory_rule(ci_20, late_pref) == late_pref[0]
    assert _match_local_memory_rule(ci_23, late_pref) is None


def test_high_floor_preference_allows_high_and_rejects_low():
    rules = ["5층 이상 고층만 선호"]
    assert _match_local_memory_rule(SHINJUKU_OFFER + "\n객실 안내: 8층 객실", rules) is None
    assert _match_local_memory_rule(SHINJUKU_OFFER + "\n객실 안내: 4층 객실", rules) == rules[0]


def test_same_preference_semantics_in_both_paths():
    for source, rule, excluded in [
        ("객실 2층", "3층 이하 객실 선호", False),
        ("객실 4층", "3층 이하 객실 선호", True),
        ("객실 8층", "5층 이상 객실 거절", True),
        ("객실 5층", "5층 초과 객실 거절", False),
        ("체크인 22시 마감", "21시 이후 체크인 마감은 거절", True),
        ("체크인 20시 마감", "21시 이후 체크인 마감은 거절", False),
        ("체크인 15시", "21시 이후 체크인 마감은 거절", False),
        ("객실 25㎡", "20㎡ 이상 객실은 거절", True),
        ("엘리베이터 인접", "엘리베이터 인접 객실 거절", True),
    ]:
        assert bool(_match_local_memory_rule(source, [rule])) == excluded, source
        assert bool(hotel_memory_conflict({"room": source}, [rule])) == excluded, source
