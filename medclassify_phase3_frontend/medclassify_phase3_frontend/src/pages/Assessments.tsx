import { useState } from "react";
import { api } from "../lib/api";
import { useDebounced, useQuery } from "../lib/hooks";
import { Link } from "../lib/router";
import { dateTime, pct } from "../lib/format";
import { ClassChip } from "../components/ClassSeal";
import { Button, DecisionBadge, Empty, ErrorNote, Input, PageHeader, Panel, ReviewBadge, Select, Spinner, Table, Td } from "../components/ui";

const PAGE = 20;

export default function Assessments() {
  const [q, setQ] = useState("");
  const [decision, setDecision] = useState("");
  const [review, setReview] = useState("");
  const [offset, setOffset] = useState(0);
  const dq = useDebounced(q, 300);
  const key = `assessments:list:${dq}:${decision}:${review}:${offset}`;
  const res = useQuery(key, () => api.list({ q: dq, decision_status: decision, review_status: review, limit: PAGE, offset }));
  const reset = <T,>(set: (v: T) => void) => (v: T) => { set(v); setOffset(0); };

  return (
    <>
      <PageHeader title="All assessments" intro="Each row is the latest revision of an assessment. Earlier revisions are kept in its history." />
      <Panel>
        <div className="mb-4 grid gap-3 sm:grid-cols-[1fr_14rem_14rem]">
          <Input aria-label="Search by device name" placeholder="Search by device name" value={q} onChange={(e) => reset(setQ)(e.target.value)} />
          <Select aria-label="Outcome" value={decision} onChange={(e) => reset(setDecision)(e.target.value)}>
            <option value="">Any outcome</option>
            <option value="PROPOSED">Class proposed</option>
            <option value="PROPOSED_LOW_CONFIDENCE">Proposed, low confidence</option>
            <option value="ABSTAINED">No class proposed</option>
          </Select>
          <Select aria-label="Review status" value={review} onChange={(e) => reset(setReview)(e.target.value)}>
            <option value="">Any review status</option>
            <option value="PENDING_HUMAN_REVIEW">Awaiting review</option>
            <option value="REVIEWED_ACCEPTED">Accepted</option>
            <option value="REVIEWED_MODIFIED">Modified by reviewer</option>
            <option value="REVIEWED_REJECTED">Rejected</option>
            <option value="REVIEWED_NEEDS_INFO">More information needed</option>
          </Select>
        </div>
        {res.loading ? <Spinner /> : res.error ? <ErrorNote error={res.error} onRetry={res.refetch} /> : !res.data!.items.length ? (
          <Empty>No assessments match these filters.</Empty>
        ) : (
          <>
            <Table head={["Device", "Outcome", "Class", "Confidence", "Review", "Created"]}>
              {res.data!.items.map((a) => (
                <tr key={a.id} className="hover:bg-paper/70">
                  <Td><Link to={`/assessments/${a.id}`} className="font-medium hover:text-registry hover:underline">{a.device_name}</Link>
                    {a.revision > 1 && <span className="ml-2 text-xs text-muted">revision {a.revision}</span>}</Td>
                  <Td><DecisionBadge status={a.decision_status} /></Td>
                  <Td>{a.final_class && a.final_class !== a.proposed_class
                    ? <span className="inline-flex items-center gap-1.5"><span className="line-through decoration-muted"><ClassChip klass={a.proposed_class} muted /></span><ClassChip klass={a.final_class} /></span>
                    : <ClassChip klass={a.final_class ?? a.proposed_class} />}</Td>
                  <Td className="tabular-nums text-muted">{a.proposed_class ? pct(a.confidence) : "–"}</Td>
                  <Td><ReviewBadge status={a.review_status} /></Td>
                  <Td className="whitespace-nowrap text-muted">{dateTime(a.created_at)}</Td>
                </tr>
              ))}
            </Table>
            <div className="mt-4 flex items-center justify-between text-sm text-muted">
              <span>Showing {offset + 1}–{offset + res.data!.items.length} of {res.data!.total}</span>
              <div className="flex gap-2">
                <Button variant="secondary" disabled={offset === 0} onClick={() => setOffset(Math.max(0, offset - PAGE))}>Previous</Button>
                <Button variant="secondary" disabled={offset + PAGE >= res.data!.total} onClick={() => setOffset(offset + PAGE)}>Next</Button>
              </div>
            </div>
          </>
        )}
      </Panel>
    </>
  );
}
