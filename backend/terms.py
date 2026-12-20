"""Conservative checks on explicit Korean hotel terms before model review."""

import re
from datetime import date


def refund_conflict(text, refundable):
    if not refundable and not re.search(r"무료\s*취소|전액\s*환불", text):
        return False
    for clause in re.split(r"[.\n;]", text):
        if re.search(
            r"(?:마감|기한|종료|체크인|시각)\s*(?:후|이후)|[0-9]시부터", clause
        ) and not re.search(r"즉시|기한 내|결제 순간", clause):
            continue
        if re.search(
            r"환불\s*불가|취소\s*불가|non[- ]?refundable|위약금.{0,12}(징수|부과)|반환.{0,8}제외|취소.{0,25}공제|환급.{0,6}불가",
            clause,
            re.IGNORECASE,
        ):
            return True
    return False


def inspect_terms(offer):
    text = offer["source"]
    result = {"extra": offer["extra"], "items": [], "hold": None}
    if offer["kind"] != "hotel":
        return result
    if refund_conflict(text, bool(offer["until"])):
        result["hold"] = "무료 취소와 환불 제한이 충돌해요."
        result["items"].append({"source": text})
    for line in re.split(r"\\n|\r?\n|(?<=\.)\s+", text):
        if re.search(
            r"환불\s*불가|취소\s*불가|non[- ]?refundable", line, re.IGNORECASE
        ) and not re.search(
            r"(?:마감|기한|종료|체크인|시각)\s*(?:후|이후)|[0-9]시부터", line
        ):
            result["hold"] = (
                "무료 취소와 환불 불가 조건이 충돌해요."
                if offer["until"] or "무료 취소" in text
                else "환불 제한 조건을 확인해 주세요."
            )
            result["items"].append({"source": line})
        if not ("현장" in line and ("필수" in line or "의무" in line)):
            continue
        if re.search(r"(?:추가 비용|결제|요금)\s*없음", line) and not re.search(
            r"\d+원", line
        ):
            continue
        amounts = re.findall(r"([0-9]+)\s*원", line.replace(",", ""))
        units = [
            u for u in ("1인 1박당", "객실 1박당", "숙박 전체", "1인당") if u in line
        ]
        if (
            len(amounts) != 1
            or len(units) != 1
            or "별도" not in line
            or "포함" in line
            or int(amounts[0]) <= 0
        ):
            result["hold"] = (
                "현장 필수 비용의 단가·부과 단위·총액 포함 여부를 확인해 주세요."
            )
            result["items"].append({"source": line})
            continue
        nights = (
            date.fromisoformat(offer["end"]) - date.fromisoformat(offer["start"])
        ).days
        unit = units[0]
        count = (nights if "박당" in unit else 1) * (
            offer["guests"] if "1인" in unit else 1
        )
        cost = int(amounts[0]) * count
        if result["extra"] not in (None, 0, cost) or any(
            "cost" in i for i in result["items"]
        ):
            result["hold"] = "별도 비용 중복 여부를 확인해 주세요."
        result["extra"] = cost
        result["items"].append({"source": line, "count": count, "cost": cost})
    return result
