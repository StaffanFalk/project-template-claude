
import mermaid from "https://cdn.jsdelivr.net/npm/mermaid@11/dist/mermaid.esm.min.mjs";
// Initialise at once: otherwise Mermaid renders every diagram on page load by itself,
// including those in the hidden project view, where it cannot measure anything.
const dark = matchMedia("(prefers-color-scheme: dark)").matches;
mermaid.initialize({startOnLoad: false, theme: dark ? "dark" : "neutral",
  flowchart: {htmlLabels: true, curve: "basis"}});
let rendered = false;
async function render() {
  if (rendered || document.getElementById("view-project").hidden) return;
  rendered = true;
  // Let the browser lay out the view that was just shown; Mermaid measures text.
  await new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)));
  const css = getComputedStyle(document.documentElement);
  const v = n => css.getPropertyValue(n).trim();
  await mermaid.run();
  drawGraph();
}

// ── Dependency graph: scope buttons and zoom ────────────────────────────────
const graphData = JSON.parse(document.getElementById("graph-data")?.textContent || "[]");
let scope = "current", zoom = 1, natural = 0, gid = 0;
function graphSource() {
  const by = Object.fromEntries(graphData.map(n => [n.id, n]));
  let keep;
  if (scope === "all") keep = new Set(graphData.map(n => n.id));
  else {
    const core = graphData.filter(n => scope === "current" ? n.current
      : ["planned", "needs-info", "doing", "review", "idea"].includes(n.status));
    keep = new Set(core.map(n => n.id));
    core.forEach(n => n.deps.forEach(d => keep.add(d)));  // direct prerequisites
  }
  const css = getComputedStyle(document.documentElement);
  const v = n => css.getPropertyValue(n).trim();
  const lines = ["flowchart LR"];
  graphData.filter(n => keep.has(n.id)).forEach(n => {
    const ref = n.ref ? `<b>${n.ref}</b> ` : "";
    lines.push(`  ${n.id}["${ref}${n.label}"]:::${n.status}`);
  });
  graphData.filter(n => keep.has(n.id)).forEach(n =>
    n.deps.filter(d => keep.has(d) && by[d]).forEach(d => lines.push(`  ${d} --> ${n.id}`)));
  ["done", "review", "doing", "planned", "needs-info", "idea", "dropped", "question"]
    .forEach(s => lines.push(
    `  classDef ${s} fill:${v("--s-" + s)},color:${v("--on-" + s)},stroke:${s === "idea"
      ? v("--muted") + ",stroke-dasharray:4 3" : "none"}`));
  return lines.join("\n");
}
// Mermaid measures the text, so it needs the fonts and a frame with a width; in an
// embedding page the frame can still be 0 wide on the first try. Then draw again as soon
// as it has a size (graphPending + the ResizeObserver below).
let graphPending = false;
async function drawGraph() {
  const box = document.getElementById("graph");
  const wrap = document.getElementById("graph-wrap");
  if (!box || document.getElementById("view-project").hidden) return;
  await document.fonts.ready;
  if (!wrap.clientWidth) { graphPending = true; return; }
  const { svg } = await mermaid.render("depgraph" + (++gid), graphSource());
  box.innerHTML = svg;
  const el = box.querySelector("svg");
  el.style.maxWidth = "none";
  natural = el.viewBox.baseVal.width;
  if (!(natural > 50)) { graphPending = true; box.innerHTML = ""; return; }
  graphPending = false;
  // Fit the width when the text stays readable, else keep the real size (scroll).
  const fit = document.getElementById("graph-wrap").clientWidth / natural;
  zoom = Math.min(1, Math.max(fit, 0.75));
  applyZoom();
}
function applyZoom() {
  const el = document.querySelector("#graph svg");
  if (!el) return;
  el.style.width = Math.round(natural * zoom) + "px";
  el.style.height = "auto";
}
const graphWrap = document.getElementById("graph-wrap");
if (graphWrap) new ResizeObserver(() => {
  if (graphPending && graphWrap.clientWidth) drawGraph();
}).observe(graphWrap);
const graphBtns = sel => document.querySelectorAll("#dependencies " + sel);
graphBtns("[data-scope]").forEach(b => b.addEventListener("click", () => {
  scope = b.dataset.scope;
  graphBtns("[data-scope]").forEach(x =>
    x.setAttribute("aria-pressed", x === b));
  drawGraph();
}));
graphBtns("[data-zoom]").forEach(b => b.addEventListener("click", () => {
  const d = +b.dataset.zoom;
  zoom = d === 0 ? Math.min(1, document.getElementById("graph-wrap").clientWidth / natural)
                 : Math.min(2, Math.max(0.2, zoom * (d > 0 ? 1.25 : 0.8)));
  applyZoom();
}));
addEventListener("project-shown", render);
render();
