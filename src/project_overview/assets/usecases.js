
(function () {
  const table = document.getElementById("uc-table");
  if (!table) return;
  const rows = [...table.tBodies[0].rows];
  const controls = [...document.querySelectorAll("#usecases [data-filter]")];
  function apply() {
    const f = Object.fromEntries(
      controls.map(c => [c.dataset.filter, c.value.trim().toLowerCase()]));
    const words = f.text ? f.text.split(/\s+/) : [];
    let shown = 0;
    rows.forEach(r => {
      const d = r.dataset;
      const ok = ["role", "status", "kind", "result"].every(k => f[k] === "" || d[k] === f[k]) &&
        words.every(w => (/^uc-\d+$/.test(w) ? d.ref === w : d.text.includes(w)));
      r.hidden = !ok;
      if (ok) shown++;
    });
    document.getElementById("uc-count").textContent = `Showing ${shown} of ${rows.length}`;
    document.getElementById("uc-none").hidden = shown > 0;
  }
  controls.forEach(c => c.addEventListener("input", apply));
  apply();
})();
