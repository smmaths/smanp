(function () {
  function groups(draft) {
    var ranks = [];
    (draft.order || []).forEach(function (id, index) {
      if (!index || !draft.ties[id]) ranks.push([]);
      ranks[ranks.length - 1].push(id);
    });
    return ranks;
  }

  function load(item, payload) {
    var draft = {order: [], ties: {}, white_cards: payload.white_cards.slice(), z: payload.z, confirmed: true};
    payload.ranks.forEach(function (rank) {
      rank.forEach(function (id, index) {
        draft.order.push(id);
        draft.ties[id] = index > 0;
      });
    });
    return draft;
  }

  function render(host, item, draft, refresh) {
    host.replaceChildren();
    draft.order = draft.order || item.options.map(function (o) { return o.id; });
    draft.ties = draft.ties || {};
    draft.white_cards = draft.white_cards || [];
    if (draft.z === undefined) draft.z = 4;
    function reorder() {
      draft.confirmed = false;
      draft.white_cards = [];
      render(host, item, draft, refresh);
      refresh();
    }
    draft.order.forEach(function (id, index) {
      var row = document.createElement("div");
      row.textContent = item.options.find(function (o) { return o.id === id; }).name + " ";
      if (index) {
        var up = document.createElement("button");
        up.textContent = "Move up";
        up.onclick = function () {
          draft.order.splice(index, 1);
          draft.order.splice(index - 1, 0, id);
          draft.ties = {};
          reorder();
        };
        row.appendChild(up);
        var label = document.createElement("label");
        var tie = document.createElement("input");
        tie.type = "checkbox";
        tie.checked = !!draft.ties[id];
        tie.onchange = function () { draft.ties[id] = tie.checked; reorder(); };
        label.append(tie, " Tie with previous");
        row.appendChild(label);
      }
      host.appendChild(row);
    });
    function number(name, value, min, step, set) {
      var label = document.createElement("label");
      var input = document.createElement("input");
      input.type = "number";
      input.min = min;
      input.step = step;
      input.value = value;
      input.oninput = function () {
        set(input.value === "" ? null : Number(input.value));
        draft.confirmed = false;
        refresh();
      };
      label.append(name, input);
      host.appendChild(label);
    }
    groups(draft).slice(1).forEach(function (_, i) {
      if (draft.white_cards[i] === undefined) draft.white_cards[i] = 0;
      number("White cards after rank " + (i + 1), draft.white_cards[i], 0, 1,
             function (value) { draft.white_cards[i] = value; });
    });
    if (groups(draft).length > 1) {
      number("Best to worst ratio", draft.z, 1, "any", function (value) { draft.z = value; });
    } else {
      draft.z = 4; // Neutral placeholder for the existing payload format.
    }
    var confirm = document.createElement("button");
    confirm.textContent = "Confirm ranking";
    confirm.onclick = function () { draft.confirmed = true; refresh(); };
    host.appendChild(confirm);
  }
  function evaluate(item, draft) {
    var ranks = groups(draft);
    var gaps = draft.white_cards || [];
    var valid = draft.confirmed && draft.order.length === item.options.length &&
      Number.isFinite(draft.z) && draft.z > 1 && gaps.length === ranks.length - 1 &&
      gaps.every(function (gap) { return Number.isInteger(gap) && gap >= 0; });
    return {payload: valid ? {ranks: ranks, white_cards: gaps, z: draft.z} : null,
            done: valid ? item.options.length : 0, total: item.options.length};
  }
  return {render: render, evaluate: evaluate, load: load};
})
