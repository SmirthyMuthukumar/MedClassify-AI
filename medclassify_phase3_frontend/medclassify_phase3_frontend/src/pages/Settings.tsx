import { useState, type FormEvent } from "react";
import { api, getConnection, saveConnection } from "../lib/api";
import { invalidate } from "../lib/hooks";
import type { Meta } from "../lib/types";
import { Button, ErrorNote, Field, Input, PageHeader, Panel } from "../components/ui";
import { IconCheck } from "../components/icons";

export default function Settings() {
  const [c, setC] = useState(getConnection());
  const [state, setState] = useState<{ ok?: Meta; error?: Error; busy?: boolean }>({});
  const test = async (e?: FormEvent) => {
    e?.preventDefault();
    saveConnection(c);
    setState({ busy: true });
    try {
      const meta = await api.meta();
      invalidate("");
      setState({ ok: meta });
    } catch (err) {
      setState({ error: err as Error });
    }
  };
  return (
    <>
      <PageHeader title="Settings" intro="Where this app finds the MedClassify API. Saved in this browser only." />
      <div className="grid gap-6 lg:grid-cols-2">
        <Panel title="API connection">
          <form onSubmit={test} className="space-y-4">
            <Field label="API address" htmlFor="base" hint="For example https://medclassify-api.onrender.com, without a trailing slash.">
              <Input id="base" value={c.baseUrl} onChange={(e) => setC({ ...c, baseUrl: e.target.value })} />
            </Field>
            <Field label="API key" htmlFor="key" hint="The value of API_KEY on the server. Leave empty if the server has none.">
              <Input id="key" type="password" autoComplete="off" value={c.apiKey} onChange={(e) => setC({ ...c, apiKey: e.target.value })} />
            </Field>
            <Button type="submit" disabled={state.busy}>{state.busy ? "Connecting" : "Save and test connection"}</Button>
          </form>
          <div className="mt-4">
            {state.error && <ErrorNote error={state.error} />}
            {state.ok && <p className="flex items-center gap-2 text-sm text-registry-dark"><IconCheck /> Connected to engine {state.ok.engine_version}.</p>}
          </div>
        </Panel>
        {state.ok && (
          <Panel title="What the server is running">
            <dl className="grid grid-cols-[auto_1fr] gap-x-6 gap-y-2 text-sm">
              <dt className="text-muted">Decision policy</dt><dd>{state.ok.policy === "strict" ? "Strict: inferred facts never decide a class" : "Assisted: inferred facts plus a confident model may propose (low confidence)"}</dd>
              <dt className="text-muted">Official list entries</dt><dd>{state.ok.corpus.catalogue_entries?.toLocaleString("en-IN")}</dd>
              <dt className="text-muted">Indexed documents</dt><dd>{state.ok.corpus.documents} ({state.ok.corpus.chunks?.toLocaleString("en-IN")} passages)</dd>
              <dt className="text-muted">Devices with conflicting classes</dt><dd>{state.ok.corpus.catalogue_conflicts}</dd>
              <dt className="text-muted">Text model trained on</dt><dd>{state.ok.ml_training.training_rows.toLocaleString("en-IN")} entries</dd>
              <dt className="text-muted">Semantic search</dt><dd>{state.ok.dense_retrieval ? "On" : "Off (keyword search)"}</dd>
              <dt className="text-muted">Drafted narratives</dt><dd>{state.ok.llm_narrative_available ? "Available" : "Off"}</dd>
            </dl>
          </Panel>
        )}
      </div>
    </>
  );
}
