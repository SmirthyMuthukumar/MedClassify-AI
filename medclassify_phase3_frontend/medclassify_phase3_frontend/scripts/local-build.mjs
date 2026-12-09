// Fallback build without Vite (used where npm install is unavailable):
//   node scripts/local-build.mjs [--api http://localhost:8000] [--key KEY]
// Bundles with esbuild and compiles Tailwind v4 directly. The normal route is `npm run build`.
import { build } from "esbuild";
import { compile } from "tailwindcss";
import fs from "node:fs";
import path from "node:path";
import { createRequire } from "node:module";

const root = path.resolve(path.dirname(new URL(import.meta.url).pathname), "..");
const out = path.join(root, "dist");
const arg = (n) => { const i = process.argv.indexOf(n); return i > 0 ? process.argv[i + 1] : undefined; };
fs.rmSync(out, { recursive: true, force: true });
fs.mkdirSync(path.join(out, "assets"), { recursive: true });

await build({
  entryPoints: [path.join(root, "src/main.tsx")], bundle: true, minify: true, format: "esm", target: "es2022",
  outfile: path.join(out, "assets/app.js"), jsx: "automatic", loader: { ".css": "empty" },
  define: {
    "process.env.NODE_ENV": '"production"',
    "import.meta.env.VITE_API_BASE_URL": JSON.stringify(arg("--api") ?? ""),
    "import.meta.env.VITE_API_KEY": JSON.stringify(arg("--key") ?? ""),
  },
  logLevel: "warning",
});

// Tailwind: collect candidate class names from the sources, then compile.
const require = createRequire(import.meta.url);
const twDir = path.dirname(require.resolve("tailwindcss/package.json"));
const candidates = new Set();
const walk = (d) => fs.readdirSync(d, { withFileTypes: true }).forEach((e) => {
  const p = path.join(d, e.name);
  if (e.isDirectory()) walk(p); else if (/\.(tsx?|html)$/.test(e.name)) {
    for (const t of fs.readFileSync(p, "utf8").split(/[\s"'`{}()<>,;=]+/)) if (t) candidates.add(t);
  }
});
walk(path.join(root, "src"));
const css = fs.readFileSync(path.join(root, "src/index.css"), "utf8");
const compiler = await compile(css, {
  base: root,
  loadStylesheet: async (id, base) => {
    const p = id === "tailwindcss" ? path.join(twDir, "index.css") : path.resolve(base, id);
    return { content: fs.readFileSync(p, "utf8"), base: path.dirname(p), path: p };
  },
});
fs.writeFileSync(path.join(out, "assets/app.css"), compiler.build([...candidates]));

const html = fs.readFileSync(path.join(root, "index.html"), "utf8")
  .replace('<script type="module" src="/src/main.tsx"></script>', '<script type="module" src="./assets/app.js"></script>')
  .replace("</head>", '  <link rel="stylesheet" href="./assets/app.css" />\n  </head>')
  .replace('href="/favicon.svg"', 'href="./favicon.svg"');
fs.writeFileSync(path.join(out, "index.html"), html);
fs.copyFileSync(path.join(root, "public/favicon.svg"), path.join(out, "favicon.svg"));
const kb = (f) => (fs.statSync(path.join(out, f)).size / 1024).toFixed(0) + " KB";
console.log(`dist/ built: app.js ${kb("assets/app.js")}, app.css ${kb("assets/app.css")}`);
