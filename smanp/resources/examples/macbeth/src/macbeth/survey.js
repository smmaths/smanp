(function () {
  var CATEGORIES = ["very weak", "weak", "moderate", "strong", "very strong", "extreme"];
  function pairs(item) {
    var out = [];
    for (var i = 0; i < item.options.length; i++) {
      for (var j = i + 1; j < item.options.length; j++) out.push([item.options[i], item.options[j]]);
    }
    return out;
  }
  function key(a, b) { return a.id + "|" + b.id; }
  function range(low, high) {
    var start = CATEGORIES.indexOf(low);
    var stop = CATEGORIES.indexOf(high);
    if (start > stop) { var swap = start; start = stop; stop = swap; }
    return CATEGORIES.slice(start, stop + 1);
  }
  function render(host, item, draft, refresh) {
    host.innerHTML = "";
    draft.pairs = draft.pairs || {};
    pairs(item).forEach(function (pair) {
      var row = document.createElement("div");
      var label = document.createElement("div");
      label.textContent = pair[0].name + " vs " + pair[1].name;
      var relation = document.createElement("select");
      relation.appendChild(new Option("Unanswered", ""));
      relation.appendChild(new Option("Equal", "equal"));
      relation.appendChild(new Option(pair[0].name + " over " + pair[1].name, "L"));
      relation.appendChild(new Option(pair[1].name + " over " + pair[0].name, "R"));
      var low = document.createElement("select");
      var high = document.createElement("select");
      CATEGORIES.forEach(function (category) {
        low.appendChild(new Option(category, category));
        high.appendChild(new Option(category, category));
      });
      high.selectedIndex = CATEGORIES.length - 1;
      var current = draft.pairs[key(pair[0], pair[1])];
      if (current && current.equal) relation.value = "equal";
      else if (current && current.better === pair[0].id) {
        relation.value = "L";
        low.value = current.categories[0];
        high.value = current.categories[current.categories.length - 1];
      } else if (current && current.better === pair[1].id) {
        relation.value = "R";
        low.value = current.categories[0];
        high.value = current.categories[current.categories.length - 1];
      }
      function commit() {
        if (!relation.value) delete draft.pairs[key(pair[0], pair[1])];
        else if (relation.value === "equal") draft.pairs[key(pair[0], pair[1])] = { equal: true };
        else draft.pairs[key(pair[0], pair[1])] = {
          better: relation.value === "L" ? pair[0].id : pair[1].id,
          categories: range(low.value, high.value)
        };
        refresh();
      }
      relation.onchange = commit;
      low.onchange = commit;
      high.onchange = commit;
      row.appendChild(label);
      row.appendChild(relation);
      row.appendChild(low);
      row.appendChild(high);
      host.appendChild(row);
    });
  }
  function evaluate(item, draft) {
    var needed = item.options.length * (item.options.length - 1) / 2;
    var pairsDraft = (draft && draft.pairs) || {};
    var done = Object.keys(pairsDraft).length;
    if (done !== needed) return { payload: null, done: done, total: needed };
    return { payload: { pairs: pairsDraft }, done: done, total: needed };
  }
  return { render: render, evaluate: evaluate };
})
