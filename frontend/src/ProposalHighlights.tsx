import { CheckCircle2, CircleAlert } from "lucide-react";
import { assessProposal, type AssessmentInput } from "./proposalAssessment";

export function ProposalHighlights({
  proposal,
  compact = false,
}: {
  proposal: AssessmentInput;
  compact?: boolean;
}) {
  const { benefits, tradeoffs } = assessProposal(proposal);

  if (compact) {
    const advantage =
      benefits.find((item) => item.title.startsWith("무료 취소 기한")) ??
      benefits[1] ??
      benefits[0];
    return (
      <div className="assessment-preview" aria-label="변경 장단점 요약">
        {advantage && (
          <div className="assessment-preview-item advantage">
            <CheckCircle2 size={16} />
            <b>장점</b>
            <span>{advantage.title}</span>
          </div>
        )}
        {tradeoffs[0] && (
          <div className="assessment-preview-item caution">
            <CircleAlert size={16} />
            <b>주의</b>
            <span>{tradeoffs[0].title}</span>
          </div>
        )}
      </div>
    );
  }

  return (
    <section className="assessment" aria-label="변경 시 장단점">
      <h3>변경 시 장단점</h3>
      <div className="assessment-grid">
        {[
          {
            title: "장점",
            items: benefits,
            tone: "advantage",
            Icon: CheckCircle2,
          },
          {
            title: "단점 및 주의사항",
            items: tradeoffs,
            tone: "caution",
            Icon: CircleAlert,
          },
        ].map(({ title, items, tone, Icon }) => (
          <div key={title} className={"assessment-box " + tone}>
            <h4>
              <Icon size={18} />
              {title}
            </h4>
            <ul>
              {items.map((item) => (
                <li key={item.title}>
                  <strong>{item.title}</strong>
                  <p>{item.detail}</p>
                </li>
              ))}
            </ul>
          </div>
        ))}
      </div>
    </section>
  );
}

