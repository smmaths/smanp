/* Shared sample data for Synthesis layout option mocks. */
window.SynthMock = (() => {
  const VIEWS = [
    { id: "vp_ops", name: "Operations" },
    { id: "vp_fin", name: "Finance" },
    { id: "vp_mkt", name: "Marketing" },
  ];
  const LIMITS = [
    ["calculus", "Calculus (pyanp default)"],
    ["hierarchy", "Hierarchy formula"],
    ["limit_sinks", "Limit sinks"],
    ["new_hierarchy", "New hierarchy"],
  ];
  const RESULTS = {
    standard: {
      average_then_limit: [
        ["McDonald's", 0.46],
        ["Burger King", 0.33],
        ["Wendy's", 0.21],
      ],
      limit_then_average: [
        ["McDonald's", 0.44],
        ["Burger King", 0.34],
        ["Wendy's", 0.22],
      ],
    },
    finance: {
      average_then_limit: [
        ["Burger King", 0.41],
        ["McDonald's", 0.38],
        ["Wendy's", 0.21],
      ],
      limit_then_average: [
        ["Burger King", 0.4],
        ["McDonald's", 0.39],
        ["Wendy's", 0.21],
      ],
    },
    per_vp: {
      average_then_limit: [
        ["McDonald's", 0.43],
        ["Wendy's", 0.3],
        ["Burger King", 0.27],
      ],
      limit_then_average: [
        ["Wendy's", 0.39],
        ["McDonald's", 0.36],
        ["Burger King", 0.25],
      ],
    },
  };

  function defaultState() {
    return {
      selected: "standard",
      detail: false,
      tab: "definition",
      expanded: null,
      synths: [
        {
          id: "standard",
          name: "Standard",
          locked: true,
          views: ["vp_ops", "vp_fin", "vp_mkt"],
          combine: "average_then_limit",
          limit: "calculus",
        },
        {
          id: "finance",
          name: "Finance only",
          locked: false,
          views: ["vp_fin"],
          combine: "average_then_limit",
          limit: "calculus",
        },
        {
          id: "per_vp",
          name: "Limit each view point",
          locked: false,
          views: ["vp_ops", "vp_fin", "vp_mkt"],
          combine: "limit_then_average",
          limit: "calculus",
        },
      ],
    };
  }

  function selected(state) {
    return state.synths.find((s) => s.id === state.selected) || state.synths[0];
  }

  function resultsFor(synth) {
    const table = RESULTS[synth.id] || RESULTS.standard;
    return table[synth.combine] || table.average_then_limit;
  }

  function metaFor(synth) {
    const names = VIEWS.filter((v) => synth.views.includes(v.id)).map((v) => v.name);
    const who = names.length === VIEWS.length ? "All perspectives" : names.join(", ");
    const combine =
      synth.combine === "average_then_limit"
        ? "Average locals → limit"
        : "Limit per VP → average";
    const limitLabel = (LIMITS.find(([id]) => id === synth.limit) || [, synth.limit])[1];
    return `${who} · ${combine} · ${limitLabel}`;
  }

  function railIcons(id) {
    const map = {
      setup: `<svg viewBox="0 0 24 24"><rect x="6" y="5" width="12" height="15" rx="2" fill="none" stroke="currentColor" stroke-width="1.7"/><path d="M9 5V4.2A1.2 1.2 0 0 1 10.2 3h3.6A1.2 1.2 0 0 1 15 4.2V5M9 11h6M9 14.5h4" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round"/></svg>`,
      structure: `<svg viewBox="0 0 24 24"><circle cx="6.5" cy="8" r="2.1" fill="none" stroke="currentColor" stroke-width="1.7"/><circle cx="17.5" cy="8" r="2.1" fill="none" stroke="currentColor" stroke-width="1.7"/><circle cx="12" cy="17" r="2.1" fill="none" stroke="currentColor" stroke-width="1.7"/><path d="M8.4 8.7 10.3 15.2M15.6 8.7 13.7 15.2M8.6 8h6.8" fill="none" stroke="currentColor" stroke-width="1.7"/></svg>`,
      data: `<svg viewBox="0 0 24 24"><rect x="4.5" y="5" width="15" height="14" rx="2" fill="none" stroke="currentColor" stroke-width="1.7"/><path d="M4.5 10h15M12 10v9" fill="none" stroke="currentColor" stroke-width="1.7"/></svg>`,
      synthesis: `<svg viewBox="0 0 24 24"><path d="M5.5 6.5h13L14.2 12.2V16.4l-4.4 1.8v-6z" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"/></svg>`,
      analysis: `<svg viewBox="0 0 24 24"><path d="M5 19V5.5M5 19h14" fill="none" stroke="currentColor" stroke-width="1.7"/><path d="M8.2 15.2 11.4 10.8l3 2.3L19 7.2" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round"/></svg>`,
      reports: `<svg viewBox="0 0 24 24"><path d="M7 4h7.2L18 7.8V19a1 1 0 0 1-1 1H7a1 1 0 0 1-1-1V5a1 1 0 0 1 1-1z" fill="none" stroke="currentColor" stroke-width="1.7"/><path d="M14 4v4h4M9 12.5h6M9 16h4" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round"/></svg>`,
    };
    return map[id] || "";
  }

  function shell(mainInner, status) {
    const stages = ["setup", "structure", "data", "synthesis", "analysis", "reports"];
    return `
      <header class="header">
        <div class="mark"></div>
        <div class="title">Big Burger</div>
        <div class="spacer"></div>
        <div class="status">${status}</div>
      </header>
      <nav class="rail">
        <div class="rail-stages">
          ${stages
            .map(
              (id) =>
                `<button class="${id === "synthesis" ? "on" : ""}" type="button">${railIcons(id)}<span>${
                  id[0].toUpperCase() + id.slice(1)
                }</span></button>`
            )
            .join("")}
        </div>
        <button class="rail-config" type="button"><span class="avatar">WA</span>Configuration</button>
      </nav>
      <div class="main">${mainInner}</div>`;
  }

  function renderScores(rows) {
    const max = Math.max(...rows.map((r) => r[1]), 0.01);
    return `<ul class="score-list">${rows
      .map(
        ([name, val], i) => `
      <li>
        <span class="rank">${i + 1}</span>
        <span class="name">${name}</span>
        <span class="val">${val.toFixed(2)}</span>
        <div class="bar"><i style="width:${(100 * val) / max}%"></i></div>
      </li>`
      )
      .join("")}</ul>`;
  }

  function renderEditorFields(s, { readonlyName = false } = {}) {
    return `
      <div class="field">
        <label>Name</label>
        <input type="text" value="${s.name.replace(/"/g, "&quot;")}" ${
          s.locked || readonlyName ? "readonly" : ""
        }>
      </div>
      <div class="field">
        <label>Perspectives</label>
        <div class="check-grid">
          ${VIEWS.map(
            (v) => `
            <label class="check ${s.locked ? "locked" : ""}">
              <input type="checkbox" ${s.views.includes(v.id) ? "checked" : ""} ${
                s.locked ? "disabled" : ""
              }>
              ${v.name}
            </label>`
          ).join("")}
        </div>
      </div>
      <div class="field">
        <label>How to combine perspectives</label>
        <div class="choice-row">
          <label class="choice ${s.combine === "average_then_limit" ? "on" : ""}">
            <input type="radio" name="combine" ${s.combine === "average_then_limit" ? "checked" : ""}>
            <div>
              <strong>Average locals, then one limit matrix</strong>
              <span>Average each comparison across selected perspectives, then one limit.</span>
            </div>
          </label>
          <label class="choice ${s.combine === "limit_then_average" ? "on" : ""}">
            <input type="radio" name="combine" ${s.combine === "limit_then_average" ? "checked" : ""}>
            <div>
              <strong>Limit per perspective, then average scores</strong>
              <span>Synthesize each perspective, then average alternative scores.</span>
            </div>
          </label>
        </div>
      </div>
      <div class="field">
        <label>Limit matrix</label>
        <select>
          ${LIMITS.map(
            ([id, label]) =>
              `<option value="${id}" ${s.limit === id ? "selected" : ""}>${label}</option>`
          ).join("")}
        </select>
      </div>`;
  }

  function bindSelect(state, render) {
    document.querySelectorAll("[data-select]").forEach((btn) => {
      btn.addEventListener("click", () => {
        state.selected = btn.getAttribute("data-select");
        if (btn.hasAttribute("data-open-detail")) state.detail = true;
        render();
      });
    });
  }

  return {
    VIEWS,
    LIMITS,
    RESULTS,
    defaultState,
    selected,
    resultsFor,
    metaFor,
    shell,
    renderScores,
    renderEditorFields,
    bindSelect,
  };
})();
