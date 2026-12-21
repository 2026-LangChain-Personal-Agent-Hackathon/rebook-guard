"""Apply learned hotel preferences only when candidate evidence is available."""

import re

from agent.workspace import learned_rules

_REJECT_RE = re.compile(
    r"거절|제외|피하|싫|금지|차단|불가|선택하지|예약하지|이용하지|안\s*감|안\s*가|하지\s*않|선호하지"
)
_PREFER_RE = re.compile(
    r"선호(?!하지|하진|안|않)|원하|원함|필수|필요|만\s*(?:선택|이용|예약|선호|고려|허용)|이내로|좋아|유지|괜찮|가능"
)
_NEGATE_AFTER_RE = re.compile(
    r"^\s*(?:이|가)?\s*(?:아니|아닌|아닐|못하|못한|않으|않은|않는|없으|없는)"
)
_CLAUSE_BREAK_RE = re.compile(
    r"[,;·/\n]|(?:\s+(?:및|그리고|또는)\s+)|(?:하고|하며|하지만|지만|이고|이며|면서|는데|으나)(?=\s|$)"
)
_NUMERIC_PATTERNS = (
    ("floor", "층", r"(\d+)\s*층\s*(미만|이하|이상|초과)"),
    ("checkin", "시", r"(\d{1,2})\s*(?:시|:00)\s*(이전|이후|미만|이하|이상|초과|전|마감)"),
    ("size", "㎡", r"(\d+(?:\.\d+)?)\s*(?:㎡|m2|제곱미터)\s*(미만|이하|이상|초과)"),
    ("rating", "점", r"평점\s*(\d+(?:\.\d+)?)\s*점?\s*(미만|이하|이상|초과)"),
    ("walk", "분", r"(?:도보|역에서)\s*(\d+)\s*분\s*(미만|이하|이상|초과|이내)"),
)
_ANY_CONDITION_RE = re.compile(
    r"(?:\d+\s*(?:층|시)|\d+(?:\.\d+)?\s*(?:㎡|m2|제곱미터)|평점\s*\d+(?:\.\d+)?\s*점?|(?:도보|역에서)\s*\d+\s*분)"
)
_POSITIVE_DIRECTIONS = {
    ("size", "이상"),
    ("size", "초과"),
    ("rating", "이상"),
    ("rating", "초과"),
    ("walk", "이하"),
    ("walk", "미만"),
    ("walk", "이내"),
}


def rule_text(rule):
    return re.sub(r"^\[[^\]]+\]\s*", "", rule).strip()


def _first_intent(text):
    p = _PREFER_RE.search(text)
    r = _REJECT_RE.search(text)
    if p and r:
        return ("prefer", p.start()) if p.start() <= r.start() else ("reject", r.start())
    if p:
        return "prefer", p.start()
    if r:
        return "reject", r.start()
    return None, -1


def _clause_intent(rule, start, end, field, operator):
    tail = rule[end:]
    boundary = len(tail)
    clause_stop = _CLAUSE_BREAK_RE.search(tail)
    if clause_stop and clause_stop.end() < boundary:
        boundary = clause_stop.end()
    cond_stop = _ANY_CONDITION_RE.search(tail)
    if cond_stop and cond_stop.start() < boundary:
        boundary = cond_stop.start()
    local_tail = tail[:boundary]

    neg = _NEGATE_AFTER_RE.search(local_tail)
    if neg:
        after_neg, _ = _first_intent(local_tail[neg.end():])
        if after_neg == "reject":
            return "prefer"
        if after_neg == "prefer":
            return "reject"
        return "prefer" if (field, operator) in _POSITIVE_DIRECTIONS else "reject"

    intent, _ = _first_intent(local_tail)
    if intent:
        return intent

    if operator == "이내":
        return "prefer"

    next_cond = _ANY_CONDITION_RE.search(tail)
    later_intent, later_pos = _first_intent(tail)
    if later_intent:
        if (
            later_intent == "reject"
            and next_cond is not None
            and next_cond.start() < later_pos
            and (field, operator) in _POSITIVE_DIRECTIONS
        ):
            return "prefer"
        return later_intent

    head = rule[:start]
    p_matches = list(_PREFER_RE.finditer(head))
    r_matches = list(_REJECT_RE.finditer(head))
    if p_matches and r_matches:
        return "prefer" if p_matches[-1].start() > r_matches[-1].start() else "reject"
    if p_matches:
        return "prefer"
    if r_matches:
        return "reject"
    return None


def conditions(rule):
    rule = rule_text(rule)
    result = []
    for field, unit, pattern in _NUMERIC_PATTERNS:
        if field == "checkin" and "체크인" not in rule:
            continue
        for found in re.finditer(pattern, rule, re.I):
            op = found.group(2)
            intent = _clause_intent(rule, found.start(), found.end(), field, op)
            if intent:
                result.append(dict(field=field, unit=unit, limit=float(found.group(1)),
                                   op=op, intent=intent))
    return result


def conflict(values, specs):
    labels = dict(size="객실 면적", rating="평점", walk="역 도보", floor="객실 층수", checkin="체크인 마감")
    for spec in specs:
        field, op, limit = spec["field"], spec["op"], spec["limit"]
        value = values.get(field)
        if value is None:
            continue
        matches = {"미만": value < limit, "초과": value > limit,
                   "이상": value >= limit, "이후": value >= limit}.get(op, value <= limit)
        if matches == (spec["intent"] == "reject"):
            return f"{labels[field]} {value:g}{spec['unit']}"
    return None


_GENERIC_MEMORY_STOPWORDS = {
    "거절",
    "학습",
    "안감",
    "안가",
    "제외",
    "싫음",
    "금지",
    "미만",
    "이하",
    "이상",
    "초과",
    "이내",
    "숙소",
    "호텔",
    "특가",
    "객실",
    "객실은",
    "객실을",
    "방은",
    "예약",
    "일정",
    "가격",
    "요금",
    "할인",
    "무료",
    "취소",
    "포함",
    "제공",
    "이용",
    "가능",
    "기준",
    "조건",
    "때문",
    "때문에",
    "소음",
    "조용",
    "조용한",
    "만원",
    "싸도",
    "조식",
    "세금",
    "현장",
    "결제",
    "선호",
    "선택",
    "deep",
    "agents",
}


def _extract_checkin_deadline(text: str) -> int | None:
    """Extract check-in deadline hour (not check-in start time) from offer text."""
    patterns = (
        r"체크인\s*(?:마감\s*)?(\d{1,2})\s*(?::00|시)\s*(?:마감|까지)",
        r"체크인\s*마감\s*(?:시각\s*)?(\d{1,2})\s*(?::00|시)",
        r"(\d{1,2})\s*(?::00|시)\s*(?:이전\s*|까지\s*)?체크인\s*마감",
        r"(?:last\s+check-?in|check-?in\s+until)\s*(\d{1,2})(?::00)?",
    )
    for pat in patterns:
        m = re.search(pat, text, re.IGNORECASE)
        if m:
            return int(m.group(1))
    return None


def match_source(source, rules, quote=None, detail=False):
    """Lightweight offline matcher for AGENTS.md rules when live Gemini is disabled."""


    src = source.lower()
    src_sqm = re.search(r"(\d+(?:\.\d+)?)\s*(?:㎡|m2|제곱미터)", src)
    src_rating = re.search(r"평점\s*(\d+(?:\.\d+)?)\s*점?", src)
    src_walk = re.search(r"(?:도보|역에서)\s*(\d+)\s*분", src)
    src_floor = re.search(r"(\d+)\s*층", src)
    src_checkin = _extract_checkin_deadline(src)
    src_low_floor = bool(
        re.search(r"(?<!비)저층(?!\s*(?:아님|아닌|제외|불가))", src)
    )
    src_elevator_distanced = bool(
        re.search(
            r"엘리베이터[^\n,.]{0,12}(?:떨어진|먼|멀리|반대편|비인접|미인접|아닌|아님|제외)",
            src,
        )
    )
    src_elevator_near = bool(
        not src_elevator_distanced
        and (
            re.search(
                r"엘리베이터[^\n,.]{0,10}(?:인접|바로\s*옆|옆|앞|근처|소음|가까)",
                src,
            )
            or re.search(r"(?:인접|바로\s*옆|옆|앞|근처)[^\n,.]{0,6}엘리베이터", src)
        )
    )
    src_elevator_missing = bool(
        re.search(r"엘리베이터[^\n,.]{0,8}(?:없|미설치|미보유|계단만)", src)
    )

    for rule in rules:
        # Strip the "[날짜 · 출처 · 숙소명]" metadata prefix so only the user's own words are matched.
        body = re.sub(r"^\[[^\]]*\]\s*", "", rule).strip()
        if not body:
            continue
        low = body.lower()
        specs = conditions(body)
        structured_handled = bool(specs)
        values = {k: float(m.group(1)) for k, m in
                  (("size", src_sqm), ("rating", src_rating), ("walk", src_walk), ("floor", src_floor)) if m}
        values["checkin"] = src_checkin
        if quote:
            values.update({k: quote[k] for k in ("size", "rating", "walk") if k in quote})
        evidence = conflict(values, specs)
        if evidence:
            return {"rule": body, "evidence": evidence} if detail else rule
        if "저층" in low or "엘리베이터" in low:
            structured_handled = True
            if "저층" in low and src_low_floor and not any(x["field"] == "floor" for x in specs) and _REJECT_RE.search(low):
                return rule
            if "엘리베이터" in low:
                wants_elevator = bool(
                    re.search(r"엘리베이터[^\n,.]{0,10}(?:없|미설치|미보유|필수|있어야)", low)
                )
                dislikes_elevator_near = bool(
                    re.search(r"엘리베이터[^\n,.]{0,10}(?:인접|옆|앞|근처|바로|소음|시끄|가까)", low)
                    or re.search(r"(?:인접|옆|앞|근처)[^\n,.]{0,6}엘리베이터", low)
                )
                if wants_elevator and src_elevator_missing:
                    return rule
                if dislikes_elevator_near and src_elevator_near:
                    return rule

        if any(k in low for k in ("좁은", "초소형", "콤팩트")):
            structured_handled = True
            if any(k in src for k in ("초소형", "콤팩트", "15㎡", "14㎡", "13㎡")):
                return rule

        if "체크인" in low or "층" in low:
            structured_handled = True

        # Structured rules are evaluated exclusively by their domain checks so safe alternatives
        # (e.g., quiet 8th-floor rooms, hotels with an elevator, or 20:00 check-in when <=18:00 is rejected)
        # are never excluded by incidental word overlap.
        if structured_handled:
            continue

        tokens = [
            t
            for t in re.findall(r"[가-힣a-z0-9]{2,}", low)
            if t not in _GENERIC_MEMORY_STOPWORDS
        ]
        matched = [
            t
            for t in tokens
            if t in src
            and not re.search(
                rf"(?:비|금|미|무){re.escape(t)}|{re.escape(t)}[^\n,.]{{0,6}}(?:없음|없|아님|아닌|제외|금지|불가|차단|떨어진|먼)",
                src,
            )
        ]
        if len(tokens) >= 2 and len(matched) >= 2:
            return rule
    return None


def hotel_memory_conflict(quote, rules=None, assessment=None):
    source = "\n".join(quote.get(k) or "" for k in ("room", "ad", "policy", "bill"))
    for raw in learned_rules() if rules is None else rules:
        rule = rule_text(raw)
        hit = match_source(source, [rule], quote, detail=True)
        if isinstance(hit, dict):
            return hit
        if hit:
            evidence = next((line for line in source.splitlines() if match_source(line, [rule])), source)
            return {"rule": rule, "evidence": evidence}
        if not conditions(rule) and assessment and rule_text(assessment.get("memory_rule_triggered") or "") == rule:
            evidence = (assessment.get("memory_evidence") or "").strip()
            if evidence and evidence in source:
                return {"rule": rule, "evidence": evidence}
    return None


def verified_clear(rule, source):
    """Skip model reinterpretation only for simple rules with explicit contrary evidence."""
    body = rule_text(rule)
    if match_source(source, [rule]):
        return False
    intent = r"\s*(?:객실|숙소|방)?\s*(?:은|는|을|를)?\s*(?:선호|거절|제외|싫어)(?:한다|함|합니다|해요|요)?[.!]?"
    if len(conditions(body)) == 1:
        if re.fullmatch(r"\d+\s*층\s*(?:미만|이하|이상|초과)" + intent, body):
            return len(re.findall(r"\d+\s*층", source)) == 1
        if re.fullmatch(r"체크인\s*\d{1,2}시\s*(?:이후|이전|이상|이하|초과|미만)\s*마감" + intent, body):
            return _extract_checkin_deadline(source) is not None and source.count("체크인") == 1
    if re.fullmatch(r"엘리베이터\s*(?:바로\s*)?(?:옆|앞|인접|근처)" + intent, body) and "선호" not in body:
        return source.count("엘리베이터") == 1 and bool(re.search(r"엘리베이터(?:에서|와)?\s*(?:반대편|멀리|떨어진|비인접)",source))
    return False
