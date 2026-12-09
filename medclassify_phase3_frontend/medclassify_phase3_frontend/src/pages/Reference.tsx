import { useState } from "react";
import { api } from "../lib/api";
import { useDebounced, useQuery } from "../lib/hooks";
import { Link, navigate, useLocation } from "../lib/router";
import { date } from "../lib/format";
import { ClassChip } from "../components/ClassSeal";
import { Empty, ErrorNote, Input, PageHeader, Panel, Select, Spinner, Table, Tabs, Td, cx } from "../components/ui";
import { IconSearch } from "../components/icons";

type Tab = "lists" | "conflicts" | "rules" | "documents" | "search";

function Catalogue() {
  const [q, setQ] = useState("");
  const [k, setK] = useState("");
  const dq = useDebounced(q.trim(), 300);
  const res = useQuery(dq.length >= 2 ? `catalogue:${dq}:${k}` : null, () => api.catalogue(dq, k || undefined));
  return (
    <div className="space-y-4">
      <div className="grid gap-3 sm:grid-cols-[1fr_12rem]">
        <div className="relative">
          <IconSearch className="pointer-events-none absolute left-3 top-2.5 text-muted" />
          <Input aria-label="Search device names" className="pl-9" placeholder="Search 3,307 entries in the official lists, e.g. infusion pump" value={q} onChange={(e) => setQ(e.target.value)} />
        </div>
        <Select aria-label="Class" value={k} onChange={(e) => setK(e.target.value)}>
          <option value="">Any class</option>{["A", "B", "C", "D", "NA"].map((c) => <option key={c} value={c}>{c === "NA" ? "Listed without a class" : `Class ${c}`}</option>)}
        </Select>
      </div>
      {!res.data && !res.loading && !res.error && <Empty>Type at least two characters to search the CDSCO classification lists.</Empty>}
      {res.loading && <Spinner />}
      {res.error && <ErrorNote error={res.error} />}
      {res.data && (res.data.length === 0 ? <Empty>No entries match “{dq}”.</Empty> : (
        <Table head={["Device", "Intended use", "Class", "Source", "List date"]}>
          {res.data.map((e) => (
            <tr key={e.entry_id}>
              <Td className="font-medium">{e.device_name}</Td>
              <Td className="max-w-md text-ink-soft"><span className="line-clamp-2">{e.intended_use}</span></Td>
              <Td><ClassChip klass={e.risk_class} /></Td>
              <Td className="text-muted">{e.source_file.replace(/\.pdf$/, "")}, page {e.source_page}</Td>
              <Td className="whitespace-nowrap text-muted">{date(e.list_date)}{e.list_date_source === "pdf_metadata" && <span className="block text-xs">from file metadata</span>}</Td>
            </tr>
          ))}
        </Table>
      ))}
    </div>
  );
}

function ConflictList() {
  const [type, setType] = useState("");
  const [q, setQ] = useState("");
  const dq = useDebounced(q, 300);
  const res = useQuery(`conflicts:${type}:${dq}`, () => api.conflicts({ conflict_type: type || undefined, q: dq || undefined }));
  return (
    <div className="space-y-4">
      <p className="max-w-3xl text-sm text-ink-soft">The same device name appears with different classes. A newer list only settles the conflict when its date is reliable; dates taken from PDF metadata are flagged for verification.</p>
      <div className="grid gap-3 sm:grid-cols-[1fr_14rem]">
        <Input aria-label="Filter by device name" placeholder="Filter by device name" value={q} onChange={(e) => setQ(e.target.value)} />
        <Select aria-label="Conflict type" value={type} onChange={(e) => setType(e.target.value)}>
          <option value="">Between and within lists</option><option value="cross-list">Between lists</option><option value="intra-list">Within one list</option>
        </Select>
      </div>
      {res.loading ? <Spinner /> : res.error ? <ErrorNote error={res.error} /> : (
        <>
          <p className="text-sm text-muted">{res.data!.total} devices</p>
          <Table head={["Device", "Classes", "Where", "Resolution", "Entries"]}>
            {res.data!.items.map((c) => (
              <tr key={c.device_key}>
                <Td className="font-medium">{c.device_name}</Td>
                <Td><span className="inline-flex gap-1">{c.classes.split(" / ").map((k) => <ClassChip key={k} klass={k} />)}</span></Td>
                <Td className="whitespace-nowrap">{c.conflict_type === "cross-list" ? "Between lists" : "Within one list"}</Td>
                <Td className="text-muted">{c.resolution === "unresolved" ? "Unresolved" : c.resolution.startsWith("latest-list-differs") ? <>Newest list says {c.latest_class}; its date needs verifying</> : <>Superseded; newest says {c.latest_class}</>}</Td>
                <Td className="max-w-md text-xs text-muted">{c.entries}</Td>
              </tr>
            ))}
          </Table>
        </>
      )}
    </div>
  );
}

function RulesList({ selected }: { selected: string | null }) {
  const rules = useQuery("rules", api.rules, 10 * 60_000);
  const one = useQuery(selected ? `rule:${selected}` : null, () => api.rule(selected!), 10 * 60_000);
  if (rules.loading) return <Spinner />;
  if (rules.error) return <ErrorNote error={rules.error} onRetry={rules.refetch} />;
  return (
    <div className="grid gap-6 lg:grid-cols-[1fr_1fr]">
      <div className="max-h-[70vh] overflow-y-auto pr-1">
        {(["I", "II"] as const).map((part) => (
          <div key={part} className="mb-4">
            <h3 className="mb-2 text-sm font-semibold">{part === "I" ? "Part I: devices other than IVDs" : "Part II: in-vitro diagnostic devices"}</h3>
            <ul className="space-y-0.5">
              {rules.data!.filter((r) => r.part === part).map((r) => (
                <li key={r.rule_id}>
                  <Link to={`/reference?tab=rules&rule=${encodeURIComponent(r.rule_id)}`}
                        className={cx("flex items-start gap-3 rounded-md px-2 py-1.5 text-sm", selected === r.rule_id ? "bg-registry-wash" : "hover:bg-paper")}>
                    <span className="w-24 shrink-0 font-medium">{r.rule_id}</span>
                    <span className="flex-1 text-ink-soft">{r.heading}</span>
                    {"ABCD".includes(r.klass) ? <ClassChip klass={r.klass} /> : <span className="text-xs text-muted">varies</span>}
                  </Link>
                </li>
              ))}
            </ul>
          </div>
        ))}
      </div>
      <div className="lg:sticky lg:top-6 lg:self-start">
        {!selected ? <Empty>Choose a rule to read its text in the Medical Devices Rules.</Empty>
          : one.loading ? <Spinner /> : one.error ? <ErrorNote error={one.error} /> : one.data && (
          <article className="rounded-md bg-paper/60 px-5 py-4 ring-1 ring-line">
            <h3 className="font-semibold">Rule {one.data.rule_id}</h3>
            <p className="text-sm text-ink-soft">{one.data.heading}</p>
            {one.data.exceptions.length > 0 && <p className="mt-1 text-xs text-muted">Takes precedence over {one.data.exceptions.join(", ")}</p>}
            {one.data.provision?.latest && (
              <>
                <p className="mt-3 text-xs text-muted">{one.data.provision.latest.title.includes(one.data.provision.latest.ref_no) ? one.data.provision.latest.title : `${one.data.provision.latest.title}, ${one.data.provision.latest.ref_no}`}, page {one.data.provision.latest.page}</p>
                <blockquote className="source-text mt-2 max-h-[45vh] overflow-y-auto whitespace-pre-line">{one.data.provision.latest.text}</blockquote>
                <p className="mt-3 text-xs text-registry-dark">Version check: {one.data.provision.version_check}
                  {one.data.provision.superseded && <> (also on page {one.data.provision.superseded.page} of the {date(one.data.provision.superseded.version_date)} text)</>}</p>
              </>
            )}
          </article>
        )}
      </div>
    </div>
  );
}

function Documents() {
  const docs = useQuery("documents", api.documents, 10 * 60_000);
  const am = useQuery("amendments", api.amendments, 10 * 60_000);
  const how: Record<string, string> = { gazette_text: "printed in the notification", filename: "from the file name", pdf_metadata: "from file metadata only" };
  return (
    <div className="space-y-6">
      {docs.loading ? <Spinner /> : docs.error ? <ErrorNote error={docs.error} /> : (
        <Table head={["Document", "Reference", "Version date", "How the date is known", "Current version"]}>
          {docs.data!.map((d) => (
            <tr key={d.doc_id}>
              <Td className="font-medium">{d.title}</Td><Td className="whitespace-nowrap text-muted">{d.ref_no ?? "–"}</Td>
              <Td className="whitespace-nowrap">{date(d.version_date)}</Td>
              <Td className={cx(d.date_source === "pdf_metadata" ? "text-[#7a5410]" : "text-muted")}>{d.date_source ? how[d.date_source] : "Not stated"}</Td>
              <Td>{d.is_latest_in_family ? "Yes" : <span className="text-muted">Superseded</span>}</Td>
            </tr>
          ))}
        </Table>
      )}
      <div>
        <h3 className="mb-2 text-sm font-semibold">Amendments and what they change</h3>
        {am.data && (
          <Table head={["Notification", "Date", "Provisions amended", "After the consolidated text"]}>
            {am.data.map((x) => (
              <tr key={x.doc_id}>
                <Td className="whitespace-nowrap font-medium">{x.ref_no}</Td><Td className="whitespace-nowrap">{date(x.version_date)}</Td>
                <Td className="text-ink-soft">{x.provisions_amended}</Td>
                <Td>{x.after_consolidated_text ? <span className="font-medium text-[#7a5410]">Yes, check it separately</span> : <span className="text-muted">No</span>}</Td>
              </tr>
            ))}
          </Table>
        )}
      </div>
    </div>
  );
}

function CorpusSearch() {
  const [q, setQ] = useState("");
  const [t, setT] = useState("");
  const dq = useDebounced(q.trim(), 400);
  const res = useQuery(dq.length >= 3 ? `evidence:${dq}:${t}` : null, () => api.evidence(dq, t || undefined));
  return (
    <div className="space-y-4">
      <div className="grid gap-3 sm:grid-cols-[1fr_12rem]">
        <Input aria-label="Search the regulatory text" placeholder="Search the rules, amendments and guidance, e.g. software as a medical device" value={q} onChange={(e) => setQ(e.target.value)} />
        <Select aria-label="Document type" value={t} onChange={(e) => setT(e.target.value)}>
          <option value="">All documents</option><option value="rules">Rules</option><option value="amendment">Amendments</option>
          <option value="guidance">Guidance</option><option value="notification">Notifications</option>
        </Select>
      </div>
      {!res.data && !res.loading && <Empty>Type at least three characters. Results come from the current version of each document.</Empty>}
      {res.loading && <Spinner />}
      {res.error && <ErrorNote error={res.error} />}
      {res.data?.map((p) => (
        <article key={p.chunk_id} className="border-b border-line-soft pb-4 last:border-0">
          <p className="text-xs text-muted">{p.title}, page {p.page}, {date(p.version_date)}{p.version_note && <span className="text-[#7a5410]"> ({p.version_note})</span>}</p>
          <p className="source-text mt-1 whitespace-pre-line line-clamp-6">{p.text}</p>
        </article>
      ))}
    </div>
  );
}

export default function Reference() {
  const { params } = useLocation();
  const tab = (params.get("tab") as Tab) || "lists";
  const set = (t: Tab) => navigate(`/reference?tab=${t}`);
  return (
    <>
      <PageHeader title="Regulatory reference" intro="The sources behind every assessment: the CDSCO classification lists, the First Schedule rules, and the documents with their version dates." />
      <Panel>
        <div className="-mx-2 -mt-2 mb-5">
          <Tabs value={tab} onChange={set} tabs={[
            { id: "lists", label: "Classification lists" }, { id: "conflicts", label: "List conflicts" },
            { id: "rules", label: "First Schedule rules" }, { id: "documents", label: "Documents and versions" },
            { id: "search", label: "Search the text" },
          ]} />
        </div>
        {tab === "lists" && <Catalogue />}
        {tab === "conflicts" && <ConflictList />}
        {tab === "rules" && <RulesList selected={params.get("rule")} />}
        {tab === "documents" && <Documents />}
        {tab === "search" && <CorpusSearch />}
      </Panel>
    </>
  );
}
