
(function () {
  const KEY = "project-overview-seen";
  const entries = [...document.querySelectorAll("[data-done]")];
  const newest = entries.map(e => e.dataset.done).sort().pop();
  let seen = null;
  try { seen = localStorage.getItem(KEY); } catch (e) {}
  if (seen) {
    entries.forEach(e => e.classList.toggle("is-new", e.dataset.done > seen));
    const n = document.querySelectorAll("#changes li.is-new").length;
    const note = document.getElementById("cl-note");
    note.textContent = n
      ? `${n} ${n === 1 ? "item has" : "items have"} been finished since your last visit.`
      : "Nothing new since your last visit.";
    note.hidden = false;
  }
  try { if (newest) localStorage.setItem(KEY, newest); } catch (e) {}
})();
