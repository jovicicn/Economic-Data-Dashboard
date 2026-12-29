/* Interactive charts for any indicator and its drivers.
 *
 *   const charts = createCharts(document.getElementById("charts"));
 *   charts.show(series);   // call again to switch indicator
 *
 * series: [{id, title, suffix, source, decimals, points: [["YYYY-MM-DD", number], ...]}, ...]
 * with the headline indicator first and its drivers after it. "decimals" is
 * optional (default 2), and so are "about", "reading" and "change", which are
 * described in guides.py. A series that could not be fetched has no points. The
 * date range is kept between calls, and so is the overlay if the new list has
 * that driver.
 */
function createCharts(root) {
  const PRESETS = [["6M", 6], ["1Y", 12], ["2Y", 24], ["3Y", 36], ["Max", null]];
  const MONTHS = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split(" ");
  // Below this share of a common axis, the headline would look like a flat line.
  const MIN_HEADLINE_SHARE = 0.25;

  let cards = [], bounds = null, overlayId = "";
  let range = {months: null};  // {months} for a preset, {from, to} for custom dates

  // ---------- helpers ----------
  function el(tag, cls, text) {
    const e = document.createElement(tag);
    if (cls) e.className = cls;
    if (text != null) e.textContent = text;
    return e;
  }
  function svgEl(parent, tag, attrs, text) {
    const e = document.createElementNS("http://www.w3.org/2000/svg", tag);
    for (const k in attrs) e.setAttribute(k, attrs[k]);
    if (text != null) e.textContent = text;
    parent.append(e);
    return e;
  }
  const iso = t => new Date(t).toISOString().slice(0, 10);
  const day = t => { const d = new Date(t); return `${MONTHS[d.getUTCMonth()]} ${d.getUTCDate()}, ${d.getUTCFullYear()}`; };
  const value = (n, s) => n.toLocaleString("en-US", {maximumFractionDigits: s.decimals ?? 2}) + s.suffix;
  const within = (s, from, to) => s.data.filter(d => d.t >= from && d.t <= to);
  const extent = data => data.reduce(([lo, hi], d) => [Math.min(lo, d.v), Math.max(hi, d.v)], [Infinity, -Infinity]);
  function latestAt(data, t) {  // last observation on or before t
    let lo = 0, hi = data.length;
    while (lo < hi) { const m = (lo + hi) >> 1; if (data[m].t <= t) lo = m + 1; else hi = m; }
    return data[lo - 1];
  }
  const signed = (n, digits, unit) => {
    const size = Math.abs(n).toLocaleString("en-US", {minimumFractionDigits: digits, maximumFractionDigits: digits});
    if (!/[1-9]/.test(size)) return "No change";
    return `${n > 0 ? "▲ +" : "▼ \u2212"}${size}${unit}`;
  };
  function addMonths(t, n) {  // keeps to the end of the month if that day does not exist
    const d = new Date(t), y = d.getUTCFullYear(), m = d.getUTCMonth() + n;
    return Date.UTC(y, m, Math.min(d.getUTCDate(), new Date(Date.UTC(y, m + 1, 0)).getUTCDate()));
  }
  function monthsApart(data) {  // typical spacing: 0 daily, 1 monthly, 3 quarterly, 12 yearly
    const gaps = data.slice(1).map((d, i) => d.t - data[i].t).sort((a, b) => a - b);
    return gaps.length ? Math.round(gaps[gaps.length >> 1] / 2629800000) : 0;
  }
  // The observation n months before "last", or undefined if there is none close enough to compare with.
  function monthsBefore(s, last, n) {
    const t = addMonths(last.t, -n);
    if (!s.every) {
      const d = latestAt(s.data, t);
      return d && t - d.t <= 10 * 864e5 ? d : undefined;
    }
    return s.data.find(d => iso(d.t).slice(0, 7) === iso(t).slice(0, 7));
  }
  function trend(s, main, last) {  // [[label, text], ...]
    const kind = s.change;
    if (!kind || !last) return [];
    const since = main.length > 1 && `since ${MONTHS[new Date(main[0].t).getUTCMonth()]} ${new Date(main[0].t).getUTCFullYear()}`;
    const mean = data => value(Math.round(data.reduce((a, d) => a + d.v, 0) / data.length), s);
    if (kind === "average") {
      const rows = [3, 6, 12].map(n => {
        const data = s.data.filter(d => d.t <= last.t && iso(d.t).slice(0, 7) > iso(addMonths(last.t, -n)).slice(0, 7));
        return [`${n}-mo average`, data.length === n ? mean(data) : "n/a"];
      });
      return since ? [...rows, ["Average " + since, mean(main)]] : rows;
    }
    const change = from => {
      if (!from) return "n/a";
      if (kind === "percent") return signed((last.v / from.v - 1) * 100, 1, "%");
      return kind === "amount" ? signed(last.v - from.v, 2, s.suffix) : signed(last.v - from.v, 2, " pp");
    };
    const periods = s.every >= 12 ? [["1 year", 12], ["3 years", 36]]
      : s.every >= 3 ? [["1 quarter", 3], ["1 year", 12], ["3 years", 36]]
      : [["1 month", 1], ["3 months", 3], ["1 year", 12]];
    const rows = periods.map(([label, n]) => [label, change(monthsBefore(s, last, n))]);
    return since ? [...rows, [since.replace("s", "S"), change(main[0])]] : rows;
  }
  function nearest(data, t) {
    const before = latestAt(data, t);
    if (!before) return 0;
    const i = data.indexOf(before);
    return i + 1 < data.length && data[i + 1].t - t < t - before.t ? i + 1 : i;
  }
  function yTicks(lo, hi, count) {
    if (lo === hi) { const pad = Math.abs(lo) * 0.05 || 1; lo -= pad; hi += pad; }
    const raw = (hi - lo) / count, mag = 10 ** Math.floor(Math.log10(raw));
    const step = [1, 2, 2.5, 5, 10].find(m => m * mag >= raw) * mag;
    const out = [];
    for (let i = Math.floor(lo / step); ; i++) {
      out.push(+(i * step).toPrecision(12));
      if (i * step >= hi) return out;
    }
  }
  function xTicks(from, to, width) {
    const a = new Date(from), first = a.getUTCFullYear() * 12 + a.getUTCMonth();
    const perMonth = width / ((to - from) / 2629800000);
    const step = [1, 2, 3, 6, 12, 24, 60, 120].find(m => m * perMonth >= 70) || 240;
    const out = [];
    for (let m = Math.ceil(first / step) * step; ; m += step) {
      const t = Date.UTC(Math.floor(m / 12), m % 12);
      if (t > to) break;
      if (t >= from) out.push([t, step < 12 ? `${MONTHS[m % 12]} ${Math.floor(m / 12)}` : `${Math.floor(m / 12)}`]);
    }
    return out.length > 1 ? out : [[from, day(from)], [to, day(to)]];
  }

  // ---------- date range ----------
  function dates() {
    if (!("months" in range)) {
      const from = Math.max(range.from, bounds.from), to = Math.min(range.to, bounds.to);
      if (from < to) return {from, to};
      range = {months: null};
    }
    if (range.months == null) return {...bounds};
    return {from: Math.max(addMonths(bounds.to, -range.months), bounds.from), to: bounds.to};
  }

  const controls = el("div", "chart-controls"), presets = el("div", "chart-presets");
  presets.setAttribute("role", "group");
  presets.setAttribute("aria-label", "Date range");
  const buttons = PRESETS.map(([label, months]) => {
    const b = el("button", "", label);
    b.type = "button";
    b.onclick = () => { range = {months}; error.textContent = ""; draw(); };
    presets.append(b);
    return b;
  });
  const customDates = el("div", "chart-dates"), error = el("p", "chart-error");
  error.setAttribute("role", "status");
  const [fromInput, toInput] = ["From", "To"].map(name => {
    const label = el("label", "", name + " "), input = el("input");
    input.type = "date";
    input.onchange = applyCustom;
    input.onblur = () => { if (!error.textContent) syncInputs(); };
    label.append(input);
    customDates.append(label);
    return input;
  });
  function applyCustom() {
    const from = Date.parse(fromInput.value), to = Date.parse(toInput.value);
    if (!(from >= bounds.from && to <= bounds.to)) {
      error.textContent = `Choose dates between ${day(bounds.from)} and ${day(bounds.to)}.`;
    } else if (from >= to) {
      error.textContent = "The start date must be before the end date.";
    } else {
      error.textContent = "";
      range = {from, to};
      draw();
    }
  }
  function syncInputs() {
    const {from, to} = dates();
    fromInput.value = iso(from);
    toInput.value = iso(to);
  }
  controls.append(presets, customDates, error);
  const grid = el("div", "chart-grid");
  root.replaceChildren(controls, grid);

  // ---------- one card per series ----------
  function makeCard(s, isHeadline, drivers) {
    const card = {s, isHeadline, node: el("section"), latest: el("p", "chart-latest"), stats: el("dl", "chart-stats"), plot: el("div", "chart-plot")};
    card.node.append(el("h2", "", s.title), card.latest);
    const guide = el("div", "chart-guide");
    for (const [label, text] of [["What it is", s.about], ["How to read it", s.reading]]) {
      if (!text) continue;
      const p = el("p");
      p.append(el("b", "", label + ": "), text);
      guide.append(p);
    }
    if (!s.data.length) {
      card.latest.textContent = `Not available: the latest update could not fetch this series (${s.source}).`;
      card.node.append(guide);
      return card;
    }
    if (s.change) card.node.append(card.stats);
    if (isHeadline && drivers.length) {
      const label = el("label", "chart-overlay", "Overlay a driver "), select = el("select");
      select.append(new Option("None", ""), ...drivers.map(d => new Option(d.title, d.id)));
      select.value = overlayId;
      select.onchange = () => { overlayId = select.value; drawCard(card, dates()); };
      label.append(select);
      card.legend = el("div", "chart-legend");
      card.note = el("p", "chart-note");
      card.node.append(label, card.legend, card.note);
    }
    card.node.append(card.plot, guide);
    card.plot.tabIndex = 0;
    card.plot.setAttribute("role", "group");
    card.plot.setAttribute("aria-label", `${s.title} over time. Use the left and right arrow keys to read values.`);
    const atPointer = e => card.pointAt && card.pointAt(e.clientX - card.plot.getBoundingClientRect().left);
    card.plot.onpointermove = atPointer;
    card.plot.onpointerdown = atPointer;
    card.plot.onpointerleave = e => { if (e.pointerType === "mouse") card.clear && card.clear(); };
    card.plot.onblur = () => card.clear && card.clear();
    card.plot.onkeydown = e => {
      if (!card.move) return;
      const step = {ArrowLeft: -1, ArrowRight: 1, PageUp: -20, PageDown: 20, Home: -Infinity, End: Infinity}[e.key];
      if (step) { e.preventDefault(); card.move(step); }
      else if (e.key === "Escape") card.clear();
    };
    return card;
  }

  function drawCard(card, {from, to}) {
    if (!card.s.data.length) return;
    const {s, plot} = card, main = within(s, from, to);
    const driver = card.isHeadline && cards.map(c => c.s).find(d => d !== s && d.id === overlayId);
    const other = driver ? within(driver, from, to) : [];
    const lines = [{s, data: main, cls: ""}];
    let standardized = false, note = "";

    const last = latestAt(s.data, to);
    card.latest.replaceChildren(el("b", "", last ? value(last.v, s) : "No data"),
      ` ${last ? "as of " + iso(last.t) : "by " + iso(to)} (${s.source})`);
    card.stats.replaceChildren(...trend(s, main, last).map(([label, text]) => {
      const item = el("div");
      item.append(el("dt", "", label), el("dd", "", text));
      return item;
    }));

    if (driver && !other.length) {
      note = `${driver.title} has no observations in this date range.`;
    } else if (driver && main.length) {
      const [lo, hi] = extent(main), [lo2, hi2] = extent(other);
      const share = (hi - lo) / ((Math.max(hi, hi2) - Math.min(lo, lo2)) || 1);
      // No suffix means the unit is only in the title, so it cannot be matched.
      standardized = !s.suffix || s.suffix !== driver.suffix || share < MIN_HEADLINE_SHARE;
      if (standardized && other.length < 2) {
        standardized = false;
        note = `${driver.title} has only one observation in this date range, too few to compare.`;
      } else {
        lines.push({s: driver, data: other, cls: " overlay"});
        note = standardized
          ? "These two have different units or very different levels, so the chart shows how far each is from its own average over these dates, in standard deviations. Hover or tap for actual values."
          : "Both lines use the same scale.";
      }
    }
    for (const l of lines) {
      l.scale = v => v;
      if (standardized) {
        const mean = l.data.reduce((a, d) => a + d.v, 0) / l.data.length;
        const sd = Math.sqrt(l.data.reduce((a, d) => a + (d.v - mean) ** 2, 0) / l.data.length);
        l.scale = v => sd > 1e-9 ? (v - mean) / sd : 0;
      }
    }
    if (card.legend) {
      card.note.textContent = note;
      card.legend.replaceChildren(...(lines.length > 1 ? lines : []).map(l => {
        const item = el("span");
        item.append(el("i", "chart-key" + l.cls), l.s.title);
        return item;
      }));
    }

    const W = Math.max(plot.clientWidth, 200), H = card.isHeadline ? 320 : 200;
    const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
    svg.setAttribute("viewBox", `0 0 ${W} ${H}`);
    svg.setAttribute("height", H);
    svg.setAttribute("aria-hidden", "true");
    plot.replaceChildren(svg);
    card.pointAt = card.move = card.clear = null;
    if (!main.length) {
      svgEl(svg, "text", {x: W / 2, y: H / 2, "text-anchor": "middle"}, "No observations in this date range");
      return;
    }

    const [lo, hi] = extent(lines.flatMap(l => l.data.map(d => ({v: l.scale(d.v)}))));
    const ticks = yTicks(lo, hi, card.isHeadline ? 5 : 3);
    const tickText = n => standardized ? `${n > 0 ? "+" : ""}${n} SD` : value(n, s);
    const left = 14 + 7.5 * Math.max(...ticks.map(n => tickText(n).length)), bottom = H - 26;
    const endText = value(main[main.length - 1].v, s), right = W - 16 - 7.5 * endText.length, top = 24;
    const x = t => left + (t - from) / (to - from) * (right - left);
    const base = bottom - 14;  // leaves room for the low label above the dates
    const y = v => base - (v - ticks[0]) / (ticks[ticks.length - 1] - ticks[0]) * (base - top);
    for (const n of ticks) {
      svgEl(svg, "line", {class: "grid", x1: left, x2: right, y1: y(n), y2: y(n)});
      svgEl(svg, "text", {x: left - 8, y: y(n) + 4, "text-anchor": "end"}, tickText(n));
    }
    for (const [t, text] of xTicks(from, to, right - left)) {
      const px = x(t), half = text.length * 3.3;
      svgEl(svg, "text", {x: Math.min(Math.max(px, half), W - half), y: H - 6, "text-anchor": "middle"}, text);
    }
    for (const l of [...lines].reverse()) {
      svgEl(svg, "path", {class: "line" + l.cls, d: "M" + l.data.map(d => `${x(d.t).toFixed(1)} ${y(l.scale(d.v)).toFixed(1)}`).join("L")});
      const end = l.data[l.data.length - 1];
      svgEl(svg, "circle", {class: "dot" + l.cls, cx: x(end.t), cy: y(l.scale(end.v)), r: 4});
    }

    // ---------- values on the chart: latest, high and low of the main line ----------
    const spots = [];
    const label = (text, px, py, anchor) => {
      const w = text.length * 7, x0 = anchor === "start" ? px : px - w / 2;
      // Leave a label out if it would sit on another one.
      if (spots.some(b => x0 < b.x1 && x0 + w > b.x0 && Math.abs(py - b.y) < 14)) return;
      spots.push({x0, x1: x0 + w, y: py});
      svgEl(svg, "text", {class: "mark", x: px, y: py, "text-anchor": anchor}, text);
    };
    const endPoint = main[main.length - 1];
    label(endText, x(endPoint.t) + 8, y(lines[0].scale(endPoint.v)) + 4, "start");
    const [low, high] = extent(main);
    // With a second line drawn, high and low labels could be read as belonging to either.
    if (lines.length === 1 && low !== high) {
      for (const [name, v, dy] of [["High", high, -9], ["Low", low, 17]]) {
        const d = main.findLast(p => p.v === v), text = `${name} ${value(v, s)}`, half = text.length * 3.5;
        if (d !== endPoint) svgEl(svg, "circle", {class: "dot", cx: x(d.t), cy: y(v), r: 3});
        label(text, Math.min(Math.max(x(d.t), left + half), right - half), y(v) + dy, "middle");
      }
    }

    // ---------- hover, touch and keyboard readout ----------
    const hover = svgEl(svg, "g", {}), tip = el("div", "chart-tip");
    tip.setAttribute("role", "status");
    tip.hidden = true;
    plot.append(tip);
    let at = -1;
    function select(i) {
      at = Math.min(Math.max(i, 0), main.length - 1);
      const t = main[at].t, px = x(t);
      hover.replaceChildren();
      svgEl(hover, "line", {class: "cross", x1: px, x2: px, y1: top, y2: bottom});
      tip.replaceChildren(el("span", "", day(t)));
      for (const l of lines) {
        // Drivers are often monthly or quarterly: show the latest one known by
        // this date, and say which date it is for.
        const d = latestAt(l.s.data, t), row = el("div");
        if (l !== lines[0]) row.append(el("i", "chart-key overlay"));
        else if (lines.length > 1) row.append(el("i", "chart-key"));
        row.append(el("b", "", d ? value(d.v, l.s) : "No data yet"));
        if (lines.length > 1) row.append(el("span", "", ` ${l.s.title}${d && d.t !== t ? ` (${day(d.t)})` : ""}`));
        tip.append(row);
        if (d && d.t >= from) svgEl(hover, "circle", {class: "dot" + l.cls, cx: x(d.t), cy: y(l.scale(d.v)), r: 5});
      }
      tip.hidden = false;
      const w = tip.offsetWidth, side = px + 12 + w <= W ? px + 12 : px - 12 - w;
      tip.style.left = Math.min(Math.max(side, 0), Math.max(W - w, 0)) + "px";
    }
    card.pointAt = px => select(nearest(main, from + (px - left) / (right - left) * (to - from)));
    card.move = step => select(at < 0 ? (step === 1 || step === 20 || step === -Infinity ? 0 : main.length - 1) : at + step);
    card.clear = () => { hover.replaceChildren(); tip.hidden = true; at = -1; };
  }

  function draw() {
    if (!bounds) return;
    const d = dates();
    buttons.forEach((b, i) => b.setAttribute("aria-pressed", String("months" in range && range.months === PRESETS[i][1])));
    fromInput.min = toInput.min = iso(bounds.from);
    fromInput.max = toInput.max = iso(bounds.to);
    syncInputs();
    for (const c of cards) drawCard(c, d);
  }

  let width = 0;
  new ResizeObserver(() => {
    if (grid.clientWidth !== width) { width = grid.clientWidth; draw(); }
  }).observe(grid);

  return {
    show(series) {
      const parsed = series.map(s => ({...s, data: s.points.map(([d, v]) => ({t: Date.parse(d), v}))}));
      for (const s of parsed) s.every = monthsApart(s.data);
      const all = parsed.flatMap(s => s.data.map(d => d.t));
      bounds = all.length ? {from: all.reduce((a, b) => Math.min(a, b)), to: all.reduce((a, b) => Math.max(a, b))} : null;
      const drivers = parsed.slice(1).filter(s => s.data.length);
      if (!drivers.some(s => s.id === overlayId)) overlayId = "";
      error.textContent = "";
      cards = parsed.map((s, i) => makeCard(s, i === 0, drivers));
      controls.hidden = !bounds;
      grid.replaceChildren(...cards.map(c => c.node));
      draw();
    },
  };
}
