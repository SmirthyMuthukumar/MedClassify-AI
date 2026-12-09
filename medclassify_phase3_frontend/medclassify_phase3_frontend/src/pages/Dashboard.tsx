import { api } from "../lib/api";
import { useQuery } from "../lib/hooks";
import { Link } from "../lib/router";
import { dateTime, pct } from "../lib/format";
import type { AssessmentSummary } from "../lib/types";
import { ClassChip } from "../components/ClassSeal";
import { DecisionBadge, Empty, ErrorNote, PageHeader, Panel, ReviewBadge, Spinner, Table, Td } from "../components/ui";
import { IconPlus } from "../components/icons";

function Rows({ items }: { items: AssessmentSummary[] }) {
  return (
    <Table head={["Device", "Outcome", "Class", "Review", "Created"]}>
      {items.map((a) => (
        <tr key={a.id} className="hover:bg-paper/70">
          <Td><Link to={`/assessments/${a.id}`} className="font-medium text-ink hover:text-registry hover:underline">{a.device_name}</Link>
            {a.revision > 1 && <span className="ml-2 text-xs text-muted">revision {a.revision}</span>}</Td>
          <Td><DecisionBadge status={a.decision_status} /></Td>
          <Td><ClassChip klass={a.final_class ?? a.proposed_class} /></Td>
          <Td><ReviewBadge status={a.review_status} /></Td>
          <Td className="whitespace-nowrap text-muted">{dateTime(a.created_at)}</Td>
        </tr>
      ))}
    </Table>
  );
}

export default function Dashboard() {
  const stats = useQuery("stats", api.stats);
  const pending = useQuery("assessments:pending", () => api.list({ review_status: "PENDING_HUMAN_REVIEW", limit: 15 }));
  const recent = useQuery("assessments:recent", () => api.list({ limit: 8 }));
  const s = stats.data;
  const pendingCount = s?.by_review_status?.PENDING_HUMAN_REVIEW ?? 0;
  const abstained = s?.by_decision_status?.ABSTAINED ?? 0;

  return (
    <>
      <PageHeader title="Work queue"
        intro="Assessments waiting for a reviewer come first. A proposal is never final until a qualified reviewer accepts or changes it."
        action={<Link to="/new" className="inline-flex items-center gap-2 rounded-md bg-registry px-3.5 py-2 text-sm font-medium text-white hover:bg-registry-dark"><IconPlus /> New assessment</Link>} />

      {stats.error && <ErrorNote error={stats.error} onRetry={stats.refetch} />}
      {s && (
        <p className="mb-6 max-w-3xl text-[15px] text-ink-soft">
          {s.total_assessments === 0 ? "No assessments yet." : <>
            <strong className="font-semibold text-ink">{pendingCount}</strong> of {s.total_assessments} assessments are awaiting review.
            {" "}The engine declined to propose a class for <strong className="font-semibold text-ink">{abstained}</strong>.
            {s.reviewer_agreement_rate !== null && <> Reviewers kept the proposed class in <strong className="font-semibold text-ink">{pct(s.reviewer_agreement_rate)}</strong> of {s.reviewed_with_proposal} reviewed proposals.</>}
          </>}
        </p>
      )}

      <div className="space-y-6">
        <Panel title="Awaiting review">
          {pending.loading ? <Spinner /> : pending.error ? <ErrorNote error={pending.error} onRetry={pending.refetch} />
            : pending.data!.items.length ? <Rows items={pending.data!.items} />
            : <Empty>Nothing is waiting for review. <Link to="/new" className="font-medium text-registry underline">Start a new assessment</Link>.</Empty>}
        </Panel>
        <Panel title="Recently assessed" action={<Link to="/assessments" className="text-sm font-medium text-registry hover:underline">View all</Link>}>
          {recent.loading ? <Spinner /> : recent.error ? <ErrorNote error={recent.error} onRetry={recent.refetch} />
            : recent.data!.items.length ? <Rows items={recent.data!.items} /> : <Empty>Assessments you run will appear here.</Empty>}
        </Panel>
      </div>
    </>
  );
}
