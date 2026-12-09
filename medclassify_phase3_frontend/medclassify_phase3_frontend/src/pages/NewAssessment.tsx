import { useMemo, useState, type FormEvent } from "react";
import { api } from "../lib/api";
import { invalidate, useDebounced, useMutation, useQuery } from "../lib/hooks";
import { navigate } from "../lib/router";
import type { FactValue, FormField, FormSection, Report } from "../lib/types";
import { DECISION_LABEL } from "../lib/format";
import { ClassSeal } from "../components/ClassSeal";
import { Button, ErrorNote, Field, Input, PageHeader, Panel, Select, Spinner, Textarea, TriState } from "../components/ui";

type Values = Record<string, FactValue>;

const EXAMPLE: Values = {
  device_name: "Pulse oximeter",
  intended_purpose: "Continuous non-invasive monitoring of arterial oxygen saturation and pulse rate in critically ill patients.",
  is_ivd: false, invasiveness: "non_invasive", contact: "intact_skin", power_source: "battery",
  active_type: "diagnostic", monitors_vital_processes: true, vital_monitoring_immediate_danger: true,
  sterile: false, measuring_function: true,
};

export function visible(section: FormSection, v: Values) {
  if (!section.show_if) return true;
  return Object.entries(section.show_if).every(([k, want]) =>
    Array.isArray(want) ? want.includes(v[k] ?? null) : v[k] === want);
}

/** Follow-up questions that only matter after a particular earlier answer. */
const DEPENDS: Record<string, (v: Values) => boolean> = {
  wound_depth: (v) => v.contact === "injured_skin",
  wound_barrier_compression_absorption_only: (v) => v.contact === "injured_skin",
  wound_microenvironment: (v) => v.contact === "injured_skin",
  modification_by_filtration_centrifuge_gas_heat: (v) => v.modifies_body_liquid_composition === true,
  medicinal_delivery_potentially_hazardous: (v) => v.administers_medicinal_product === true,
  energy_potentially_hazardous: (v) => v.energy_exchange_with_body === true,
  illumination_only: (v) => v.supplies_absorbed_energy_diagnostic === true,
  administration_removal_hazardous: (v) => v.administers_or_removes_substances === true,
  medicinal_product_exempt: (v) => v.incorporates_medicinal_product === true,
  animal_tissue_intact_skin_only: (v) => v.contains_nonviable_human_animal_tissue === true,
  ivd_abo_rh_duffy_kell_kidd_hla: (v) => v.ivd_blood_grouping_tissue_typing === true,
  ivd_self_test_noncritical_or_preliminary: (v) => v.ivd_self_testing === true,
};
export const shown = (name: string, v: Values) => !DEPENDS[name] || DEPENDS[name](v);

/** Only send answers from sections and questions that are currently shown, and drop blanks. */
export function payload(spec: FormSection[], v: Values): Values {
  const out: Values = {};
  for (const s of spec) {
    if (!visible(s, v)) continue;
    for (const f of s.fields) {
      if (!shown(f.name, v)) continue;
      const x = v[f.name];
      if (x === undefined || x === null || x === "") continue;
      out[f.name] = f.type === "number" ? Number(x) : x;
    }
  }
  return out;
}

function FieldInput({ f, value, set }: { f: FormField; value: FactValue | undefined; set: (v: FactValue) => void }) {
  const id = `f-${f.name}`;
  if (f.type === "tri_state") return <TriState name={f.name} label={f.label} value={value} onChange={set} />;
  if (f.type === "select") return (
    <Field label={f.label} htmlFor={id}>
      <Select id={id} value={(value as string) ?? ""} onChange={(e) => set(e.target.value || null)}>
        <option value="">Not known yet</option>
        {f.options!.map((o) => <option key={o.value} value={o.value}>{o.label}</option>)}
      </Select>
    </Field>
  );
  if (f.type === "textarea") return (
    <Field label={f.label} htmlFor={id}>
      <Textarea id={id} value={(value as string) ?? ""} onChange={(e) => set(e.target.value)} />
    </Field>
  );
  return (
    <Field label={<>{f.label}{f.required && <span className="text-risk-d"> *</span>}</>} htmlFor={id}>
      <Input id={id} type={f.type === "number" ? "number" : "text"} min={f.type === "number" ? 0 : undefined}
             required={f.required} value={(value as string | number) ?? ""} onChange={(e) => set(e.target.value)} />
    </Field>
  );
}

function Preview({ report, loading, error }: { report?: Report; loading: boolean; error?: Error }) {
  if (error) return <ErrorNote error={error} />;
  if (!report) return loading ? <Spinner label="Evaluating" /> : (
    <p className="text-sm text-muted">Enter a device name and answer what you know. The preview updates as you go.</p>
  );
  const p = report.proposal;
  const q = Object.keys(report.rule_engine.questions_for_reviewer).length;
  return (
    <div className={loading ? "opacity-60 transition-opacity" : ""}>
      <div className="flex items-center gap-4">
        <ClassSeal klass={p.proposed_class} status={p.decision_status} size={96} animate={false} />
        <div>
          <p className="font-semibold">{DECISION_LABEL[p.decision_status]}</p>
          {p.proposed_class && <p className="text-sm text-muted">Confidence {Math.round(p.confidence * 100)}%</p>}
          <p className="text-sm text-muted">{q ? `${q} open question${q > 1 ? "s" : ""}` : "No open questions"}</p>
        </div>
      </div>
      <ul className="mt-3 list-disc space-y-1 pl-5 text-sm text-ink-soft">
        {p.reasons.slice(0, 2).map((r) => <li key={r}>{r}</li>)}
      </ul>
    </div>
  );
}

export default function NewAssessment() {
  const spec = useQuery("form-spec", api.formSpec, 10 * 60_000);
  const [v, setV] = useState<Values>({});
  const [createdBy, setCreatedBy] = useState("");
  const set = (k: string) => (x: FactValue) => setV((old) => ({ ...old, [k]: x }));
  const sections = spec.data?.sections ?? [];
  const body = useMemo(() => payload(sections, v), [sections, v]);
  const debounced = useDebounced(body, 700);
  const ready = typeof debounced.device_name === "string" && (debounced.device_name as string).trim().length >= 2;
  const previewKey = ready ? `preview:${JSON.stringify(debounced)}` : null;
  const preview = useQuery(previewKey, () => api.preview(debounced), 60_000);
  const create = useMutation(api.create);

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    try {
      const a = await create.run(body, createdBy || undefined);
      invalidate("assessments"); invalidate("stats");
      navigate(`/assessments/${a.id}`);
    } catch { /* shown below */ }
  };

  if (spec.loading) return <Spinner label="Loading the form" />;
  if (spec.error) return <ErrorNote error={spec.error} onRetry={spec.refetch} />;

  const hiddenBecauseIvdUnknown = v.is_ivd === undefined || v.is_ivd === null;

  return (
    <>
      <PageHeader title="New assessment"
        intro="Answer what you know about the device. Leave anything uncertain as Unknown: the engine will list it as an open question rather than assume an answer."
        action={<Button variant="secondary" type="button" onClick={() => setV(EXAMPLE)}>Fill with an example</Button>} />
      <form onSubmit={submit} className="grid gap-6 lg:grid-cols-[1fr_20rem] lg:items-start">
        <div className="space-y-6">
          {sections.filter((s) => visible(s, v)).map((s) => (
            <Panel key={s.id} title={s.title}>
              <div className="space-y-4">
                {s.fields.filter((f) => shown(f.name, v)).map((f) => <FieldInput key={f.name} f={f} value={v[f.name]} set={set(f.name)} />)}
              </div>
            </Panel>
          ))}
          {hiddenBecauseIvdUnknown && (
            <p className="text-sm text-muted">Answer whether the device is an in-vitro diagnostic to see the questions that apply to it.</p>
          )}
        </div>
        <aside className="space-y-4 lg:sticky lg:top-6">
          <Panel title="Live preview">
            <Preview report={preview.data} loading={!!previewKey && preview.loading} error={preview.error} />
          </Panel>
          <Panel>
            <Field label="Your name (optional)" htmlFor="created-by">
              <Input id="created-by" value={createdBy} onChange={(e) => setCreatedBy(e.target.value)} />
            </Field>
            {create.error && <div className="mt-3"><ErrorNote error={create.error} /></div>}
            <Button type="submit" className="mt-4 w-full" disabled={String(body.device_name ?? "").trim().length < 2 || create.loading}>
              {create.loading ? "Saving assessment" : "Save assessment"}
            </Button>
            <p className="mt-2 text-xs text-muted">Saving records the report and adds it to the review queue.</p>
          </Panel>
        </aside>
      </form>
    </>
  );
}
