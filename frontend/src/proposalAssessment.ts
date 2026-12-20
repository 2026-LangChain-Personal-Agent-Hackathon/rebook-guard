import { won, type Proposal } from "./api";

type AssessmentItem = {
  title: string;
  detail: string;
};

function duration(milliseconds: number) {
  const minutes = Math.round(Math.abs(milliseconds) / 60000);
  const days = Math.floor(minutes / 1440);
  const hours = Math.floor((minutes % 1440) / 60);
  const rest = minutes % 60;
  return (
    [
      days ? days + "일" : "",
      hours ? hours + "시간" : "",
      rest ? rest + "분" : "",
    ]
      .filter(Boolean)
      .join(" ") || "1분 미만"
  );
}

const deadlineFormat = new Intl.DateTimeFormat("ko-KR", {
  timeZone: "Asia/Tokyo",
  month: "long",
  day: "numeric",
  hour: "2-digit",
  minute: "2-digit",
  hourCycle: "h23",
});

export function assessProposal({ old, offer, gain, fee }: Proposal) {
  const benefits: AssessmentItem[] = [];
  const tradeoffs: AssessmentItem[] = [];

  if (gain > 0) {
    const percentage = old.total ? ((gain / old.total) * 100).toFixed(1) : null;
    benefits.push({
      title:
        "실질 " +
        won(gain) +
        " 절약" +
        (percentage ? " (" + percentage + "%)" : ""),
      detail:
        "기존 취소 수수료 " +
        won(fee) +
        "와 신규 추가 비용 " +
        won(offer.extra) +
        "을 반영한 예상 절약액이에요.",
    });
  }

  if (
    old.title === offer.title &&
    old.start === offer.start &&
    old.end === offer.end &&
    old.room === offer.room &&
    old.guests === offer.guests
  ) {
    benefits.push({
      title: "동일 상품·일정 유지",
      detail: "상품, 일정, 인원 및 객실·좌석 조건이 일치해요.",
    });
  }

  if (offer.deposit) {
    tradeoffs.push({
      title: "보증금 " + won(offer.deposit) + " 한도 필요",
      detail:
        "퇴실 시 전액 반환 예정이며, 해제 전까지 카드 한도가 묶일 수 있어요.",
    });
  }
  if (old.title !== offer.title) {
    tradeoffs.push({
      title: "숙소 위치와 객실 변경",
      detail:
        offer.title + " · " + offer.room + "의 주소와 이동 경로를 확인하세요.",
    });
  }
  if (old.kind === "hotel") {
    if (offer.breakfast === true && old.breakfast === false) {
      benefits.push({
        title: "조식 포함으로 변경",
        detail: "새 예약에는 조식이 포함돼 있어요.",
      });
    } else if (old.breakfast === true && offer.breakfast === false) {
      tradeoffs.push({
        title: "기존 조식 혜택 제외",
        detail: "별도 식사 비용이 발생할 수 있어요.",
      });
    } else if (offer.breakfast === null) {
      tradeoffs.push({
        title: "조식 포함 여부 미확인",
        detail: "새 예약의 조식 조건을 확인하세요.",
      });
    } else if (old.breakfast === true && offer.breakfast === true) {
      const matching = benefits.find(
        (item) => item.title === "동일 상품·일정 유지",
      );
      if (matching) matching.detail += " 조식도 그대로 포함돼요.";
    }
  } else if (old.direct === true && offer.direct === false) {
    tradeoffs.push({
      title: "직항에서 경유편으로 변경",
      detail: "이동 시간과 환승 조건을 확인하세요.",
    });
  } else if (old.direct === false && offer.direct === true) {
    benefits.push({
      title: "직항으로 변경",
      detail: "환승이 필요 없는 항공편이에요.",
    });
  } else if (offer.direct === null) {
    tradeoffs.push({
      title: "직항 여부 미확인",
      detail: "실제 노선 및 환승 조건을 확인하세요.",
    });
  }

  if (old.until && offer.until) {
    const difference = Date.parse(offer.until) - Date.parse(old.until);
    if (difference !== 0) {
      const later = difference > 0;
      const item = {
        title:
          "무료 취소 기한 " +
          duration(difference) +
          (later ? " 연장" : " 단축"),
        detail:
          deadlineFormat.format(new Date(old.until)) +
          " → " +
          deadlineFormat.format(new Date(offer.until)) +
          " (일본 시간)",
      };
      (later ? benefits : tradeoffs).push(item);
    }
  } else if (!offer.until) {
    tradeoffs.push({
      title: "새 무료 취소 기한 미확인",
      detail: "취소 가능 여부와 마감 시각을 확인하세요.",
    });
  }

  if (old.penalty !== null && offer.penalty !== null) {
    const difference = offer.penalty - old.penalty;
    if (difference !== 0) {
      const higher = difference > 0;
      const item = {
        title:
          "마감 후 취소 수수료 " +
          won(Math.abs(difference)) +
          (higher ? " 증가" : " 감소"),
        detail:
          "각 예약의 무료 취소 종료 후 " +
          won(old.penalty) +
          " → " +
          won(offer.penalty) +
          "이에요.",
      };
      (higher ? tradeoffs : benefits).push(item);
    }
  } else if (offer.penalty === null) {
    tradeoffs.push({
      title: "새 마감 후 취소 수수료 미확인",
      detail: "무료 취소 기간 이후 발생 가능한 비용을 확인하세요.",
    });
  }

  if (fee > 0 || (offer.extra ?? 0) > 0) {
    tradeoffs.push({
      title: "변경에 드는 비용 " + won(fee + (offer.extra ?? 0)),
      detail:
        "기존 취소 수수료와 새 추가 비용은 위 예상 절약액에 이미 반영됐어요.",
    });
  }
  if (offer.platform !== old.platform) {
    tradeoffs.push({
      title: "예약처 변경",
      detail:
        old.platform +
        " → " +
        offer.platform +
        ". 결제 및 환불 처리 조건과 고객 지원을 확인하세요.",
    });
  }
  tradeoffs.push({
    title: "일시적인 중복 결제 가능성",
    detail:
      "새 예약 결제 시 " +
      won((offer.total ?? 0) + (offer.extra ?? 0)) +
      "이 필요할 수 있어요. 기존 예약 환불까지 시간이 걸릴 수 있어요.",
  });
  tradeoffs.push({
    title: "변경 절차와 가격 재확인",
    detail:
      "결제 직전 최종 가격과 조건을 확인하고, 신규 예약 확정 후 기존 예약 취소를 진행하세요.",
  });

  return { benefits, tradeoffs };
}
