/* Coordinate transforms only. Every displayed research quantity is supplied by Python. */
(() => {
  "use strict";
  const esc = (s) =>
    String(s).replace(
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
  const finite = Number.isFinite,
    w = 620,
    left = 60,
    right = 12,
    top = 18;
  const format = (x) =>
    new Intl.NumberFormat("en-GB", {
      maximumFractionDigits: 1,
      notation: Math.abs(x) >= 100000 ? "compact" : "standard",
    }).format(x);
  function extent(values, zero) {
    const clean = values.filter(finite);
    if (!clean.length) return null;
    let lo = Math.min(...clean),
      hi = Math.max(...clean);
    if (zero) {
      lo = Math.min(0, lo);
      hi = Math.max(0, hi);
    }
    if (lo === hi) {
      const pad = Math.max(1, Math.abs(lo) * 0.04);
      lo -= pad;
      hi += pad;
    }
    return [lo, hi];
  }
  const points = (rows, x, y) =>
    rows.map((v, i) => (finite(v) ? [x(i), y(v)] : null));
  const pos = (pair) => pair.map((v) => v.toFixed(2)).join(" ");
  function line(pts) {
    let prev = false;
    return pts
      .map((p) => {
        if (!p) {
          prev = false;
          return "";
        }
        const cmd = prev ? "L" : "M";
        prev = true;
        return cmd + pos(p);
      })
      .join(" ");
  }
  function fill(a, b) {
    let r = [],
      s = "",
      flush = () => {
        if (r.length) {
          s +=
            " M" +
            r.map((v) => pos(v[0])).join(" L") +
            " L" +
            r
              .slice()
              .reverse()
              .map((v) => pos(v[1]))
              .join(" L") +
            " Z";
          r = [];
        }
      };
    a.forEach((v, i) => {
      if (v && b[i]) r.push([v, b[i]]);
      else flush();
    });
    flush();
    return s;
  }
  const axisText = (x, y, v, anchor = "middle") =>
    '<text class="axis-label" x="' +
    x +
    '" y="' +
    y +
    '" text-anchor="' +
    anchor +
    '">' +
    esc(v) +
    "</text>";
  function yGrid(y, lo, hi, count = 3) {
    let lines = "";
    for (let i = 0; i <= count; i++) {
      const val = lo + ((hi - lo) * i) / count,
        yy = y(val);
      lines +=
        '<line class="grid" x1="' +
        left +
        '" x2="' +
        (w - right) +
        '" y1="' +
        yy +
        '" y2="' +
        yy +
        '"/>' +
        axisText(left - 7, yy + 3, format(val), "end");
    }
    if (lo < 0 && hi > 0)
      lines +=
        '<line class="zero-line" x1="' +
        left +
        '" x2="' +
        (w - right) +
        '" y1="' +
        y(0) +
        '" y2="' +
        y(0) +
        '"/>';
    return lines;
  }
  function svg(id, height, title, code, behavior = "") {
    return (
      '<svg role="img" id="' +
      id +
      '" class="chart" viewBox="0 0 ' +
      w +
      " " +
      height +
      '" aria-label="' +
      esc(title) +
      '" ' +
      behavior +
      "><title>" +
      esc(title) +
      "</title>" +
      code +
      "</svg>"
    );
  }
  function times(opts) {
    const { id, day, i, series, lo, hi, band, basis, title, price } = opts;
    const low = lo || [],
      high = hi || [],
      base = basis || [],
      vals = series.concat(low, high, base),
      lim = extent(vals, true);
    if (!lim)
      return '<p class="panel-note">No finite values in this series.</p>';
    const h = 183,
      bot = h - 28,
      count = day.periods.length,
      x = (n) => left + (n * (w - left - right)) / Math.max(1, count - 1),
      y = (v) => bot - ((v - lim[0]) * (bot - top)) / (lim[1] - lim[0]);
    let code =
      yGrid(y, ...lim) +
      [0, 1, 2, 3, 4]
        .map((_, j) => {
          const k = Math.round(((count - 1) * j) / 4);
          return axisText(
            x(k),
            h - 5,
            day.periods[k].utc.slice(11, 16),
            j === 0 ? "start" : j === 4 ? "end" : "middle",
          );
        })
        .join("");
    if (band)
      code +=
        '<path class="band" d="' +
        fill(points(high, x, y), points(low, x, y)) +
        '"/>';
    if (base.some(finite))
      code += '<path class="basis" d="' + line(points(base, x, y)) + '"/>';
    code +=
      '<path class="' +
      (price ? "price-line" : "median") +
      '" d="' +
      line(points(series, x, y)) +
      '"/>';
    code +=
      '<line class="cursor" x1="' +
      x(i) +
      '" x2="' +
      x(i) +
      '" y1="' +
      top +
      '" y2="' +
      bot +
      '"/>';
    if (finite(series[i]))
      code +=
        '<circle class="dot" cx="' +
        x(i) +
        '" cy="' +
        y(series[i]) +
        '" r="4.5"/>';
    return svg(
      id,
      h,
      title,
      code,
      'data-chart="period" data-plot-left="' +
        left +
        '" data-plot-right="' +
        (w - right) +
        '"',
    );
  }
  function distribution(cdf, basis) {
    const lim = extent(cdf.map((row) => row.value).concat(basis), false);
    if (!lim) return "<p>No distribution available.</p>";
    const h = 192,
      bot = h - 36,
      x = (v) => left + ((v - lim[0]) * (w - left - right)) / (lim[1] - lim[0]),
      y = (v) => bot - (bot - top) * v;
    let code = "";
    for (const q of [0, 0.25, 0.5, 0.75, 1]) {
      code +=
        '<line class="grid" x1="' +
        left +
        '" x2="' +
        (w - right) +
        '" y1="' +
        y(q) +
        '" y2="' +
        y(q) +
        '"/>' +
        axisText(left - 7, y(q) + 4, format(q * 100) + "%", "end");
    }
    for (let j = 0; j <= 4; j++) {
      const v = lim[0] + ((lim[1] - lim[0]) * j) / 4;
      code += axisText(
        x(v),
        h - 14,
        format(v),
        j === 0 ? "start" : j === 4 ? "end" : "middle",
      );
    }
    const pts = cdf.map((r) => [x(r.value), y(r.q)]);
    code +=
      '<path class="median" d="' +
      line(pts) +
      '"/>' +
      pts
        .map(
          (p) =>
            '<circle class="dot" cx="' + p[0] + '" cy="' + p[1] + '" r="3.5"/>',
        )
        .join("");
    if (finite(basis))
      code +=
        '<line class="basis" x1="' +
        x(basis) +
        '" x2="' +
        x(basis) +
        '" y1="' +
        top +
        '" y2="' +
        bot +
        '"/>';
    return svg(
      "distribution-chart",
      h,
      "Generation quantiles. Horizontal axis MWh per half-hour; vertical axis cumulative probability.",
      code,
    );
  }
  function frontier(grid, chosen) {
    const xe = extent(
        grid.map((p) => p.es_loss),
        false,
      ),
      ye = extent(
        grid.map((p) => p.mean_revenue),
        false,
      );
    if (!xe || !ye) return "";
    const h = 201,
      bt = h - 32,
      x = (v) => left + ((v - xe[0]) * (w - left - right)) / (xe[1] - xe[0]),
      y = (v) => bt - ((v - ye[0]) * (bt - top)) / (ye[1] - ye[0]);
    let code = yGrid(y, ...ye);
    for (let j = 0; j < 4; j++) {
      const v = xe[0] + ((xe[1] - xe[0]) * j) / 3;
      code += axisText(
        x(v),
        h - 10,
        format(v),
        j === 0 ? "start" : j === 3 ? "end" : "middle",
      );
    }
    code +=
      '<path class="frontier-edge" d="' +
      line(
        grid.map((p) =>
          p.efficient ? [x(p.es_loss), y(p.mean_revenue)] : null,
        ),
      ) +
      '"/>';
    for (const p of grid)
      code +=
        '<circle data-hedge="' +
        p.hedge_pct +
        '" class="grid-point ' +
        (p.efficient ? "efficient" : "") +
        '" cx="' +
        x(p.es_loss) +
        '" cy="' +
        y(p.mean_revenue) +
        '" r="2.9"/>';
    code +=
      '<circle class="selected-point" cx="' +
      x(chosen.es_loss) +
      '" cy="' +
      y(chosen.mean_revenue) +
      '" r="5.5"/>';
    return svg(
      "decision-chart",
      h,
      "Expected shortfall of daily loss in pounds on the horizontal axis and mean gross revenue in pounds on the vertical axis. Use the hedge slider or exact grid to select a point.",
      code,
      'data-chart="frontier"',
    );
  }
  window.JournalCharts = { times, distribution, frontier };
})();
