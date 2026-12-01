if (location.search.includes("bare")) document.body.classList.add("bare");

const ANPMock = (() => {
  const stages = [
    { id: "setup", label: "Setup", subs: [
      ["context", "Context"],
      ["alts", "Alternatives"],
      ["perspective", "View Points"],
      ["files", "Attachments"],
    ]},
    { id: "structure", label: "Structure", subs: [], pane: "canvas" },
    { id: "data", label: "Data", subs: [], pane: "comparisons" },
    { id: "synthesis", label: "Synthesis", subs: [
      ["formulas", "Synthesizers"],
      ["compare", "Compare"],
    ]},
    { id: "analysis", label: "Analysis", subs: [
      ["sensitivity", "Sensitivity"],
      ["influence", "Influence"],
      ["montecarlo", "Monte Carlo"],
    ]},
    { id: "reports", label: "Reports", subs: [
      ["brief", "Brief"],
      ["attached", "Attached reports"],
    ]},
  ];

  const methods = [
    ["pairwise", "Pairwise"],
    ["simplified", "Simplified pairwise"],
    ["direct", "Direct"],
    ["ratings", "Ratings"],
    ["ranking", "Ranking"],
    ["ranking-ties", "Ranking with ties"],
  ];

  const state = {
    layout: "rail",
    stage: "setup",
    sub: "alts",
    network: "root",
    contextMode: "edit",
    comparison: null,
    typeMenu: null,
    types: { price: "pairwise", fuel: "ranking", clusters: "direct" },
    host: null,
  };

  function stageById(id) {
    return stages.find((s) => s.id === id);
  }

  function go(stage, sub) {
    const found = stageById(stage);
    state.stage = stage;
    state.sub = found.subs.length ? (sub || found.subs[0][0]) : null;
    state.comparison = null;
    draw();
  }

  function hasSubs() {
    if (state.stage === "config") return true;
    const stage = stageById(state.stage);
    return Boolean(stage && stage.subs.length);
  }

  function currentPane() {
    if (state.stage === "config") return state.sub;
    const stage = stageById(state.stage);
    if (!stage.subs.length) return stage.pane;
    return state.sub;
  }

  function methodName(id) {
    const found = methods.find(([key]) => key === id);
    return found ? found[1] : id;
  }

  function onClick(event) {
    const setType = event.target.closest("[data-set-type]");
    if (setType && state.host.contains(setType)) {
      state.types[setType.dataset.typeFor] = setType.dataset.setType;
      state.typeMenu = null;
      draw();
      return;
    }
    const typeBtn = event.target.closest("[data-type-for]");
    if (typeBtn && state.host.contains(typeBtn)) {
      const id = typeBtn.dataset.typeFor;
      state.typeMenu = state.typeMenu === id ? null : id;
      draw();
      return;
    }
    const cmpBtn = event.target.closest("[data-cmp]");
    if (cmpBtn && state.host.contains(cmpBtn)) {
      state.stage = "data";
      state.sub = null;
      state.comparison = cmpBtn.dataset.cmp;
      state.typeMenu = null;
      draw();
      return;
    }
    const modeBtn = event.target.closest("[data-mode]");
    if (modeBtn && state.host.contains(modeBtn)) {
      state.contextMode = modeBtn.dataset.mode;
      draw();
      return;
    }
    const netBtn = event.target.closest("[data-net]");
    if (netBtn && state.host.contains(netBtn)) {
      state.network = netBtn.dataset.net;
      if (state.stage !== "structure") go("structure");
      else draw();
      return;
    }
    const stageBtn = event.target.closest("[data-stage], [data-config]");
    if (!stageBtn || !state.host.contains(stageBtn)) return;
    if (stageBtn.dataset.config) {
      state.stage = "config";
      state.sub = "general";
      draw();
      return;
    }
    const stage = stageBtn.dataset.stage;
    const sub = stageBtn.dataset.sub;
    if (stageBtn.dataset.scroll === "1") {
      go(stage, sub);
      const main = state.host.querySelector(".main");
      const el = state.host.querySelector("#sec-" + sub);
      if (main && el) main.scrollTop = el.offsetTop;
      return;
    }
    go(stage, sub);
  }

  function header() {
    return `
      <header class="header">
        <div class="mark">AN</div>
        <div class="title">
          <strong>Fleet vehicles</strong>
          <span>Saint Martin ANP</span>
        </div>
        ${state.layout === "inspector" ? `<div class="stages seg">${stagePills()}</div>` : ""}
        <div class="spacer"></div>
        <div class="saved">Saved</div>
      </header>`;
  }

  function stagePills() {
    return stages.map((s) =>
      `<button class="${s.id === state.stage ? "on" : ""}" data-stage="${s.id}">${s.label}</button>`
    ).join("");
  }

  function stageButtons(cls) {
    return `<div class="${cls}">${stagePills()}</div>`;
  }

  function subButtons(extraClass) {
    if (state.stage === "config") {
      return `<button class="on" data-config="1">General</button>`;
    }
    const stage = stageById(state.stage);
    return stage.subs.map(([id, label]) =>
      `<button class="${extraClass || ""} ${id === state.sub ? "on" : ""}" data-stage="${state.stage}" data-sub="${id}">${label}</button>`
    ).join("");
  }

  function clusters() {
    const card = (kind, title, names) => `
      <div class="cluster ${kind}">
        <header>${title}</header>
        ${names.map((name) => `<div class="node">${name}</div>`).join("")}
      </div>`;
    return `
      <div class="net">
        ${card("benefits", "Benefits", ["Fuel", "Uptime", "Image"])}
        <div class="links"><div class="linkline"><span>links</span></div></div>
        ${card("costs", "Costs", ["Purchase price", "Energy", "Training"])}
        <div class="links"><button class="junction" data-net="price" title="Open the Purchase price subnetwork"></button></div>
        ${card("alts", "Alternatives", ["Electric", "Hybrid", "Diesel"])}
      </div>`;
  }

  function comparisonRow(id, title) {
    const menu = state.typeMenu === id
      ? `<div class="type-menu">${methods.map(([key, label]) =>
          `<button class="${state.types[id] === key ? "on" : ""}" data-set-type="${key}" data-type-for="${id}">${label}</button>`
        ).join("")}</div>`
      : "";
    return `
      <div class="cmp cmp-row">
        <button class="cmp-open" data-cmp="${id}"><span class="name">${title}</span></button>
        <button class="pill ${state.typeMenu === id ? "on" : ""}" data-type-for="${id}">${methodName(state.types[id])}</button>
        ${menu}
      </div>`;
  }

  function judgmentPane(id) {
    const titles = {
      price: "Purchase price → Alternatives",
      fuel: "Fuel → Alternatives",
      clusters: "Clusters in Fleet vehicles",
    };
    const body = {
      pairwise: `
        <p class="lead">Operations. Matrix and questionnaire are the same pairwise data.</p>
        <div class="matrix">
          <div></div><div class="h">Electric</div><div class="h">Hybrid</div><div class="h">Diesel</div>
          <div class="h">Electric</div><div>1</div><div>3</div><div>7</div>
          <div class="h">Hybrid</div><div>1/3</div><div>1</div><div>3</div>
          <div class="h">Diesel</div><div>1/7</div><div>1/3</div><div>1</div>
        </div>`,
      ranking: `
        <p class="lead">Operations. Drag the alternatives into order.</p>
        <div class="cmp"><span class="name">1. Electric</span></div>
        <div class="cmp"><span class="name">2. Hybrid</span></div>
        <div class="cmp"><span class="name">3. Diesel</span></div>`,
      direct: `
        <p class="lead">Operations. Enter a score for each item.</p>
        <div class="cmp"><span class="name">Electric</span><span class="meta">0.50</span></div>
        <div class="cmp"><span class="name">Hybrid</span><span class="meta">0.30</span></div>
        <div class="cmp"><span class="name">Diesel</span><span class="meta">0.20</span></div>`,
      simplified: `
        <p class="lead">Operations. Strongly prefer, prefer, neutral, prefer the other, strongly prefer the other.</p>`,
      ratings: `
        <p class="lead">Operations. A verbal or numeric scale. The scale is shared by every view point.</p>`,
      "ranking-ties": `
        <p class="lead">Operations. Drag into order. Items on the same level are tied.</p>`,
    };
    return `
      <div class="crumbs">
        <button data-cmp="">Comparisons</button>
        <span>/</span>
        <button class="here">${titles[id]}</button>
      </div>
      <h2>${titles[id]}</h2>
      ${body[state.types[id]] || body.pairwise}`;
  }

  function pane(id) {
    const blocks = {
      alts: `
        <h2>Alternatives</h2>
        <p class="lead">Nodes of the Alternatives cluster. Name, description, and files.</p>
        ${["Electric vans", "Hybrid vans", "Diesel vans"].map((n) =>
          `<div class="row"><div class="swatch" style="background:#e6eef8"></div><div><div class="name">${n}</div><div class="meta" style="margin:0">Short description</div></div><span class="chip">2 files</span></div>`
        ).join("")}`,
      context: `
        <div class="sheet-head">
          <div>
            <h2>Context</h2>
            <p class="lead">Write the background for this decision in markdown: the problem, goals, constraints, and anything a reader needs to understand before judging alternatives. Edit and View are the same document.</p>
          </div>
          <div class="mode-toggle">
            <button class="${state.contextMode === "edit" ? "on" : ""}" data-mode="edit">Edit</button>
            <button class="${state.contextMode === "view" ? "on" : ""}" data-mode="view">View</button>
          </div>
        </div>
        <div class="pane context-doc">
          ${state.contextMode === "edit"
            ? "<p># Fleet decision<br><br>Replace diesel vans in the regional fleet…</p>"
            : "<p><strong>Fleet decision</strong><br><br>Replace diesel vans in the regional fleet…</p>"}
        </div>`,
      files: `
        <h2>Attachments</h2>
        <p class="lead">Files on the decision itself. Alternative files stay on each alternative.</p>
        <div class="file"><div class="name">fleet-costs.xlsx</div><span class="meta">Spreadsheet</span></div>
        <div class="file"><div class="name">maintenance-notes.docx</div><span class="meta">Document</span></div>`,
      canvas: state.network === "price" ? `
        <div class="crumbs">
          <button data-net="root">Fleet vehicles</button>
          <span>/</span>
          <button class="here" data-net="price">Costs → Purchase price</button>
        </div>
        <p class="lead">Opened on this canvas. Connections and subnetworks are created here too.</p>
        <div class="cluster" style="max-width:280px">
          <header style="background:#f8efe3">Price factors</header>
          <div class="node">Sticker</div>
          <div class="node">Incentives</div>
          <div class="node">Residual</div>
        </div>` : `
        <div class="crumbs">
          <button class="here" data-net="root">Fleet vehicles</button>
        </div>
        <p class="lead">Create connections on the canvas. The circle opens a subnetwork here.</p>
        ${clusters()}`,
      perspective: `
        <h2>View Points</h2>
        <p class="lead">A unique name. It may be a person or a label. Every view point uses the same method for a comparison.</p>
        <div class="person"><div class="name">Operations</div><span class="chip">Selected</span></div>
        <div class="person"><div class="name">Finance</div><span class="meta">Not started on 2 comparisons</span></div>`,
      comparisons: state.comparison ? judgmentPane(state.comparison) : `
        <h2>Comparisons</h2>
        <p class="lead">Click a comparison to enter its judgments. Click the pill to change its type.</p>
        ${comparisonRow("price", "Purchase price → Alternatives")}
        ${comparisonRow("fuel", "Fuel → Alternatives")}
        ${comparisonRow("clusters", "Clusters in Fleet vehicles")}`,
      formulas: `
        <h2>Synthesizers</h2>
        <p class="lead">The standard one uses all perspectives. Others restrict perspectives or change combine order / limit method.</p>
        <div class="synth"><div class="name">Standard</div><span class="meta">All perspectives</span></div>
        <div class="synth"><div class="name">Finance only</div><span class="meta">One perspective</span></div>`
      compare: `
        <h2>Compare</h2>
        <p class="lead">Scores, ranks, or the top of the list, across synthesizers.</p>
        <div class="two">
          <div class="pane"><h3>Standard</h3><p>Electric 0.46<br>Hybrid 0.33<br>Diesel 0.21</p></div>
          <div class="pane"><h3>Finance only</h3><p>Hybrid 0.41<br>Electric 0.38<br>Diesel 0.21</p></div>
        </div>`,
      sensitivity: `
        <h2>Sensitivity</h2>
        <p class="lead">Uses a synthesizer from the previous stage.</p>
        <div class="bars"><div class="bar" style="height:70%"><span>Electric</span></div><div class="bar" style="height:48%;opacity:.7"><span>Hybrid</span></div><div class="bar" style="height:30%;opacity:.45"><span>Diesel</span></div></div>`,
      influence: `
        <h2>Influence</h2>
        <p class="lead">Which nodes move the alternative scores.</p>
        <div class="cmp"><div class="name">Purchase price</div><span class="meta">High</span></div>
        <div class="cmp"><div class="name">Fuel</div><span class="meta">Medium</span></div>`,
      montecarlo: `
        <h2>Monte Carlo</h2>
        <p class="lead">Spread of alternative scores for the chosen synthesizer.</p>
        <div class="bars"><div class="bar" style="height:40%;opacity:.5"></div><div class="bar" style="height:80%"></div><div class="bar" style="height:55%;opacity:.7"></div></div>`,
      brief: `
        <h2>Brief</h2>
        <p class="lead">Markdown the agent reads. The app stores it and does not launch the agent.</p>
        <div class="pane"><p>Write the recommendation for the operations director. Use the standard synthesizer. Explain the top alternative and the closest runner-up.</p></div>`,
      general: `
        <h2>Configuration</h2>
        <p class="lead">Account and app settings. Opened from the picture at the bottom of the rail.</p>
        <div class="row"><span class="avatar lg">WA</span><div><div class="name">Profile</div><div class="meta" style="margin:0">Name, sign-in, and appearance</div></div></div>`,
      attached: `
        <h2>Attached reports</h2>
        <p class="lead">Any file type. PDF is the one the app previews.</p>
        <div class="file"><div class="name">fleet-recommendation.pdf</div><span class="chip">Preview</span></div>
        <div class="file"><div class="name">fleet-recommendation.docx</div><span class="meta">Download</span></div>`,
    };
    return `<div class="sheet">${blocks[id] || ""}</div>`;
  }

  const railIcons = {
    setup: `<svg viewBox="0 0 24 24" aria-hidden="true"><rect x="6" y="5" width="12" height="15" rx="2"/><path d="M9 5V4.2A1.2 1.2 0 0 1 10.2 3h3.6A1.2 1.2 0 0 1 15 4.2V5"/><path d="M9 11h6M9 14.5h4"/></svg>`,
    structure: `<svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="6.5" cy="8" r="2.1"/><circle cx="17.5" cy="8" r="2.1"/><circle cx="12" cy="17" r="2.1"/><path d="M8.4 8.7 10.3 15.2M15.6 8.7 13.7 15.2M8.6 8h6.8"/></svg>`,
    data: `<svg viewBox="0 0 24 24" aria-hidden="true"><rect x="4.5" y="5" width="15" height="14" rx="2"/><path d="M4.5 10h15M12 10v9"/></svg>`,
    synthesis: `<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M5.5 6.5h13L14.2 12.2V16.4l-4.4 1.8v-6z"/></svg>`,
    analysis: `<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M5 19V5.5M5 19h14"/><path d="M8.2 15.2 11.4 10.8l3 2.3L19 7.2"/></svg>`,
    reports: `<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M7 4h7.2L18 7.8V19a1 1 0 0 1-1 1H7a1 1 0 0 1-1-1V5a1 1 0 0 1 1-1z"/><path d="M14 4v4h4M9 12.5h6M9 16h4"/></svg>`,
  };

  function railNav() {
    const buttons = stages.map((s) =>
      `<button class="${s.id === state.stage ? "on" : ""}" data-stage="${s.id}">${railIcons[s.id] || ""}<span>${s.label}</span></button>`
    ).join("");
    return `<nav class="rail"><div class="rail-stages">${buttons}</div><button class="rail-config ${state.stage === "config" ? "on" : ""}" data-config="1"><span class="avatar">WA</span>Configuration</button></nav>`;
  }

  function rail() {
    return `
      ${header()}
      ${railNav()}
      ${hasSubs() ? `<nav class="subnav">${subButtons()}</nav>` : ""}
      <section class="main">${pane(currentPane())}</section>`;
  }

  function railTop() {
    return `
      ${header()}
      ${railNav()}
      ${hasSubs() ? `<nav class="subbar">${subButtons()}</nav>` : ""}
      <section class="main">${pane(currentPane())}</section>`;
  }

  function top() {
    return `
      ${header()}
      <nav class="stagebar">${stagePills()}</nav>
      ${hasSubs() ? `<nav class="pills">${subButtons()}</nav>` : ""}
      <section class="main">${pane(currentPane())}</section>`;
  }

  function outline() {
    const tree = stages.map((s) => {
      if (!s.subs.length) {
        return `<div class="group"><button class="${state.stage === s.id ? "on" : ""}" data-stage="${s.id}">${s.label}</button></div>`;
      }
      const kids = s.subs.map(([id, label]) =>
        `<button class="child ${s.id === state.stage && id === state.sub ? "on" : ""}" data-stage="${s.id}" data-sub="${id}">${label}</button>`
      ).join("");
      return `<div class="group"><div class="kicker">${s.label}</div>${kids}</div>`;
    }).join("");
    return `
      ${header()}
      <nav class="tree">${tree}</nav>
      <section class="main">${pane(currentPane())}</section>`;
  }

  function inspector() {
    const tools = ["Select", "Cluster", "Connect", "Note"].map((t, i) =>
      `<button class="${i === 0 ? "on" : ""}">${t}</button>`
    ).join("");
    const stage = stageById(state.stage);
    const cards = stage.subs.map(([id, label]) =>
      `<button class="block ${id === state.sub ? "on" : ""}" data-stage="${state.stage}" data-sub="${id}">${label}</button>`
    ).join("");
    const side = stage.subs.length
      ? `${cards}<div style="margin-top:12px">${pane(state.sub)}</div>`
      : `<p class="lead">${stage.id === "data" ? "Click a comparison to enter its judgments." : "Connections and subnetworks are created on the canvas. The breadcrumb shows where you are."}</p>`;
    return `
      ${header()}
      <aside class="tools">${tools}</aside>
      <section class="main">${pane(stage.pane || "canvas")}</section>
      <aside class="inspector">
        <h3>${stage.label}</h3>
        ${side}
      </aside>`;
  }

  function sections() {
    const stage = stageById(state.stage);
    if (!stage.subs.length) {
      return `
        ${header()}
        <nav class="stagebar">${stagePills()}</nav>
        <section class="main">${pane(stage.pane)}</section>
        <nav class="toc"><div class="kicker">On this stage</div><p class="meta" style="padding:0 8px">${stage.id === "data" ? "Click a comparison" : "Edited on the canvas"}</p></nav>`;
    }
    const toc = stage.subs.map(([id, label]) =>
      `<button class="${id === state.sub ? "on" : ""}" data-stage="${state.stage}" data-sub="${id}" data-scroll="1">${label}</button>`
    ).join("");
    const stacked = stage.subs.map(([id]) =>
      `<div class="section ${id === state.sub ? "on" : ""}" id="sec-${id}">${pane(id)}</div>`
    ).join("");
    return `
      ${header()}
      <nav class="stagebar">${stagePills()}</nav>
      <section class="main">${stacked}</section>
      <nav class="toc"><div class="kicker">On this stage</div>${toc}</nav>`;
  }

  const layouts = { rail, railtop: railTop, top, outline, inspector, sections };

  function draw() {
    state.host.classList.toggle("no-subs", !hasSubs());
    state.host.innerHTML = layouts[state.layout]();
  }

  function mount(opts) {
    state.host = opts.host;
    state.layout = opts.layout;
    const stage = stageById(opts.stage || "setup");
    state.stage = stage.id;
    state.sub = opts.sub && stage.subs.some(([id]) => id === opts.sub)
      ? opts.sub
      : (stage.subs[0] && stage.subs[0][0]) || null;
    state.host.className = "window layout-" + opts.layout;
    state.host.addEventListener("click", onClick);
    draw();
  }

  return { mount };
})();
