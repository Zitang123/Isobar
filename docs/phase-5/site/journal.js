/* Read-only rendering of versioned, content-addressed Python exports. */
(() => {
  "use strict";
  const SCREENS = [
    "overview",
    "forecast",
    "scenarios",
    "decision",
    "benchmarks",
    "evidence",
  ];
  const titles = {
    overview: [
      "The day ahead.",
      "A half-hourly contracting decision for a hypothetical share of British wind generation.",
    ],
    forecast: [
      "The forecast.",
      "Inspect the generation distribution at a single settlement period.",
    ],
    scenarios: [
      "Paired scenarios.",
      "Follow generation and signed imbalance price through the same delivery day.",
    ],
    decision: [
      "The hedge decision.",
      "Inspect every feasible hedge against the forecast distribution of daily gross revenue.",
    ],
    benchmarks: [
      "The held-out result.",
      "Compare frozen policies on the same historical delivery days.",
    ],
    evidence: [
      "The evidence trail.",
      "Trace a journal value to its frozen inputs, conventions and revision.",
    ],
  };
  const ROOT = "data/",
    esc = (s) =>
      String(s ?? "").replace(
        /[&<>"']/g,
        (c) =>
          ({
            "&": "&amp;",
            "<": "&lt;",
            ">": "&gt;",
            '"': "&quot;",
            "'": "&#39;",
          })[c],
      );
  const $ = (id) => document.getElementById(id),
    finite = Number.isFinite;
  const format = (v, n = 1) =>
    finite(v)
      ? new Intl.NumberFormat("en-GB", {
          minimumFractionDigits: n,
          maximumFractionDigits: n,
        })
          .format(v)
          .replace(/-/g, "−")
      : "Unavailable";
  const money = (v, n = 0) =>
    finite(v)
      ? (v < 0 ? "−" : "") + "£" + format(Math.abs(v), n)
      : "Unavailable";
  const signedMoney = (v, n = 2) =>
    finite(v) && v > 0 ? "+" + money(v, n) : money(v, n);
  const label = (s) => String(s ?? "").replace(/_/g, " "),
    title = (s) => s.charAt(0).toUpperCase() + s.slice(1);
  const full = (n) => (finite(n) ? String(n) : "Restricted");
  const option = (value, caption, selected) =>
    '<option value="' +
    esc(value) +
    '"' +
    (selected ? " selected" : "") +
    ">" +
    esc(caption) +
    "</option>";
  const freq = (p) => "SP" + p.sp + " · " + p.utc.slice(11, 16) + " UTC";
  const displayDay = (iso) =>
    new Intl.DateTimeFormat("en-GB", {
      day: "numeric",
      month: "short",
      year: "numeric",
      timeZone: "UTC",
    }).format(new Date(iso + "T12:00:00Z"));
  const displayCut = (s) =>
    s ? s.slice(0, 10) + " · " + s.slice(11, 16) + " UTC" : "Unavailable";
  function safeLink(url, caption) {
    try {
      const u = new URL(url);
      return u.protocol === "https:"
        ? '<a href="' +
            esc(u.href) +
            '" target="_blank" rel="noreferrer">' +
            esc(caption) +
            "</a>"
        : esc(caption);
    } catch {
      return esc(caption);
    }
  }
  const specs = (pairs, cls = "rows") =>
    '<dl class="' +
    cls +
    '">' +
    pairs
      .map(
        ([name, value]) =>
          "<div><dt>" + esc(name) + "</dt><dd>" + esc(value) + "</dd></div>",
      )
      .join("") +
    "</dl>";
  function action(to, text, values = {}) {
    return (
      '<a class="action" href="' +
      esc(href({ ...S, ...values, screen: to })) +
      '">' +
      esc(text) +
      ' <span class="arrow" aria-hidden="true">→</span></a>'
    );
  }
  function table(caption, headers, rows, options = {}) {
    return (
      '<div class="table-wrap" tabindex="0" role="region" aria-label="' +
      esc(caption) +
      '"><table' +
      (options.id ? ' id="' + options.id + '"' : "") +
      '><caption class="sr">' +
      esc(caption) +
      "</caption><thead><tr>" +
      headers.map((h) => '<th scope="col">' + esc(h) + "</th>").join("") +
      "</tr></thead><tbody>" +
      rows
        .map(
          (row, j) =>
            "<tr" +
            (options.selected === j ? ' class="selected"' : "") +
            ">" +
            row
              .map((v, i) =>
                i === 0
                  ? '<th scope="row">' + esc(v) + "</th>"
                  : "<td>" + esc(v) + "</td>",
              )
              .join("") +
            "</tr>",
        )
        .join("") +
      "</tbody></table></div>"
    );
  }
  function exact(name, headers, rows, selected) {
    return (
      '<details class="values" id="exact-' +
      name +
      '"><summary>Exact values</summary>' +
      table(name + " exact values", headers, rows, { selected }) +
      "</details>"
    );
  }
  function notify(s) {
    $("announce").textContent = s;
  }
  function fail(code, detail) {
    const err = new Error(detail);
    err.code = code;
    throw err;
  }
  const object = (o) => o && typeof o === "object" && !Array.isArray(o);
  const knownWeights = ["0.00", "0.10", "0.25", "0.50", "1.00"],
    stakes = ["50", "70", "90"];
  let manifest = null,
    index = null,
    indexHash = null,
    catalogHash = null,
    releaseMeta = null,
    day = null,
    metrics = null,
    evidence = null,
    seq = 0,
    readyDate = "",
    activeError = null;
  const cache = new Map();
  function safePath(path) {
    if (
      typeof path !== "string" ||
      !path ||
      !/^[a-zA-Z0-9_.\/-]+$/.test(path) ||
      path.split("/").some((p) => !p || p === "." || p === "..")
    )
      fail("UNSUPPORTED_SCHEMA", "Invalid local resource name.");
    return path;
  }
  async function bytes(path) {
    const fullpath = ROOT + safePath(path);
    if (window.ISOBAR_FILES) {
      const key = [fullpath, "./" + fullpath].find((k) =>
        Object.hasOwn(window.ISOBAR_FILES, k),
      );
      if (!key) fail("ARTIFACT_MISSING", fullpath);
      const value = window.ISOBAR_FILES[key];
      return typeof value === "string"
        ? Uint8Array.from(atob(value), (c) => c.charCodeAt(0))
        : new Uint8Array(value);
    }
    let res;
    try {
      res = await fetch("./" + fullpath, {
        cache: "no-store",
        credentials: "same-origin",
      });
    } catch {
      fail("ARTIFACT_MISSING", fullpath + " · network unavailable");
    }
    if (!res.ok) fail("ARTIFACT_MISSING", fullpath + " · HTTP " + res.status);
    return new Uint8Array(await res.arrayBuffer());
  }
  async function digest(b) {
    if (!crypto.subtle)
      fail(
        "HASH_VERIFICATION_UNAVAILABLE",
        "Open the local preview on localhost or use the packaged offline reader.",
      );
    return Array.from(
      new Uint8Array(await crypto.subtle.digest("SHA-256", b)),
      (c) => c.toString(16).padStart(2, "0"),
    ).join("");
  }
  function json(data) {
    try {
      return JSON.parse(new TextDecoder("utf-8", { fatal: true }).decode(data));
    } catch {
      fail("UNSUPPORTED_SCHEMA", "Unreadable JSON record.");
    }
  }
  async function load(desc, expected) {
    if (!desc || !/^[a-f0-9]{64}$/.test(desc.sha256))
      fail("UNSUPPORTED_SCHEMA", "Missing content hash.");
    const key = desc.path + "@" + desc.sha256;
    if (cache.has(key)) return cache.get(key);
    const raw = await bytes(desc.path),
      received = await digest(raw);
    if (
      (desc.bytes !== undefined && raw.byteLength !== desc.bytes) ||
      received !== desc.sha256
    )
      fail(
        "ARTIFACT_HASH_MISMATCH",
        desc.path + " · expected " + desc.sha256 + " · received " + received,
      );
    const val = json(raw);
    if (!object(val) || (expected && val.schema !== expected))
      fail("UNSUPPORTED_SCHEMA", desc.path + " · unknown record version.");
    cache.set(key, val);
    return val;
  }
  function validateDay(d, entry) {
    if (d.run_id !== index.run_id || d.study_revision !== index.study_revision)
      fail(
        "STALE_REVISION",
        "The day record and the selected study revision differ.",
      );
    if (
      d.date !== entry.date ||
      d.cutoff_utc !== entry.cutoff_utc ||
      !Array.isArray(d.periods) ||
      !d.periods.length ||
      d.periods.length !== entry.periods ||
      ![46, 48, 50].includes(d.periods.length)
    )
      fail(
        "SCOPE_MISMATCH",
        "Calendar, cutoff or period count differs from the index.",
      );
    if (
      !d.periods.every(
        (p, i) =>
          typeof p.utc === "string" &&
          Number.isFinite(Date.parse(p.utc)) &&
          p.sp === i + 1 &&
          (!i ||
            Date.parse(p.utc) - Date.parse(d.periods[i - 1].utc) === 1800000) &&
          [p.generation, p.price].every(
            (a) =>
              a &&
              [a.p10, a.p50, a.p90].every(finite) &&
              a.p10 <= a.p50 &&
              a.p50 <= a.p90,
          ) &&
          Array.isArray(p.generation.cdf) &&
          p.generation.cdf.length > 0 &&
          p.generation.cdf.every(
            (p, j, ar) =>
              finite(p.q) &&
              finite(p.value) &&
              p.q >= 0 &&
              p.q <= 1 &&
              (!j || (p.q >= ar[j - 1].q && p.value >= ar[j - 1].value)),
          ) &&
          (p.basis_mwh === null ||
            (finite(p.basis_mwh) && p.basis_mwh >= 0 && p.basis_mwh <= 50)),
      )
    )
      fail("SCOPE_MISMATCH", "Invalid or misaligned forecast values.");
    if (!object(d.decision) || !Array.isArray(d.scenarios?.paths))
      fail("UNSUPPORTED_SCHEMA", "Decision or scenario record missing.");
    for (const k of stakes) {
      const g = d.decision[k];
      if (
        !g ||
        !Array.isArray(g.grid) ||
        g.grid.length !== 101 ||
        !g.grid.every(
          (r, i) =>
            r.hedge_pct === i &&
            finite(r.es_loss) &&
            finite(r.mean_revenue) &&
            typeof r.efficient === "boolean",
        ) ||
        !knownWeights.every(
          (w) =>
            Number.isInteger(g.choice?.[w]?.hedge_pct) &&
            g.choice[w].hedge_pct >= 0 &&
            g.choice[w].hedge_pct <= 100,
        )
      )
        fail("NO_FEASIBLE_POLICY", "The registered hedge grid is incomplete.");
    }
    if (
      index.access === "public" &&
      (d.scenarios.paths.length || d.scenarios.access === "local")
    )
      fail(
        "SCOPE_MISMATCH",
        "Private trajectories cannot be displayed by a public release.",
      );
    for (const p of d.scenarios.paths) {
      if (
        ![p.generation_mwh, p.price_gbp_mwh].every(
          (a) =>
            Array.isArray(a) &&
            a.length === d.periods.length &&
            a.every(finite),
        )
      )
        fail(
          "SCOPE_MISMATCH",
          "Scenario coordinates differ from the delivery calendar.",
        );
    }
  }
  function checkScope(rec, kind) {
    if (
      rec.run_id !== index.run_id ||
      rec.study_revision !== index.study_revision
    )
      fail("STALE_REVISION", kind + " belongs to another research revision.");
  }
  function getState() {
    const [route, qs = ""] = location.hash.replace(/^#\/?/, "").split("?"),
      params = new URLSearchParams(qs);
    return {
      screen: route || "overview",
      run: params.get("run") || "",
      date: params.get("date") || "",
      period: params.get("period") || "",
      scenario: params.get("scenario") || "",
      strike: params.get("strike") || "70",
      weight: params.get("weight") || "0.25",
      hedge: params.has("hedge") ? params.get("hedge") : "",
      trace: params.get("trace") || "",
      model: params.get("model") || "windfor_residual",
    };
  }
  function href(s) {
    const p = new URLSearchParams();
    for (const key of [
      "run",
      "date",
      "period",
      "scenario",
      "model",
      "strike",
      "weight",
      "hedge",
      "trace",
    ]) {
      if (s[key] !== "" && s[key] != null) p.set(key, s[key]);
    }
    return "#/" + encodeURIComponent(s.screen) + (p.size ? "?" + p : "");
  }
  let S = getState();
  function go(changes, { focus = false } = {}) {
    const next = { ...S, ...changes };
    const url = href(next);
    if (url !== location.hash) history.pushState(null, "", url);
    S = next;
    refresh(focus);
  }
  function nav() {
    const active = SCREENS.includes(S.screen) ? S.screen : "";
    $("sections").innerHTML = SCREENS.map(
      (s) =>
        '<a href="' +
        esc(href({ ...S, screen: s })) +
        '"' +
        (s === active ? ' aria-current="page"' : "") +
        ">" +
        title(s) +
        "</a>",
    ).join("");
    $("menu").innerHTML =
      "Sections <span>" + esc(title(active || "Journal")) + " &nbsp; ⌄</span>";
  }
  function intro() {
    const [head, sub] = titles[S.screen] || [
      "Unknown section.",
      "Choose a research section to return to the replay.",
    ];
    document.title =
      (title(S.screen) || "Overview") + " · ISOBAR Decision Journal";
    const evidenceClass =
      S.screen === "benchmarks"
        ? "Realised historical aggregate"
        : index?.evidence_class === "constructed_fixture" ||
            day?.evidence_class === "constructed_fixture"
          ? "Constructed fixture"
          : S.screen === "evidence"
            ? "Provenance record"
            : "Historical replay";
    $("intro").innerHTML =
      '<div class="eyebrow"><i aria-hidden="true"></i><b>' +
      esc(evidenceClass) +
      '</b><span class="slice">/</span><span class="secondary">' +
      (index?.access === "local"
        ? "Authorised local edition"
        : "Public research edition") +
      "</span></div><h1>" +
      esc(head) +
      '</h1><p class="lede">' +
      esc(sub) +
      "</p>";
    $("foot-run").textContent = index
      ? "Study v1.2 · Archived replay"
      : "Decision Journal · V1";
  }
  function context() {
    if (!index) {
      $("context").innerHTML = "";
      return;
    }
    const found = index.dates.find((x) => x.date === S.date),
      optionRows = index.dates
        .map((r) => option(r.date, displayDay(r.date), r.date === S.date))
        .join("");
    const dateOptions =
      (!found && S.date ? option(S.date, S.date, true) : "") + optionRows;
    const binding =
      S.screen === "benchmarks"
        ? "<strong>£70/MWh</strong><small>Primary benchmark terms</small>"
        : "<strong>£" +
          esc(S.strike) +
          "/MWh</strong><small>Illustrative flat strike</small>";
    $("context").innerHTML =
      '<div class="assumptions"><div><label for="date" class="meta-label">Delivery date</label><select id="date" aria-label="Delivery date">' +
      dateOptions +
      '</select></div><div><span class="meta-label">Portfolio</span><strong>1/200 GB wind</strong><small>Uncapped generation</small></div><div><span class="meta-label">Contract price</span>' +
      binding +
      '</div><div><span class="meta-label">Decision cutoff</span><strong>' +
      esc(found?.cutoff_utc?.slice(0, 10) || "Unavailable") +
      "</strong><small>" +
      esc(
        found
          ? found.cutoff_utc.slice(11, 16) + " UTC · D−1"
          : "No registered origin",
      ) +
      "</small></div></div>";
  }
  const statusTitles = {
    loading: "Opening the replay…",
    NO_ELIGIBLE_DATE: "Excluded delivery date",
    ELIGIBLE_NOT_BUNDLED: "Eligible date outside this edition",
    ARTIFACT_MISSING: "Missing replay artifact",
    ARTIFACT_HASH_MISMATCH: "Corrupted replay artifact",
    STALE_REVISION: "Stale revision",
    SCOPE_MISMATCH: "Conflicting replay data",
    NO_FEASIBLE_POLICY: "Infeasible hedge grid",
    UNSUPPORTED_SCHEMA: "Unsupported replay record",
    HASH_VERIFICATION_UNAVAILABLE: "Integrity check unavailable",
    RIGHTS_RESTRICTED: "Restricted in the public edition",
    INVALID_SELECTION: "Unavailable selection",
    UNKNOWN_SECTION: "Section unavailable",
  };
  function stateBox(code, msg, retry = true) {
    return (
      '<section class="state-box ' +
      (code === "loading" ? "" : "warn") +
      '" data-status="' +
      esc(code) +
      '" role="' +
      (code === "loading" ? "status" : "alert") +
      '"><div class="kicker">' +
      esc(code === "loading" ? "Verifying release" : code.replace(/_/g, " ")) +
      "</div><h2>" +
      esc(statusTitles[code] || "Replay unavailable") +
      "</h2><p><code>" +
      esc(msg) +
      "</code></p>" +
      (retry
        ? '<button class="btn" id="retry" data-action="retry">Retry verified artifact</button>'
        : "") +
      "</section>"
    );
  }
  function stale() {
    return index?.status === "stale"
      ? '<section class="note warn" role="status" data-status="STALE_REVISION"><strong>Stale revision.</strong> Showing the archived values from ' +
          esc(index.study_revision) +
          ". Inspect the Evidence record for the frozen source.</section>"
      : "";
  }
  function enforce() {
    if (S.run && S.run !== index.run_id)
      fail("INVALID_SELECTION", "Unknown run " + S.run);
    if (S.model !== "windfor_residual")
      fail(
        "INVALID_SELECTION",
        "This edition contains the WINDFOR residual reference.",
      );
    if (
      !stakes.includes(S.strike) ||
      !knownWeights.includes(S.weight) ||
      (S.hedge !== "" && !/^(100|[1-9]?[0-9])$/.test(S.hedge))
    )
      fail(
        "INVALID_SELECTION",
        "Choose a registered strike, risk weight and hedge percentage.",
      );
    if (!SCREENS.includes(S.screen)) fail("UNKNOWN_SECTION", S.screen);
  }
  function restoreFocus(id) {
    if (id && $(id)) $(id).focus({ preventScroll: true });
  }
  async function refresh(focusHeading = false) {
    const token = ++seq,
      oldFocus = document.activeElement?.id;
    activeError = null;
    const sameDay = day && readyDate === S.date;
    if (!sameDay) {
      day = null;
      readyDate = "";
    }
    nav();
    intro();
    context();
    const needsDay = !["benchmarks"].includes(S.screen);
    if (
      !index ||
      (!sameDay && needsDay) ||
      (!metrics && S.screen === "benchmarks") ||
      (!evidence && S.screen === "evidence")
    ) {
      $("views").dataset.state = "loading";
      $("views").setAttribute("aria-busy", "true");
      $("views").innerHTML = stateBox(
        "loading",
        "Verifying the selected replay artifacts.",
        false,
      );
    }
    try {
      if (!index) {
        const r = json(await bytes("release.json"));
        if (token !== seq) return;
        if (!object(r) || typeof r.manifest !== "string")
          fail("UNSUPPORTED_SCHEMA", "Release descriptor missing.");
        const pin = document.querySelector(
          'meta[name="isobar-manifest-sha256"]',
        )?.content;
        if (!/^[a-f0-9]{64}$/.test(pin || "") || pin !== r.sha256)
          fail(
            "ARTIFACT_HASH_MISMATCH",
            "The release catalog has no matching SHA-256 trust anchor in this edition.",
          );
        const cat = await load(
          { path: r.manifest, sha256: r.sha256 },
          "isobar.catalog/1",
        );
        if (token !== seq) return;
        if (!Array.isArray(cat.runs) || !cat.runs.length)
          fail("UNSUPPORTED_SCHEMA", "Release catalog has no runs.");
        const run = cat.runs.find(
          (x) => x.run_id === (S.run || cat.runs[0].run_id),
        );
        if (!run) fail("INVALID_SELECTION", "Unknown run " + S.run);
        const idx = await load(run.index, "isobar.replay/1");
        if (token !== seq) return;
        if (
          idx.run_id !== run.run_id ||
          !Array.isArray(idx.dates) ||
          !idx.dates.length ||
          !["public", "local"].includes(idx.access)
        )
          fail("SCOPE_MISMATCH", "Run identity, edition or calendar differs.");
        index = idx;
        indexHash = run.index.sha256;
        manifest = cat;
        catalogHash = r.sha256;
        releaseMeta = r;
      }
      if (token !== seq) return;
      S.run ||= index.run_id;
      S.date ||= index.default_date;
      enforce();
      context();
      intro();
      nav();
      if (needsDay) {
        const entry = index.dates.find((x) => x.date === S.date);
        if (!entry)
          fail(
            index.eligible_dates?.includes(S.date)
              ? "ELIGIBLE_NOT_BUNDLED"
              : "NO_ELIGIBLE_DATE",
            index.eligible_dates?.includes(S.date)
              ? "This date passed qualification. Select one of the included replay cases."
              : "The date is outside the frozen eligible replay calendar. Choose an included delivery day.",
          );
        const selected = await load(entry.artifact, "isobar.day/1");
        if (token !== seq) return;
        validateDay(selected, entry);
        day = selected;
        readyDate = S.date;
        if (!S.period) S.period = day.periods[0].utc;
        if (!day.periods.some((p) => p.utc === S.period))
          fail(
            "INVALID_SELECTION",
            "UTC settlement key is outside the selected delivery day.",
          );
        if (!S.scenario && day.scenarios.paths.length)
          S.scenario = String(day.scenarios.paths[0].id);
        if (
          S.scenario &&
          day.scenarios.paths.length &&
          !day.scenarios.paths.some((p) => String(p.id) === S.scenario)
        )
          fail(
            "INVALID_SELECTION",
            "Scenario ID is unavailable for this date.",
          );
      }
      if (S.screen === "benchmarks") {
        const m = await load(index.benchmarks, "isobar.metrics/1");
        if (token !== seq) return;
        checkScope(m, "Benchmarks");
        if (!m.policies?.length || m.policies.length !== 5 || !m.primary)
          fail(
            "UNSUPPORTED_SCHEMA",
            "Benchmark population or estimates missing.",
          );
        metrics = m;
      }
      if (S.screen === "evidence") {
        const e = await load(index.provenance, "isobar.evidence/1");
        if (token !== seq) return;
        checkScope(e, "Provenance");
        evidence = e;
      }
      if (token !== seq) return;
      nav();
      intro();
      context();
      const render = {
        overview,
        forecast,
        scenarios,
        decision,
        benchmarks,
        evidence: evidenceView,
      }[S.screen];
      $("views").innerHTML = stale() + render();
      $("views").dataset.state = index.status === "stale" ? "stale" : "ready";
      $("views").dataset.date = S.date;
      $("views").setAttribute("aria-busy", "false");
      if (location.hash !== href(S)) history.replaceState(null, "", href(S));
      if (focusHeading) $("content").focus({ preventScroll: true });
      else restoreFocus(oldFocus);
    } catch (err) {
      if (token !== seq) return;
      activeError = err.code || "UNSUPPORTED_SCHEMA";
      nav();
      intro();
      context();
      $("views").setAttribute("aria-busy", "false");
      $("views").dataset.state = activeError.toLowerCase();
      $("views").innerHTML = stateBox(
        activeError,
        err.message,
        ![
          "NO_ELIGIBLE_DATE",
          "ELIGIBLE_NOT_BUNDLED",
          "UNKNOWN_SECTION",
          "INVALID_SELECTION",
        ].includes(activeError),
      );
      restoreFocus(oldFocus);
    }
  }
  function selection() {
    const i = day.periods.findIndex((p) => p.utc === S.period),
      policy = day.decision[S.strike],
      frozen = policy.choice[S.weight],
      h = S.hedge === "" ? frozen.hedge_pct : Number(S.hedge);
    return { i, p: day.periods[i], policy, frozen, h, point: policy.grid[h] };
  }
  function periodChooser() {
    const { i, p } = selection();
    return (
      '<div class="period-line"><label><span class="meta-label">Settlement period</span><select id="period" aria-label="Settlement period">' +
      day.periods.map((x) => option(x.utc, freq(x), x.utc === p.utc)).join("") +
      '</select></label><div class="range-area"><input type="range" id="period-range" aria-label="Move UTC period" min="0" max="' +
      (day.periods.length - 1) +
      '" value="' +
      i +
      '" aria-valuetext="' +
      esc(freq(p)) +
      '"></div></div>'
    );
  }
  function assumptionControls() {
    return (
      '<div class="tools"><label><span class="meta-label">Illustrative strike</span><select id="strike" aria-label="Illustrative strike">' +
      stakes.map((k) => option(k, "£" + k + "/MWh", k === S.strike)).join("") +
      '</select></label><label><span class="meta-label">Risk weight</span><select id="weight" aria-label="Risk weight">' +
      knownWeights.map((v) => option(v, v, S.weight === v)).join("") +
      "</select></label></div>"
    );
  }
  const restrictedBasis = () =>
    '<p class="panel-note" data-status="BASIS_RESTRICTED">The official forecast basis is restricted to the authorised local replay.</p>';
  function trace(to, text) {
    return (
      '<div class="next">' + action(to, text, { trace: S.screen }) + "</div>"
    );
  }
  function bandChart() {
    const { i, p } = selection(),
      periods = day.periods;
    return (
      '<section class="panel"><div class="kicker">Simulated forecast · WINDFOR residual</div><h2>Generation through the day</h2><p class="sub">MWh per half-hour · UTC period starts</p>' +
      JournalCharts.times({
        id: "overview-chart",
        day,
        i,
        series: periods.map((r) => r.generation.p50),
        lo: periods.map((r) => r.generation.p10),
        hi: periods.map((r) => r.generation.p90),
        basis: periods.map((r) => r.basis_mwh),
        band: true,
        title:
          "Generation forecast band, median and authorised official basis, MWh per half-hour",
      }) +
      '<div class="legend"><span><i class="area"></i>P10–P90</span><span><i></i>Median</span>' +
      (day.basis_access === "local"
        ? '<span><i class="dash"></i>Official contract basis</span>'
        : "") +
      "</div>" +
      periodChooser() +
      (p.basis_mwh === null ? restrictedBasis() : "") +
      exact(
        "generation",
        [
          "SP / UTC start",
          "P10 (MWh)",
          "Median (MWh)",
          "P90 (MWh)",
          "Basis (MWh)",
        ],
        periods.map((r) => [
          freq(r),
          full(r.generation.p10),
          full(r.generation.p50),
          full(r.generation.p90),
          full(r.basis_mwh),
        ]),
        i,
      ) +
      "</section>"
    );
  }
  function overview() {
    const { frozen, p } = selection();
    return (
      '<div class="journal-grid">' +
      bandChart() +
      '<aside class="panel dark"><div class="kicker">Frozen policy choice</div><h2>Contract under review</h2><div class="value" data-value="frozen-hedge">' +
      esc(frozen.hedge_pct) +
      '%</div><p class="sub">of the official forecast basis for this delivery day</p>' +
      specs([
        ["Reference model", "WINDFOR residual"],
        ["Risk weight", S.weight],
        ["Selected period", freq(p)],
        ["Median generation", format(p.generation.p50, 2) + " MWh"],
      ]) +
      action("forecast", "Inspect the forecast") +
      "</aside></div>" +
      trace("evidence", "Trace the historical origin")
    );
  }
  function forecast() {
    const { p } = selection(),
      g = p.generation;
    return (
      '<div class="journal-grid"><section class="panel"><div class="kicker">Simulated distribution · ' +
      esc(freq(p)) +
      '</div><h2>Generation at this period</h2><p class="sub">Cumulative probability against generation (MWh per half-hour)</p>' +
      JournalCharts.distribution(g.cdf, p.basis_mwh) +
      '<div class="legend"><span><i></i>Published quantiles</span>' +
      (finite(p.basis_mwh)
        ? '<span><i class="dash"></i>Official contract basis</span>'
        : "") +
      '</div><p class="panel-note">Markers are inverse empirical CDF values from ' +
      esc(day.scenarios.count.toLocaleString("en-GB")) +
      " joint draws. Lines guide the eye between exported quantiles.</p>" +
      periodChooser() +
      exact(
        "distribution",
        ["Cumulative probability", "Generation (MWh)"],
        g.cdf.map((r) => [full(r.q), full(r.value)]),
      ) +
      '</section><aside class="panel dark"><div class="kicker">Selected half-hour</div><h2>Generation distribution</h2><div class="value medium" data-value="forecast-median">' +
      format(g.p50, 2) +
      ' <small>MWh</small></div><p class="sub">Median simulated generation</p>' +
      specs([
        ["10th percentile", format(g.p10, 2) + " MWh"],
        ["90th percentile", format(g.p90, 2) + " MWh"],
        [
          "Official forecast basis",
          finite(p.basis_mwh) ? format(p.basis_mwh, 2) + " MWh" : "Restricted",
        ],
        ["Local period start", p.local],
      ]) +
      action("scenarios", "Follow a paired scenario") +
      "</aside></div>" +
      trace("evidence", "Trace the forecast value")
    );
  }
  function scenarios() {
    const { p, i, frozen } = selection(),
      paths = day.scenarios.paths,
      path = paths.find((v) => String(v.id) === S.scenario);
    const c = day.scenarios.counterexample,
      restricted = day.scenarios.access !== "local",
      summary = day.scenario_summary;
    const controls =
      '<div class="controls">' +
      (path
        ? '<label><span class="meta-label">Scenario</span><select class="select-field" id="scenario" aria-label="Scenario">' +
          paths
            .map((x) =>
              option(x.id, "Path " + x.id, String(x.id) === S.scenario),
            )
            .join("") +
          "</select></label>"
        : "") +
      assumptionControls() +
      (c
        ? '<button class="btn" data-action="negative">Inspect negative price</button>'
        : "") +
      "</div>";
    const labelText = path
      ? "Simulated path " + esc(path.id)
      : "Simulated ensemble median";
    const g = path
        ? path.generation_mwh
        : day.periods.map((r) => r.generation.p50),
      pvalues = path ? path.price_gbp_mwh : day.periods.map((r) => r.price.p50);
    let info;
    if (!restricted && path) {
      const pay = path.settlements?.[S.strike]?.[S.weight],
        keys = ["contract_mwh", "imbalance_mwh", "cashout_gbp", "revenue_gbp"];
      if (
        !pay ||
        !keys.every(
          (k) =>
            Array.isArray(pay[k]) &&
            pay[k].length === day.periods.length &&
            pay[k].every(finite),
        )
      )
        fail("SCOPE_MISMATCH", "Cashflow and scenario coordinates differ.");
      info =
        '<div class="kicker">Simulated settlement · ' +
        esc(path.id) +
        '</div><h2>Signed cashflow</h2><div class="value medium" data-value="cashout">' +
        money(pay.cashout_gbp[i], 2) +
        '</div><p class="sub">Imbalance cash-out at ' +
        esc(freq(p)) +
        "</p>" +
        specs([
          ["Generation", format(g[i], 2) + " MWh"],
          [
            "Contract at frozen " + frozen.hedge_pct + "% hedge",
            format(pay.contract_mwh[i], 2) + " MWh",
          ],
          ["Signed imbalance", format(pay.imbalance_mwh[i], 2) + " MWh"],
          ["Signed price", money(pvalues[i], 2) + "/MWh"],
          ["Gross slot revenue", money(pay.revenue_gbp[i], 2)],
        ]) +
        '<p class="sub">Cash-out equals signed price × (generation − contract). Gross revenue adds the contracted payment.</p>';
    } else {
      info =
        '<div class="kicker">Access · Rights restricted</div><h2>Individual paths are private</h2><p class="sub">The public replay shows ensemble summaries. Open the authorised local edition to inspect a shared path ID, signed imbalance and cashflow.</p>' +
        specs([
          ["Joint draws", String(day.scenarios.count)],
          ["Eligible donor starts", String(summary.eligible_donors)],
          ["Clock-change fallback", summary.dst_fallback ? "Used" : "Unused"],
          [
            "Negative-price draws at " + freq(p),
            String(p.price.negative_paths) + " / " + day.scenarios.count,
          ],
        ]);
    }
    const tableRows = day.periods.map((r, j) => {
      const row = [freq(r), full(g[j]), full(pvalues[j])];
      if (path) {
        const pay = path.settlements[S.strike][S.weight];
        row.push(
          full(pay.contract_mwh[j]),
          full(pay.imbalance_mwh[j]),
          full(pay.cashout_gbp[j]),
          full(pay.revenue_gbp[j]),
        );
      }
      return row;
    });
    return (
      controls +
      '<div class="journal-grid"><section class="panel"><div class="kicker">' +
      labelText +
      '</div><h2>Wind and imbalance price</h2><p class="sub">' +
      (path
        ? "Same path and UTC cursor on both axes."
        : "Median of each marginal at the same UTC period.") +
      '</p><div class="plot-title">Generation <span>MWh / half-hour</span></div>' +
      JournalCharts.times({
        id: "scenario-generation-chart",
        day,
        i,
        series: g,
        title: labelText + " generation at shared UTC cursor",
      }) +
      '<div class="plot-title">Signed imbalance price <span>£/MWh</span></div>' +
      JournalCharts.times({
        id: "scenario-price-chart",
        day,
        i,
        series: pvalues,
        title: labelText + " signed price at shared UTC cursor",
        price: true,
      }) +
      periodChooser() +
      exact(
        "scenarios",
        [
          "SP / UTC start",
          "Generation (MWh)",
          "Signed price (£/MWh)",
          ...(path
            ? [
                "Contract (MWh)",
                "Imbalance (MWh)",
                "Cash-out (£)",
                "Gross revenue (£)",
              ]
            : []),
        ],
        tableRows,
        i,
      ) +
      '</section><aside class="panel dark" ' +
      (restricted ? 'data-status="RIGHTS_RESTRICTED"' : "") +
      ">" +
      info +
      action("decision", "Inspect the hedge grid") +
      "</aside></div>" +
      trace("evidence", "Trace the scenario commitment")
    );
  }
  function decision() {
    const { h, point, policy, frozen } = selection(),
      manual = S.hedge !== "";
    return (
      '<div class="controls">' +
      assumptionControls() +
      '</div><div class="journal-grid"><section class="panel"><div class="kicker">Simulated daily outcomes · 101 choices</div><h2>Revenue and tail risk</h2><p class="sub">Mean gross revenue on the vertical axis and 95% expected shortfall of loss on the horizontal axis, both in £/day.</p>' +
      JournalCharts.frontier(policy.grid, point) +
      '<div class="legend"><span><i></i>Efficient frontier</span><span><i class="marker"></i>Selected hedge</span></div>' +
      '<div class="grid-control"><label for="hedge">Manual hedge preview <output id="hedge-output">' +
      h +
      '%</output></label><input id="hedge" type="range" min="0" max="100" step="1" value="' +
      h +
      '" aria-label="Manual hedge" aria-valuetext="' +
      h +
      ' percent"></div>' +
      '<div class="compare-pair"><div><span class="pair-caption">Mean gross revenue</span><strong id="preview-mean">' +
      money(point.mean_revenue) +
      '</strong></div><div><span class="pair-caption">95% ES of daily loss</span><strong id="preview-es">' +
      money(point.es_loss) +
      '</strong></div></div><p class="panel-note">' +
      (manual ? "Manual preview" : "Frozen choice") +
      " · " +
      (point.efficient ? "Nondominated" : "Dominated") +
      " grid point · £/day</p>" +
      exact(
        "hedge-grid",
        [
          "Hedge (%)",
          "Mean gross revenue (£/day)",
          "95% ES of loss (£/day)",
          "Efficient frontier",
        ],
        policy.grid.map((row) => [
          row.hedge_pct,
          full(row.mean_revenue),
          full(row.es_loss),
          row.efficient ? "Yes" : "No",
        ]),
        h,
      ) +
      "</section>" +
      '<aside class="panel dark"><div class="kicker">Frozen policy choice</div><h2>Registered hedge</h2><div class="value" data-value="frozen-hedge">' +
      frozen.hedge_pct +
      '%</div><p class="sub">WINDFOR residual · ' +
      money(Number(S.strike)) +
      "/MWh · λ " +
      esc(S.weight) +
      "</p>" +
      specs([
        ["Mean gross revenue", money(frozen.mean_revenue, 2) + "/day"],
        ["95% ES of loss", money(frozen.es_loss, 2) + "/day"],
        ["Risk-adjusted utility", money(frozen.utility, 2) + "/day"],
      ]) +
      (manual
        ? '<button class="restore" data-action="frozen">Return to frozen choice</button>'
        : "") +
      action("benchmarks", "Compare realised policies") +
      "</aside></div>" +
      trace("evidence", manual ? "Trace the previewed hedge" : "Trace the frozen choice")
    );
  }
  function benchmarks() {
    const { primary: r } = metrics;
    const names = Object.fromEntries(
      metrics.policies.map((r) => [r.id, r.label]),
    );
    return (
      '<div class="journal-grid bench-result"><section class="panel"><div class="kicker">Primary comparison · realised historical aggregate</div><h2>Neural minus WINDFOR utility</h2><div class="value medium" data-value="primary-difference">' +
      signedMoney(r.difference, 2) +
      '<small> / day</small></div><p class="stat-line">95% interval <strong>' +
      signedMoney(r.low, 2) +
      " to " +
      signedMoney(r.high, 2) +
      "</strong> per day.</p><p>Inconclusive. WINDFOR residual remains the reference. Neither optimised policy established an advantage over no advance commitment at the primary terms.</p></section>" +
      '<aside class="panel dark"><div class="kicker">Common holdout</div><h2>One frozen comparison</h2>' +
      specs([
        ["Eligible delivery days", String(metrics.days)],
        ["Half-hours", format(metrics.slots, 0)],
        ["Effective tail days", String(metrics.tail_days)],
        [
          "Paired bootstrap",
          metrics.block_days +
            " days · " +
            format(metrics.replicates, 0) +
            " draws",
        ],
        ["Primary terms", "£70/MWh · λ 0.25"],
      ]) +
      "</aside></div>" +
      '<section class="panel"><div class="kicker">Realised gross cashflows · £ per delivery day</div><h2>Five frozen policies</h2><p class="panel-note">Hypothetical national wind share, ' +
      esc(metrics.first) +
      " to " +
      esc(metrics.last) +
      ". A negative ES of loss means positive average revenue within the worst 5%.</p>" +
      table(
        "Held-out policy results",
        [
          "Policy",
          "Mean revenue (£/day)",
          "95% ES of loss (£/day)",
          "Utility (£/day)",
        ],
        metrics.policies.map((r) => [
          r.label,
          money(r.mean_revenue, 2),
          money(r.es_loss, 2),
          money(r.utility, 2),
        ]),
        { id: "benchmark-table" },
      ) +
      exact(
        "benchmarks",
        [
          "Policy",
          "Mean revenue (£/day)",
          "95% ES of loss (£/day)",
          "Utility (£/day)",
        ],
        metrics.policies.map((r) => [
          r.label,
          full(r.mean_revenue),
          full(r.es_loss),
          full(r.utility),
        ]),
      ) +
      "</section>" +
      '<section class="panel"><div class="kicker">Paired differences · 95% intervals</div><h2>Against the fixed rules</h2>' +
      table(
        "Paired utility differences",
        ["Comparison", "Difference (£/day)", "Lower (£/day)", "Upper (£/day)"],
        metrics.comparisons.map((r) => [
          names[r.policy] + " minus " + names[r.reference],
          signedMoney(r.difference, 2),
          signedMoney(r.low, 2),
          signedMoney(r.high, 2),
        ]),
      ) +
      '<p class="panel-note">' +
      metrics.stress.negative_price_slots +
      " historical negative-price half-hours occurred across " +
      metrics.stress.negative_price_days +
      " days. Fees, execution costs and asset-specific constraints are outside this comparison.</p></section>" +
      validationBenchmarks() +
      trace("evidence", "Trace the held-out result")
    );
  }
  function validationBenchmarks() {
    const data = metrics.validation;
    if (!data || !Array.isArray(data.scores)) return "";
    const modelNames = {
      windfor_residual: "WINDFOR residual",
      neural: "Neural",
      seasonal: "Seasonal",
    };
    const selected = data.scores.filter((r) => r.offset === "combined");
    return (
      '<section class="panel"><div class="kicker">Phase 3 · validation only</div><h2>Forecast accuracy</h2><p class="sub">' +
      esc(data.days) +
      " validation days · " +
      format(data.periods, 0) +
      " periods · both forecast offsets. Lower pinball loss and CRPS are better.</p>" +
      table(
        "Phase 3 validation accuracy",
        ["Model", "Target / units", "Pinball loss", "CRPS", "90% coverage"],
        selected.map((r) => [
          modelNames[r.model] || r.model,
          r.target === "G" ? "Wind (MWh)" : "Price (£/MWh)",
          format(r.pinball, 3),
          format(r.crps, 3),
          new Intl.NumberFormat("en-GB", {
            style: "percent",
            minimumFractionDigits: 2,
            maximumFractionDigits: 2,
          }).format(r.coverage90),
        ]),
      ) +
      exact(
        "phase-3-validation",
        [
          "Model",
          "Target",
          "Offset",
          "Pinball loss",
          "CRPS",
          "90% coverage fraction",
        ],
        data.scores.map((r) => [
          modelNames[r.model] || r.model,
          r.target,
          r.offset,
          full(r.pinball),
          full(r.crps),
          full(r.coverage90),
        ]),
      ) +
      "</section>"
    );
  }
  function evidenceView() {
    const { p, point, h } = selection(),
      entry = index.dates.find((x) => x.date === S.date),
      isBench = S.trace === "benchmarks",
      isGrid = S.trace === "decision",
      sourceId = isBench ? "benchmark" : isGrid ? "decision" : "model",
      source = evidence.sources.find((record) => record.id === sourceId);
    const focus = isBench
      ? "Held-out comparison"
      : isGrid
        ? "Selected hedge grid row"
        : "Selected forecast quantile";
    const value = isBench
      ? "Five frozen policies · common 365-day holdout"
      : isGrid
        ? "Hedge " +
          h +
          "% · mean gross revenue " +
          String(point.mean_revenue) +
          " GBP/day"
        : freq(p) + " · median " + String(p.generation.p50) + " MWh";
    const parent = isBench
      ? source?.sha256
      : isGrid
        ? day.sources.frontiers_sha256
        : day.sources.scenario_sha256;
    const artifact = isBench ? index.benchmarks : entry.artifact,
      proof = day.asof_proof;
    const fileLink = (desc) =>
      window.ISOBAR_FILES
        ? '<code class="hash">' + esc(desc.path) + "</code>"
        : '<a href="./data/' +
          esc(safePath(desc.path)) +
          '" target="_blank" rel="noreferrer">' +
          esc(desc.path) +
          "</a>";
    return (
      '<div class="journal-grid"><section class="panel"><div class="kicker">Displayed value → frozen parent</div><h2>' +
      esc(focus) +
      "</h2><p>" +
      esc(value) +
      '</p><div class="source-item"><h3>Exported record</h3>' +
      fileLink(artifact) +
      "<code>SHA-256 " +
      esc(artifact.sha256) +
      '</code></div><div class="source-item"><h3>' +
      esc(
        isBench
          ? "Scored aggregate"
          : isGrid
            ? "Frozen frontier file"
            : "Frozen paired scenario tensor",
      ) +
      "</h3><code>SHA-256 " +
      esc(parent) +
      "</code></div><p class=\"trace-source\">" +
      safeLink(source.url, source.title) +
      '</p><details class="values"><summary>Manifest chain</summary>' +
      specs(
        [
          ["Run", index.run_id],
          ["Study revision", index.study_revision],
          ["Release catalog", catalogHash],
          ["Run index", indexHash],
          ["Provenance record", index.provenance.sha256],
        ],
        "speclist",
      ) +
      "</details></section>" +
      '<aside class="panel dark"><div class="kicker">Archived provenance</div><h2>Decision-time information</h2>' +
      specs([
        ["Delivery date", day.date],
        ["Decision cutoff", displayCut(day.cutoff_utc)],
        ["Latest WINDFOR publication", displayCut(proof?.latest_publish_utc)],
        ["Native forecast offsets", "0 and 30 minutes"],
        ["Source clock", displayCut(proof?.asof_snapshot_utc)],
      ]) +
      '<p class="sub">Exact historical availability of the pinned indicative price revision at training time remains unproved.</p></aside></div>' +
      '<section class="panel"><div class="kicker">Sources and attribution</div><h2>Source records</h2>' +
      evidence.sources
        .map(
          (s) =>
            '<article class="source-item"><h3>' +
            esc(s.id) +
            " · " +
            esc(s.title) +
            "</h3><p>" +
            esc(s.attribution) +
            "</p><p>" +
            safeLink(s.url, "Open source record") +
            (s.licence ? " · " + safeLink(s.licence, "Licence") : "") +
            "</p><p>" +
            esc(s.revision) +
            (s.availability ? " · " + esc(s.availability) : "") +
            "</p><code>" +
            esc(s.hash_scope || "Source file") +
            " · SHA-256 " +
            esc(s.sha256) +
            "</code></article>",
        )
        .join("") +
      "</section>" +
      '<section class="panel"><h2>Research scope</h2>' +
      evidence.notes
        .map((n) => '<p class="panel-note">' + esc(n) + "</p>")
        .join("") +
      "</section>" +
      trace("overview", "Return to the delivery day")
    );
  }
  function choosePeriod(idx) {
    const p = day.periods[idx];
    if (!p) return;
    notify("Selected " + freq(p));
    go({ period: p.utc });
  }
  $("menu").addEventListener("click", () => {
    const open = $("menu").getAttribute("aria-expanded") === "true";
    $("menu").setAttribute("aria-expanded", String(!open));
  });
  document.addEventListener("keydown", (e) => {
    if (
      e.key === "Escape" &&
      $("menu").getAttribute("aria-expanded") === "true"
    ) {
      $("menu").setAttribute("aria-expanded", "false");
      $("menu").focus();
      return;
    }
    if (!day || !["period", "period-range"].includes(e.target.id)) return;
    if (["ArrowLeft", "ArrowRight", "Home", "End"].includes(e.key)) {
      e.preventDefault();
      const { i } = selection();
      choosePeriod(
        e.key === "Home"
          ? 0
          : e.key === "End"
            ? day.periods.length - 1
            : Math.max(
                0,
                Math.min(
                  day.periods.length - 1,
                  i + (e.key === "ArrowRight" ? 1 : -1),
                ),
              ),
      );
    }
  });
  document.addEventListener("click", (e) => {
    const a = e.target.closest('a[href^="#/"]');
    if (a && !e.ctrlKey && !e.metaKey && !e.shiftKey && !e.altKey) {
      e.preventDefault();
      const next = a.getAttribute("href");
      if (next !== location.hash) history.pushState(null, "", next);
      S = getState();
      $("menu").setAttribute("aria-expanded", "false");
      refresh(true);
      window.scrollTo(0, 0);
      return;
    }
    if (e.target.closest(".skip")) {
      e.preventDefault();
      $("content").focus();
      return;
    }
    const control = e.target.closest("[data-action]");
    if (control) {
      if (control.dataset.action === "retry") {
        cache.clear();
        index = null;
        metrics = null;
        evidence = null;
        day = null;
        readyDate = "";
        refresh();
      }
      if (control.dataset.action === "frozen") {
        go({ hedge: "" });
        notify("Frozen hedge restored");
      }
      if (control.dataset.action === "negative") {
        const c = day.scenarios.counterexample;
        go({ scenario: String(c.scenario_id), period: c.utc });
        notify(
          "Selected simulated negative price at settlement period " + c.sp,
        );
      }
      return;
    }
    const chart = e.target.closest("svg[data-chart]");
    if (!chart || !day) return;
    if (chart.dataset.chart === "period") {
      const pt = new DOMPoint(e.clientX, e.clientY).matrixTransform(
        chart.getScreenCTM().inverse(),
      );
      const left = Number(chart.dataset.plotLeft),
        right = Number(chart.dataset.plotRight);
      choosePeriod(
        Math.max(
          0,
          Math.min(
            day.periods.length - 1,
            Math.round(
              ((pt.x - left) / (right - left)) * (day.periods.length - 1),
            ),
          ),
        ),
      );
    } else {
      const marker = e.target.closest("[data-hedge]");
      if (marker) go({ hedge: marker.dataset.hedge });
    }
  });
  document.addEventListener("change", (e) => {
    const id = e.target.id,
      v = e.target.value;
    if (id === "date") {
      go({ date: v, period: "", scenario: "", hedge: "" });
      notify(
        "Delivery date changed. Period, scenario and hedge preview reset to valid selections.",
      );
    }
    if (id === "period") {
      go({ period: v });
      notify("Selected UTC period " + v);
    }
    if (id === "period-range") choosePeriod(Number(v));
    if (id === "strike" || id === "weight") {
      go({ [id]: v, hedge: "" });
      notify(
        "Contract terms changed. Showing the frozen choice at the selected terms.",
      );
    }
    if (id === "scenario") {
      go({ scenario: v });
      notify("Selected paired scenario " + v);
    }
    if (id === "hedge") {
      go({ hedge: v });
      notify(
        "Manual hedge preview " +
          v +
          " percent. The frozen policy is unchanged.",
      );
    }
  });
  document.addEventListener("input", (e) => {
    if (e.target.id !== "hedge" || !day) return;
    const h = Number(e.target.value),
      p = selection().policy.grid[h];
    if (!p) return;
    $("hedge-output").textContent = h + "%";
    e.target.setAttribute("aria-valuetext", h + " percent");
    $("preview-mean").textContent = money(p.mean_revenue);
    $("preview-es").textContent = money(p.es_loss);
    $("decision-chart").outerHTML = JournalCharts.frontier(
      selection().policy.grid,
      p,
    );
  });
  let observed = location.hash;
  function historyChanged() {
    if (location.hash === observed && href(S) === location.hash) return;
    observed = location.hash;
    S = getState();
    $("menu").setAttribute("aria-expanded", "false");
    refresh();
  }
  window.addEventListener("popstate", historyChanged);
  window.addEventListener("hashchange", historyChanged);
  refresh();
})();
