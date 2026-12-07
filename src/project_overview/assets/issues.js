
(function () {
  const table = document.getElementById("iss-table");
  if (!table) return;
  const rows = [...table.tBodies[0].rows];
  const controls = [...document.querySelectorAll("#issues [data-filter]")];
  const RESOLVED = ["fixed", "wontfix"];
  function apply() {
    const f = Object.fromEntries(
      controls.map(c => [c.dataset.filter, c.value.trim().toLowerCase()]));
    const words = f.text ? f.text.split(/\s+/) : [];
    let shown = 0;
    rows.forEach(r => {
      const d = r.dataset;
      const ok =
        (f.status === "" ||
          (f.status === "unresolved" ? !RESOLVED.includes(d.status) : d.status === f.status)) &&
        (f.severity === "" || d.severity === f.severity) &&
        (f.kind === "" || d.kind === f.kind) &&
        (f.area === "" || d.area === f.area) &&
        // "I-1" means that issue, not I-10..I-19; other words match anywhere in the text.
        words.every(w => (/^i-\d+$/.test(w) ? d.ref === w : d.text.includes(w)));
      r.hidden = !ok;
      if (ok) shown++;
    });
    document.getElementById("iss-count").textContent = `Showing ${shown} of ${rows.length}`;
    document.getElementById("iss-none").hidden = shown > 0;
  }
  controls.forEach(c => c.addEventListener("input", apply));
  // A link to one issue (#issue-...) shows it even if the filters would hide it.
  function reveal() {
    const h = decodeURIComponent(location.hash.slice(1));
    if (!h.startsWith("issue-")) return;
    const r = document.getElementById(h);
    if (r && r.hidden) {
      controls.forEach(c => { c.value = ""; });
      apply();
      r.scrollIntoView();
    }
  }
  apply();
  addEventListener("hashchange", reveal);
  reveal();
})();
