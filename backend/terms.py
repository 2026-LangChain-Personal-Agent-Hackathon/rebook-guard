"""Conservative checks on explicit Korean hotel terms before model review."""

import re
from datetime import date


def refundable_deposit(text):
    """Recognize only a separate, fully refundable, per-stay card hold."""
    clauses = [
        part.strip()
        for part in re.split(r"[.\n;]", text)
        if re.search(r"보증금|예치금|가승인|security deposit", part, re.IGNORECASE)
    ]
    if not clauses:
        return 0
    source = " ".join(clauses).replace(",", "")
    if re.fullmatch(r"(?:보증금|예치금)\s*없음", source):
        return 0
    # A later qualification can omit the word "deposit" entirely.
    # Keep the full document for exceptions, but extract amounts only from
    # deposit clauses. A separate room price must not be treated as a hold.
    exception = re.search(
        r"차감|공제|몰수|미반환|미환급|반환\s*제외|"
        r"(?:반환|환급|해제).{0,12}(?:불가|않|보장되지|보류|제한)|"
        r"(?:일부|조건부).{0,8}(?:반환|환급|해제)|"
        r"(?:파손|오염|객실\s*점검|손상).{0,16}(?:경우|따라|시\b|청구|제외)",
        text,
    )
    if exception and re.search(r"전액\s*(반환|환급|해제|돌려)", source):
        raise ValueError(
            "전액 반환 안내와 보증금 차감·반환 제한 조항이 충돌해요. 예외 조건이 확인될 때까지 보류합니다."
        )
    amounts = re.findall(r"(?<![\d.])(\d+)\s*원", source)
    if (
        exception
        or len(amounts) != 1
        or int(amounts[0]) <= 0
        or not re.search(r"별도|표시가 외|추가 가승인", source)
        or not re.search(r"예약당|예약 건당|숙박 전체|객실당 1회", source)
        or not re.search(r"전액\s*(반환|환급|해제|돌려)", source)
        or re.search(
            r"불가|미반환|공제|차감|일부|조건부|반환되지|해제되지|환급되지|포함|경우|않|제외|마다|박당|인당|이상|최대|최소|부터|선택|희망|변동|수수료|청소비|관리비|시설비|이용료",
            source,
        )
    ):
        raise ValueError("보증금의 예약당 총액과 전액 반환 조건을 확인해 주세요.")
    return int(amounts[0])


def refund_conflict(text, refundable):
    if not refundable and not re.search(r"무료\s*취소|전액\s*환불", text):
        return False
    for clause in re.split(r"[.\n;]", text):
        if re.search(
            r"(?:마감|기한|종료|체크인|시각)\s*(?:후|이후)|[0-9]시부터", clause
        ) and not re.search(r"즉시|기한 내|결제 순간", clause):
            continue
        if re.search(
            r"환불\s*불가|취소\s*불가|non[- ]?refundable|위약금.{0,12}(징수|부과)|반환.{0,8}제외|취소.{0,25}공제|환급.{0,6}불가|"
            r"(?:숙박비|예약금|결제액|요금).{0,18}(?:돌려드리|돌려주|반환하|환불하)지\s*않|"
            r"no refunds? (?:are |will be )?(?:issued|allowed|given)",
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
    try:
        deposit = refundable_deposit(text)
    except ValueError as exc:
        result.update(hold=str(exc), items=[{"source": text}])
        return result
    if deposit:
        if offer.get("extra") is None or offer["extra"] == deposit:
            result.update(
                hold="보증금과 다른 추가 요금이 겹치는지 확인해 주세요.",
                items=[{"source": text}],
            )
            return result
        result["deposit"] = deposit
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
        if deposit and re.search(r"보증금|예치금|가승인", line):
            continue
        at_property = re.search(r"현장|체크인\s*(?:시|때)|도착\s*(?:시|후)", line)
        required = re.search(r"필수|의무|반드시|납부해야|결제해야", line)
        if not (at_property and required):
            continue
        if re.search(r"(?:추가 비용|결제|요금)\s*없음", line) and not re.search(
            r"\d+원", line
        ):
            continue
        amounts = re.findall(r"([0-9]+)\s*원", line.replace(",", ""))
        unit_text = re.sub(
            r"(?:투숙객당|인당|1인당|1인)\s*(?:매일|매박|1박당|하루당|박당)", "1인 1박당", line)
        units = [
            u for u in ("1인 1박당", "객실 1박당", "숙박 전체", "1인당") if u in unit_text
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
