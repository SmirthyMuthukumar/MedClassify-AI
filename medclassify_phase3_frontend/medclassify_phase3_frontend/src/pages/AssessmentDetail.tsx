import { useState, type FormEvent } from "react";
import { api } from "../lib/api";
import { invalidate, useMutation, useQuery } from "../lib/hooks";
import { Link, navigate } from "../lib/router";
import type { Assessment, FactValue, Report, ReviewDecision, RiskClass } from "../lib/types";
import { date, dateTime, download, factLabel, formatValue, inferredSource, pct, reviewLabel } from "../lib/format";
import { ClassChip, ClassSeal } from "../components/ClassSeal";
import { ContributionBars, ProbabilityBars } from "../components/Charts";
import { Button, DecisionBadge, Empty, ErrorNote, Field, Input, Panel, ReviewBadge, Select, Spinner, Table, Tabs, Td, Textarea, TriState, cx } from "../components/ui";
import { IconBack, IconDownload } from "../components/icons";

const cite = (doc: string, ref?: string | null) => (ref && !doc.includes(ref) ? `${doc}, ${ref}` : doc);

type Tab = "evidence" | "rules" | "lists" | "model" | "conflicts" | "facts";

// --------------------------------------------------------------------------- tabs
function Evidence({ r }: { r: Report }) {
  const { provisions, retrieved_passages } = r.evidence;
  return (
    <div className="space-y-6">
      <div className="space-y-3">
        <h3 className="text-sm font-semibold">Provisions the rule engine relied on</h3>
        {provisions.length ? provisions.map((p) => (
          <article key={p.rule + p.page} className="rounded-md border-l-4 border-registry bg-paper/60 px-4 py-3">
            <div className="flex flex-wrap items-baseline justify-between gap-2 text-sm">
              <span className="font-semibold">Rule {p.rule}</span>
              <span className="text-xs text-muted">{cite(p.document, p.ref_no)}, page {p.page}, {date(p.version_date)}</span>
            </div>
            <blockquote className="source-text mt-2">{p.excerpt}</blockquote>
            <p className={cx("mt-2 text-xs", p.version_check === "consistent across versions" ? "text-registry-dark" : "text-[#7a5410]")}>
              Version check: {p.version_check}
            </p>
          </article>
        )) : <Empty>No provision was decisive for this device.</Empty>}
      </div>
      <div className="space-y-3">
        <h3 className="text-sm font-semibold">Related passages from the corpus</h3>
        {retrieved_passages.map((p, i) => (
          <article key={i} className="border-b border-line-soft pb-3 last:border-0">
            <p className="text-xs text-muted">{p.document}, page {p.page}, {date(p.version_date)}
              {p.version_note && <span className="ml-1 text-[#7a5410]">({p.version_note})</span>}</p>
            <p className="source-text mt-1 line-clamp-4">{p.excerpt}</p>
          </article>
        ))}
      </div>
    </div>
  );
}

function Rules({ r }: { r: Report }) {
  const re = r.rule_engine;
  const pending = [...re.unresolved_higher_class_rules, ...re.unresolved_exceptions];
  return (
    <div className="space-y-6">
      <p className="text-sm text-ink-soft">
        {re.class_ ? <>The First Schedule gives <strong>Class {re.class_}</strong>{re.resolved ? ", fully resolved." : ", but some rules could still change it."}</>
          : "The First Schedule rules could not produce a class from the facts given."}
        {" "}When several rules apply, the strictest one decides.
      </p>
      {re.applicable.length > 0 && (
        <Table head={["Rule", "What it covers", "Class", "Relies on inferred facts"]}>
          {re.applicable.map((a) => (
            <tr key={a.rule} className={re.deciding_rules.includes(a.rule) ? "bg-registry-wash/50" : ""}>
              <Td className="whitespace-nowrap font-medium">{a.rule}{re.deciding_rules.includes(a.rule) && <span className="ml-2 text-xs font-normal text-registry-dark">deciding</span>}</Td>
              <Td>{a.heading}</Td>
              <Td><ClassChip klass={a.klass} /></Td>
              <Td className="text-muted">{a.inferred_facts?.length ? a.inferred_facts.map(factLabel).join(", ") : "No"}</Td>
            </tr>
          ))}
        </Table>
      )}
      {pending.length > 0 && (
        <div>
          <h3 className="mb-2 text-sm font-semibold">Rules still open</h3>
          <Table head={["Rule", "What it covers", "Would give", "Needs"]}>
            {pending.map((u) => (
              <tr key={u.rule}><Td className="whitespace-nowrap font-medium">{u.rule}</Td><Td>{u.heading}</Td>
                <Td><ClassChip klass={u.klass} /></Td><Td className="text-muted">{(u.missing || []).map(factLabel).join(", ")}</Td></tr>
            ))}
          </Table>
        </div>
      )}
      {re.superseded.length > 0 && (
        <p className="text-sm text-muted">Displaced by a more specific clause: {re.superseded.map((s) => `${s.rule} by ${s.superseded_by.join(", ")}`).join("; ")}.</p>
      )}
    </div>
  );
}

function Lists({ r }: { r: Report }) {
  const c = r.catalogue;
  if (!c.used) return <Empty>The official lists were not consulted for this run.</Empty>;
  return (
    <div className="space-y-5">
      <p className="text-sm text-ink-soft">
        {c.class_ ? <>An entry with the same device name lists it as <strong>Class {c.class_}</strong> ({c.basis}).</>
          : c.conflict ? "Entries with this device name disagree, and no reliable list date settles which is current."
          : "No entry with the same device name was found. Similar entries are shown for reference only; they don't decide the class."}
      </p>
      <Table head={["Entry", "Device", "Class", "Source", "List date", "Name match"]}>
        {c.top_matches.map((m) => (
          <tr key={m.entry_id}>
            <Td className="text-muted">{m.entry_id}</Td><Td className="font-medium">{m.device_name}</Td><Td><ClassChip klass={m.risk_class} /></Td>
            <Td className="text-muted">{m.source}</Td><Td className="whitespace-nowrap text-muted">{date(m.list_date)}</Td>
            <Td className="tabular-nums text-muted">{pct(m.score)}</Td>
          </tr>
        ))}
      </Table>
    </div>
  );
}

function Model({ r }: { r: Report }) {
  if (!r.ml) return <Empty>The text model doesn't apply here (the classification lists contain no IVD devices).</Empty>;
  const m = r.ml;
  return (
    <div className="grid gap-8 md:grid-cols-2">
      <div>
        <h3 className="mb-1 text-sm font-semibold">What the text model predicts</h3>
        <p className="mb-3 text-sm text-muted">A supporting signal learned from the official lists. It never decides a class on its own.</p>
        <ProbabilityBars probs={m.probabilities} predicted={m.predicted} />
      </div>
      <div>
        <h3 className="mb-1 text-sm font-semibold">Words that drove the prediction</h3>
        <p className="mb-3 text-sm text-muted">Contribution of each word to Class {m.explanation.klass}, computed with {m.explanation.method}.</p>
        <ContributionBars features={m.explanation.top_features.slice(0, 10)} klass={m.explanation.klass} />
      </div>
    </div>
  );
}

function Conflicts({ r }: { r: Report }) {
  if (!r.conflicts.length) return <Empty>No conflicts or version issues were found.</Empty>;
  const name: Record<string, string> = {
    catalogue: "Official lists disagree", rules_vs_catalogue: "Rules and lists disagree",
    ml_disagreement: "Text model disagrees", document_version: "Document version",
  };
  return (
    <ul className="space-y-3">
      {r.conflicts.map((c, i) => (
        <li key={i} className={cx("rounded-md px-4 py-3 text-sm ring-1", c.type === "document_version" && !c.affects_classification ? "ring-line" : "ring-risk-b/50 bg-risk-b-wash/40")}>
          <p className="font-medium">{name[c.type] ?? c.type}</p>
          <p className="text-ink-soft">{c.detail}</p>
          {c.entries && (
            <ul className="mt-2 space-y-1">
              {c.entries.map((e) => (
                <li key={e.entry_id} className="flex flex-wrap items-center gap-2 text-xs text-muted">
                  <ClassChip klass={e.risk_class} /> {e.device_name}, {e.source_file}, page {e.source_page}, {date(e.list_date)}
                </li>
              ))}
            </ul>
          )}
        </li>
      ))}
    </ul>
  );
}

function Facts({ r }: { r: Report }) {
  return (
    <Table head={["Fact", "Value", "Where it came from"]}>
      {r.facts.map((f) => {
        const inferred = f.source.startsWith("inferred");
        return (
          <tr key={f.fact} className={inferred ? "bg-risk-b-wash/40" : ""}>
            <Td>{factLabel(f.fact)}</Td><Td className="font-medium">{formatValue(f.value)}</Td>
            <Td className="text-muted">{inferred ? <>Inferred from the text: “{inferredSource(f.source)}”</> : f.source === "user" ? "Entered" : f.source.replace("derived:", "Derived from ").replace(/_/g, " ")}</Td>
          </tr>
        );
      })}
    </Table>
  );
}

// --------------------------------------------------------------------------- right rail
function OpenQuestions({ a }: { a: Assessment }) {
  const q = useQuery(`questions:${a.id}`, () => api.questions(a.id));
  const [answers, setAnswers] = useState<Record<string, FactValue>>({});
  const reassess = useMutation(api.reassess);
  if (q.loading) return <Panel title="Open questions"><Spinner /></Panel>;
  if (q.error) return <Panel title="Open questions"><ErrorNote error={q.error} onRetry={q.refetch} /></Panel>;
  const d = q.data!;
  if (!d.questions.length && !d.inferred_facts.length) return null;
  const answered = Object.entries(answers).filter(([, v]) => v !== null && v !== undefined);
  const run = async () => {
    try {
      const b = await reassess.run(a.id, Object.fromEntries(answered));
      invalidate("assessments"); invalidate("stats");
      navigate(`/assessments/${b.id}`);
    } catch { /* shown */ }
  };
  return (
    <Panel title="Open questions" tone="attention">
      <p className="mb-3 text-sm text-muted">Answering these can resolve rules the engine had to leave open. Re-assessing creates a new revision; this one is kept.</p>
      <div className="space-y-4">
        {d.questions.map((x) => (
          <TriState key={x.fact} name={x.fact} label={x.question.startsWith("Please specify") ? factLabel(x.fact) : x.question}
                    value={answers[x.fact]} onChange={(v) => setAnswers({ ...answers, [x.fact]: v })} />
        ))}
        {d.inferred_facts.length > 0 && (
          <div className="border-t border-line-soft pt-3">
            <p className="mb-2 text-sm font-medium">Facts inferred from the text</p>
            {d.inferred_facts.map((f) => (
              <label key={f.fact} className="flex items-start gap-2 py-1 text-sm">
                <input type="checkbox" className="mt-1 accent-registry" checked={answers[f.fact] === f.value}
                       onChange={(e) => setAnswers({ ...answers, [f.fact]: e.target.checked ? f.value : null })} />
                <span>Confirm {factLabel(f.fact).toLowerCase()} is <strong>{formatValue(f.value)}</strong>
                  <span className="block text-xs text-muted">from “{inferredSource(f.source)}”</span></span>
              </label>
            ))}
          </div>
        )}
      </div>
      {reassess.error && <div className="mt-3"><ErrorNote error={reassess.error} /></div>}
      <Button className="mt-4 w-full" disabled={!answered.length || reassess.loading} onClick={run}>
        {reassess.loading ? "Re-assessing" : `Re-assess with ${answered.length || "no"} answer${answered.length === 1 ? "" : "s"}`}
      </Button>
    </Panel>
  );
}

function ReviewForm({ a }: { a: Assessment }) {
  const [reviewer, setReviewer] = useState("");
  const [role, setRole] = useState("");
  const [decision, setDecision] = useState<ReviewDecision>(a.proposed_class ? "ACCEPTED" : "NEEDS_INFO");
  const [finalClass, setFinalClass] = useState<RiskClass | "">("");
  const [comments, setComments] = useState("");
  const review = useMutation(api.review);
  const needsComment = decision === "MODIFIED" || decision === "REJECTED";
  const submit = async (e: FormEvent) => {
    e.preventDefault();
    try {
      await review.run(a.id, { reviewer, reviewer_role: role || undefined, decision,
        final_class: decision === "MODIFIED" ? (finalClass || null) : undefined, comments: comments || undefined });
      invalidate(`assessment:${a.id}`); invalidate(`audit:${a.id}`); invalidate("assessments"); invalidate("stats");
    } catch { /* shown */ }
  };
  return (
    <form onSubmit={submit} className="space-y-3">
      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-1 xl:grid-cols-2">
        <Field label="Reviewer" htmlFor="rv-name"><Input id="rv-name" required minLength={2} value={reviewer} onChange={(e) => setReviewer(e.target.value)} /></Field>
        <Field label="Role" htmlFor="rv-role"><Input id="rv-role" placeholder="e.g. RA manager" value={role} onChange={(e) => setRole(e.target.value)} /></Field>
      </div>
      <Field label="Decision" htmlFor="rv-decision">
        <Select id="rv-decision" value={decision} onChange={(e) => setDecision(e.target.value as ReviewDecision)}>
          <option value="ACCEPTED" disabled={!a.proposed_class}>Accept proposed class{a.proposed_class ? ` ${a.proposed_class}` : " (none proposed)"}</option>
          <option value="MODIFIED">Set a different class</option>
          <option value="REJECTED">Reject the assessment</option>
          <option value="NEEDS_INFO">Ask for more information</option>
        </Select>
      </Field>
      {decision === "MODIFIED" && (
        <Field label="Final class" htmlFor="rv-class">
          <Select id="rv-class" required value={finalClass} onChange={(e) => setFinalClass(e.target.value as RiskClass)}>
            <option value="">Choose a class</option>
            {(["A", "B", "C", "D"] as RiskClass[]).map((k) => <option key={k} value={k}>Class {k}</option>)}
          </Select>
        </Field>
      )}
      <Field label={needsComment ? "Justification (required)" : "Comments"} htmlFor="rv-comments"
             hint={needsComment ? "At least 10 characters. This is kept in the audit trail." : undefined}>
        <Textarea id="rv-comments" required={needsComment} minLength={needsComment ? 10 : undefined} value={comments} onChange={(e) => setComments(e.target.value)} />
      </Field>
      {review.error && <ErrorNote error={review.error} />}
      <Button type="submit" className="w-full" disabled={review.loading}>{review.loading ? "Recording review" : "Record review"}</Button>
    </form>
  );
}

function ReviewPanel({ a }: { a: Assessment }) {
  const audit = useQuery(`audit:${a.id}`, () => api.audit(a.id));
  return (
    <Panel title="Human review" action={<ReviewBadge status={a.review_status} />}>
      {a.reviews.length > 0 && (
        <ol className="mb-4 space-y-3">
          {a.reviews.map((rv) => (
            <li key={rv.id} className="rounded-md bg-paper px-3 py-2 text-sm">
              <p><strong>{rv.reviewer}</strong>{rv.reviewer_role && <span className="text-muted">, {rv.reviewer_role}</span>}</p>
              <p className="flex items-center gap-2">{reviewLabel(`REVIEWED_${rv.decision}`)} {rv.final_class && <ClassChip klass={rv.final_class} />}</p>
              {rv.comments && <p className="mt-1 text-ink-soft">{rv.comments}</p>}
              <p className="mt-1 text-xs text-muted">{dateTime(rv.created_at)}</p>
            </li>
          ))}
        </ol>
      )}
      <ReviewForm a={a} />
      {audit.data && audit.data.length > 0 && (
        <details className="mt-4 text-sm">
          <summary className="cursor-pointer font-medium text-registry">Audit trail ({audit.data.length})</summary>
          <ol className="mt-2 space-y-1 border-l border-line pl-3 text-xs text-muted">
            {audit.data.map((e, i) => <li key={i}><span className="text-ink">{e.event.toLowerCase()}</span>{e.actor && ` by ${e.actor}`}, {dateTime(e.at)}</li>)}
          </ol>
        </details>
      )}
    </Panel>
  );
}

function History({ a }: { a: Assessment }) {
  const h = useQuery(`history:${a.id}`, () => api.history(a.id));
  if (!h.data || h.data.length < 2) return null;
  return (
    <Panel title="Revisions">
      <ol className="space-y-1.5 text-sm">
        {h.data.map((x) => (
          <li key={x.id} className="flex items-center justify-between gap-2">
            {x.id === a.id ? <span className="font-medium">Revision {x.revision} (this one)</span>
              : <Link to={`/assessments/${x.id}`} className="text-registry hover:underline">Revision {x.revision}</Link>}
            <span className="flex items-center gap-2 text-xs text-muted"><ClassChip klass={x.proposed_class} /> {dateTime(x.created_at)}</span>
          </li>
        ))}
      </ol>
    </Panel>
  );
}

// --------------------------------------------------------------------------- page
export default function AssessmentDetail({ id }: { id: string }) {
  const res = useQuery(`assessment:${id}`, () => api.get(id));
  const [tab, setTab] = useState<Tab>("evidence");
  if (res.loading) return <Spinner label="Loading assessment" />;
  if (res.error) return <ErrorNote error={res.error} onRetry={res.refetch} />;
  const a = res.data!;
  const r = a.report;
  const p = r.proposal;
  const md = async () => download(`medclassify-${a.id}.md`, await api.markdown(a.id), "text/markdown");
  const json = () => download(`medclassify-${a.id}.json`, JSON.stringify(a, null, 2), "application/json");

  return (
    <>
      <Link to="/assessments" className="mb-4 inline-flex items-center gap-1 text-sm text-muted hover:text-ink"><IconBack /> All assessments</Link>

      <section className="mb-6 rounded-lg bg-surface px-5 py-5 ring-1 ring-line sm:px-7">
        <div className="flex flex-col gap-6 md:flex-row md:items-start">
          <ClassSeal key={a.id} klass={p.proposed_class} status={p.decision_status} />
          <div className="min-w-0 flex-1">
            <div className="flex flex-wrap items-center gap-2">
              <DecisionBadge status={p.decision_status} />
              <ReviewBadge status={a.review_status} />
              {a.revision > 1 && <span className="text-xs text-muted">Revision {a.revision}</span>}
            </div>
            <h1 className="mt-2 text-2xl font-semibold">{r.device.name}</h1>
            {r.device.intended_purpose && <p className="mt-1 max-w-3xl text-sm text-muted">{r.device.intended_purpose}</p>}
            <ul className="mt-4 max-w-3xl space-y-1.5 text-[15px]">
              {p.reasons.map((x) => <li key={x} className="flex gap-2"><span className="mt-2 h-1.5 w-1.5 shrink-0 rounded-full bg-ink-soft" />{x}</li>)}
            </ul>
            {p.decision_status === "ABSTAINED" && p.candidate_classes.length > 0 && (
              <p className="mt-3 flex flex-wrap items-center gap-2 text-sm text-muted">
                Classes the sources point to: {p.candidate_classes.map((k) => <ClassChip key={k} klass={k} />)}
                {p.conservative_class_if_forced && <>(the strictest is {p.conservative_class_if_forced})</>}
              </p>
            )}
            {a.final_class && <p className="mt-3 flex items-center gap-2 text-sm font-medium">Reviewer's final class <ClassChip klass={a.final_class} /></p>}
          </div>
          <div className="flex shrink-0 flex-row gap-2 md:flex-col">
            {p.proposed_class && <p className="text-sm text-muted md:text-right">Confidence <span className="block text-xl font-semibold text-ink tabular-nums">{pct(p.confidence)}</span></p>}
            <Button variant="secondary" onClick={md}><IconDownload /> Report (.md)</Button>
            <Button variant="secondary" onClick={json}><IconDownload /> Data (.json)</Button>
          </div>
        </div>
      </section>

      <div className="grid gap-6 lg:grid-cols-[1fr_22rem] lg:items-start">
        <div className="min-w-0 space-y-6">
          <section className="rounded-lg bg-surface ring-1 ring-line">
            <div className="px-3 pt-1">
              <Tabs value={tab} onChange={setTab} tabs={[
                { id: "evidence", label: "Evidence", count: r.evidence.provisions.length },
                { id: "rules", label: "Rules", count: r.rule_engine.applicable.length },
                { id: "lists", label: "Official lists" },
                { id: "model", label: "Text model" },
                { id: "conflicts", label: "Conflicts and versions", count: r.conflicts.length },
                { id: "facts", label: "Facts used", count: r.facts.length },
              ]} />
            </div>
            <div className="px-5 py-5" role="tabpanel">
              {tab === "evidence" && <Evidence r={r} />}
              {tab === "rules" && <Rules r={r} />}
              {tab === "lists" && <Lists r={r} />}
              {tab === "model" && <Model r={r} />}
              {tab === "conflicts" && <Conflicts r={r} />}
              {tab === "facts" && <Facts r={r} />}
            </div>
          </section>
        </div>
        <div className="space-y-6">
          <OpenQuestions a={a} />
          <ReviewPanel a={a} />
          <History a={a} />
        </div>
      </div>
      <div className="mt-6 grid gap-6 lg:grid-cols-[1fr_22rem]">
        <Panel title="Limitations of this assessment">
          <ul className="list-disc space-y-1 pl-5 text-sm text-ink-soft">{r.limitations.map((l) => <li key={l}>{l}</li>)}</ul>
          <p className="mt-4 border-t border-line-soft pt-3 text-xs text-muted">{r.disclaimer}</p>
        </Panel>
        {r.pathway_note && <Panel title="Regulatory pathway"><p className="text-sm text-ink-soft">{r.pathway_note}</p></Panel>}
      </div>
    </>
  );
}
