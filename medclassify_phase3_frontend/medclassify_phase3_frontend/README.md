# MedClassify AI — Phase 3 frontend

React + TypeScript + Tailwind CSS (Vite) web app for the MedClassify FastAPI backend.
It has no runtime dependencies beyond React, so it builds the same way locally, on any static host, or in Lovable.

## Screens
| Route | What it's for |
|---|---|
| `#/` Work queue | assessments awaiting review first, then recent ones; summary of outcomes and reviewer agreement |
| `#/new` New assessment | form generated from `GET /api/form-spec`; sections and follow-up questions appear only when relevant; Yes / No / Unknown answers; live preview |
| `#/assessments/:id` Assessment | class seal, reasons, evidence (quoted rule text with page and version), rules, official-list matches, text-model explanation, conflicts, facts used; open questions → re-assess (new revision); human review with audit trail; Markdown/JSON download |
| `#/assessments` All assessments | search, outcome and review filters, pagination |
| `#/reference` Regulatory reference | classification-list search, list conflicts, First Schedule rules with their text, documents and amendments with version dates, full-text search |
| `#/settings` Settings | API address and key (saved in the browser), connection test, server capabilities |

## Run
```bash
cp .env.example .env        # VITE_API_BASE_URL and VITE_API_KEY
npm install
npm run dev                 # http://localhost:5173
npm run build               # type-checks, then writes dist/
```
The backend must allow the frontend's origin in `CORS_ORIGINS` (localhost:5173 is allowed by default).
The API address and key can also be set at runtime on the Settings page.

`dist/` is a pre-built copy (it points at `http://localhost:8000` until changed on the Settings page). It's a static
site: serve the folder with any web server, e.g. `python -m http.server 5173 -d dist`.

## Deploy
Any static host works (Vercel, Netlify, Cloudflare Pages, S3, nginx). Routing uses URL hashes, so no rewrite rules
are needed. Set `VITE_API_BASE_URL` and `VITE_API_KEY` as build-time environment variables, and add the site's URL to
the backend's `CORS_ORIGINS`.

## Using it with Lovable
Push this folder to a GitHub repository and connect it to a Lovable project, or start a Lovable project from the
prompt in the backend's `LOVABLE_INTEGRATION.md` and copy these `src/` files in. The stack (Vite, React, TypeScript,
Tailwind) matches what Lovable generates. Lovable's options for importing an existing repository change over time,
so check its current documentation for the GitHub import route.

## Structure
```
src/
  lib/api.ts          typed API client (base URL + X-API-Key; readable error messages)
  lib/types.ts        response types matching backend/openapi.json
  lib/hooks.ts        small query cache with invalidation (no extra libraries)
  lib/router.tsx      hash router
  components/         ClassSeal (A–D dial), UI primitives, tri-state toggle, charts, layout
  pages/              Dashboard, NewAssessment, AssessmentDetail, Assessments, Reference, Settings
scripts/local-build.mjs   fallback build with esbuild + Tailwind compiler (no Vite needed)
```

## Design notes
* Quoted regulatory text is set in IBM Plex Serif; everything the system says is in IBM Plex Sans.
* The risk scale colours (A green → D oxblood) are used only to mean a class, never as decoration.
* An abstention is shown as an empty, dashed seal: the UI never implies a class the engine didn't propose.
* "Unknown" is an answer, not a blank: unknown facts become open questions in the report.

Decision support only. Every proposed class needs review by a qualified regulatory professional.
