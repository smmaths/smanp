(function () {
  function render(host, item, draft, refresh) {
    host.innerHTML = "";
    var area = document.createElement("textarea");
    area.rows = 8;
    area.style.width = "100%";
    area.value = (draft && draft.markdown) || "";
    area.oninput = function () { draft.markdown = area.value; refresh(); };
    host.appendChild(area);
  }
  function evaluate(item, draft) {
    var text = (draft && draft.markdown) || "";
    if (!text.trim()) return { payload: null, done: 0, total: 1 };
    return { payload: { markdown: text }, done: 1, total: 1 };
  }
  return { render: render, evaluate: evaluate };
})
