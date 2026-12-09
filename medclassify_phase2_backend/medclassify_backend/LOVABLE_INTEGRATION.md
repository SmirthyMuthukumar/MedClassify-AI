# Connecting the Lovable frontend (Phase 3)

## 1. Make the API reachable
Lovable apps run in the browser on `*.lovable.app`, so the API needs a public HTTPS URL. Any container host
works (Render, Railway, Fly.io, a VM with Docker): deploy this folder with `docker compose` or the Dockerfile plus
a managed PostgreSQL, then set:

```
CORS_ORIGINS=https://<your-project>.lovable.app,https://*.lovableproject.com
API_KEY=<long random string>
```

Check `https://<api-host>/api/health` returns `{"status":"ok"}` and `https://<api-host>/docs` opens.

## 2. Prompt to paste into Lovable

> Build a web app called **MedClassify AI** — a decision-support tool for CDSCO medical device risk
> classification. It talks to an existing REST API; do not build a backend.
>
> **API:** base URL from env `VITE_API_BASE_URL`; send header `X-API-Key: VITE_API_KEY` on every request.
> The OpenAPI spec is attached (`openapi.json`). Use React Query for all calls.
>
> **Pages**
> 1. **Dashboard** — cards from `GET /api/stats` (total, by decision status, by review status, reviewer agreement
>    rate) and the latest 10 assessments from `GET /api/assessments?limit=10`.
> 2. **New assessment** — a multi-step form generated from `GET /api/form-spec`. Each section has `show_if`
>    (all key/value pairs must match current answers; a list value means "any of"); hide sections that don't match.
>    Field types: `text`, `textarea`, `number`, `select` (use `options`), `tri_state` (three-way toggle Yes / No /
>    Unknown → true / false / null). Never default a tri_state to No. Show a live preview panel that calls
>    `POST /api/assessments/preview` (debounced 800 ms) and displays the decision badge. "Save assessment" calls
>    `POST /api/assessments` and navigates to the detail page.
> 3. **Assessment detail** (`/assessments/:id`, data from `GET /api/assessments/{id}`; everything is in `report`):
>    - Header: device name, decision badge (`PROPOSED` green, `PROPOSED_LOW_CONFIDENCE` amber, `ABSTAINED` grey),
>      proposed class as a large letter, confidence bar, review status chip, revision number.
>    - "Why" list from `report.proposal.reasons`.
>    - **Open questions** panel from `GET /api/assessments/{id}/questions`: each question with a Yes/No/Unknown
>      toggle; "Re-assess with answers" calls `POST /api/assessments/{id}/reassess` with `{"updates": {...}}` and
>      opens the new revision. Also list `inferred_facts` with a "Confirm" action that sends the same value back.
>    - **Rules** tab: table of `report.rule_engine.applicable` (rule, heading, class, inferred facts), plus
>      superseded and unresolved rules.
>    - **Evidence** tab: `report.evidence.provisions` as citation cards (document, reference no., page, version
>      date, version check, excerpt) and `retrieved_passages` below.
>    - **Official lists** tab: `report.catalogue.top_matches` table and `analogues`.
>    - **ML** tab: probabilities as a bar chart; `report.ml.explanation.top_features` as a horizontal diverging bar
>      chart (positive = towards the class); label it "supporting signal only".
>    - **Conflicts & versions** tab: `report.conflicts`.
>    - **Limitations** and the disclaimer (`report.disclaimer`) always visible at the bottom.
>    - **Review** panel: reviewer name, role, decision (Accepted / Modified / Rejected / Needs info), final class
>      (only for Modified), comments (required for Modified and Rejected) → `POST /api/assessments/{id}/reviews`;
>      show API validation messages (HTTP 422 `detail`). Show existing reviews and `GET .../audit` as a timeline.
>    - Buttons: download Markdown (`GET .../report.md`), download JSON, view history (`GET .../history`).
> 4. **Assessments** list — table with search (`q`), filters for decision and review status, pagination.
> 5. **Reference** — tabs for catalogue search (`GET /api/catalogue/search?q=`), conflicts (`GET /api/conflicts`),
>    rules (`GET /api/rules`, click → `GET /api/rules/{id}` showing the provision text), documents and amendments.
>
> **Style:** clean, clinical, high-contrast; a persistent banner: "Decision support only — every classification
> requires review by a qualified regulatory professional."

## 3. Minimal client example (TypeScript)

```ts
const API = import.meta.env.VITE_API_BASE_URL;
const headers = { "Content-Type": "application/json", "X-API-Key": import.meta.env.VITE_API_KEY };

export async function createAssessment(body: Record<string, unknown>) {
  const r = await fetch(`${API}/api/assessments`, { method: "POST", headers, body: JSON.stringify(body) });
  if (!r.ok) throw new Error(JSON.stringify((await r.json()).detail));
  return r.json();            // { id, decision_status, proposed_class, confidence, report, ... }
}

export async function answerQuestions(id: string, updates: Record<string, boolean | string | null>) {
  const r = await fetch(`${API}/api/assessments/${id}/reassess`, {
    method: "POST", headers, body: JSON.stringify({ updates }) });
  return r.json();            // new revision
}
```

## 4. Request example

```json
POST /api/assessments
{
  "device_name": "Pulse oximeter",
  "intended_purpose": "Continuous SpO2 monitoring in critically ill patients",
  "is_ivd": false,
  "invasiveness": "non_invasive",
  "contact": "intact_skin",
  "power_source": "battery",
  "active_type": "diagnostic",
  "monitors_vital_processes": true,
  "vital_monitoring_immediate_danger": true
}
```
→ `PROPOSED`, class C (rule I-1(xiii)(c) agrees with the official list), with 3 open special-rule questions.
