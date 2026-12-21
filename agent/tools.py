import json

from langchain_core.tools import tool

from services.mock_booking import (
    get_bookings,
    get_decision_history,
    get_user_profile,
)


@tool
def read_bookings() -> str:
    """사용자의 현재 확정된 항공권 및 숙소 예약 목록(가격, 취소 수수료, 무료취소 마감일, 상태)을 조회합니다."""
    return json.dumps(get_bookings(), ensure_ascii=False, indent=2)


@tool
def read_user_profile() -> str:
    """사용자의 여행 선호 조건(최소 순이익 기준, 경유 허용 여부, 조식 필수 여부, 선호 지역 등)을 조회합니다."""
    return json.dumps(get_user_profile(), ensure_ascii=False, indent=2)


@tool
def read_decision_history() -> str:
    """과거 에이전트 판단 및 사용자의 승인·거절 이력을 조회하여 중복 특가나 기처리 건을 확인합니다."""
    return json.dumps(get_decision_history(), ensure_ascii=False, indent=2)


@tool
def calculate_switch_net_gain(
    existing_price_krw: int,
    new_price_krw: int,
    cancellation_fee_krw: int,
) -> str:
    """기존 예약 가격, 신규 특가 가격, 현재 취소 수수료를 바탕으로 갈아타기 시 실제 순이익(KRW)을 계산합니다."""
    gross_saving = existing_price_krw - new_price_krw
    net_gain = gross_saving - cancellation_fee_krw
    return json.dumps(
        {
            "existing_price_krw": existing_price_krw,
            "new_price_krw": new_price_krw,
            "gross_saving_krw": gross_saving,
            "cancellation_fee_krw": cancellation_fee_krw,
            "net_gain_krw": net_gain,
            "is_profitable": net_gain > 0,
        },
        ensure_ascii=False,
    )


REBOOK_TOOLS = [
    read_bookings,
    read_user_profile,
    read_decision_history,
    calculate_switch_net_gain,
]
