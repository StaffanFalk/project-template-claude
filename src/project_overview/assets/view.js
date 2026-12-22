
function viewOf(h) {
  if (h === "" || h === "about") return "pitch";
  if (h === "guide" || h.startsWith("g-")) return "guide";
  if (document.getElementById("view-devguide") && (h === "devguide" || h.startsWith("dg-")))
    return "devguide";
  return "project";
}
// Anchors land below the sticky section bar of the visible view, whatever its height.
function navOffset() {
  const nav = document.querySelector(".view:not([hidden]) nav.sections");
  document.documentElement.style.scrollPaddingTop = ((nav ? nav.offsetHeight : 0) + 12) + "px";
}
function showView() {
  const h = decodeURIComponent(location.hash.slice(1));
  const view = viewOf(h);
  document.querySelectorAll(".view").forEach(v => { v.hidden = v.id !== "view-" + view; });
  document.querySelectorAll(".tabs a").forEach(a =>
    a.setAttribute("aria-current", a.dataset.view === view ? "page" : "false"));
  if (view === "project") dispatchEvent(new Event("project-shown"));
  navOffset();
  const el = view !== "pitch" && h !== view ? document.getElementById(h) : null;
  if (el) el.scrollIntoView(); else scrollTo(0, 0);
}
addEventListener("resize", navOffset);
addEventListener("hashchange", showView);
showView();
