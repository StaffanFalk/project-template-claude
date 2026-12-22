// The board's search and the "only what waits for the owner" filter. Every card carries
// its whole task, lower-cased, in data-search; done cards beyond the board's limit and the
// dropped ones are found too.
(function () {
  const input = document.getElementById("board-search");
  const waiting = document.getElementById("board-waiting");
  const hits = document.getElementById("board-hits");
  if (!input) return;
  const cards = [...document.querySelectorAll("#board .card")];
  const dropped = document.querySelector("#board details.dropped");
  function apply() {
    const words = input.value.trim().toLowerCase().split(/\s+/).filter(Boolean);
    const onlyWaiting = waiting.checked;
    const active = words.length > 0 || onlyWaiting;
    let shown = 0, inDropped = 0;
    cards.forEach(c => {
      const ok = words.every(w => c.dataset.search.includes(w)) &&
        (!onlyWaiting || c.dataset.status === "needs-info");
      // Without a search the old done cards stay hidden, as built.
      c.hidden = active ? !ok : c.hasAttribute("data-old");
      if (active && ok) {
        shown++;
        if (c.dataset.status === "dropped") inDropped++;
      }
    });
    if (dropped && active) dropped.open = inDropped > 0;
    hits.textContent = active ? `${shown} found` : "";
  }
  input.addEventListener("input", apply);
  waiting.addEventListener("change", apply);
})();
