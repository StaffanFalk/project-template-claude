
document.querySelectorAll("nav.sections").forEach(nav => {
  const btn = nav.querySelector(".toc-btn"), list = nav.querySelector(".toc-list");
  const cur = nav.querySelector(".toc-cur");
  const links = [...list.querySelectorAll("a")];
  const open = v => {
    list.hidden = !v;
    btn.setAttribute("aria-expanded", v);
    if (v) list.style.left = Math.max(16, btn.getBoundingClientRect().left) + "px";
  };
  btn.addEventListener("click", e => { e.stopPropagation(); open(list.hidden); });
  links.forEach(a => a.addEventListener("click", () => open(false)));
  document.addEventListener("click", e => { if (!nav.contains(e.target)) open(false); });
  document.addEventListener("keydown", e => { if (e.key === "Escape") open(false); });
  let pending = false;
  function spy() {
    pending = false;
    if (nav.closest(".view").hidden) return;
    const line = nav.offsetHeight + 20;
    let at = null;
    links.forEach(a => {
      const t = document.getElementById(decodeURIComponent(a.hash.slice(1)));
      if (t && t.getBoundingClientRect().top <= line) at = a;
    });
    links.forEach(a => a.classList.toggle("cur", a === at));
    cur.textContent = at ? "· " + at.textContent : "";
  }
  const later = () => { if (!pending) { pending = true; requestAnimationFrame(spy); } };
  addEventListener("scroll", later, { passive: true });
  addEventListener("hashchange", later);
  spy();
});
