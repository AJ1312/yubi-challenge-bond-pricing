"use strict";
const byId = (id) => document.getElementById(id);
const fmt = (v, decimals = 4) =>
  v == null
    ? "—"
    : Number(v).toLocaleString("en-IN", {
        minimumFractionDigits: decimals,
        maximumFractionDigits: decimals,
      });
const prettyDate = (s) =>
  new Date(s + "T00:00:00Z").toLocaleDateString("en-GB", {
    day: "2-digit",
    month: "short",
    year: "numeric",
    timeZone: "UTC",
  });
let cases = [],
  index = 0,
  active,
  tab = "flows",
  version = 0;

async function api(path, data) {
  const response = await fetch(
    "/api/" + path,
    data === undefined
      ? {}
      : {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(data),
        },
  );
  const result = await response.json();
  if (!response.ok) throw new Error(result.error || "Request failed");
  return result;
}

function table(headers, rows) {
  const wrap = document.createElement("div");
  wrap.className = "scroll";
  const grid = document.createElement("table");
  wrap.append(grid);
  const head = grid.createTHead().insertRow();
  for (const h of headers) {
    const el = document.createElement("th");
    el.scope = "col";
    el.textContent = h;
    head.append(el);
  }
  const body = grid.createTBody();
  for (const row of rows) {
    const tr = body.insertRow();
    for (const value of row) tr.insertCell().textContent = value;
  }
  return wrap;
}

function details() {
  if (!active) return;
  const r = active.result,
    body = byId("detailContent");
  const heading = document.createElement("h2"),
    desc = document.createElement("p");
  body.replaceChildren(heading, desc);
  if (tab === "flows") {
    heading.textContent = "Cash-flow schedule";
    desc.textContent = r.flows.length
      ? "Remaining payments and present values per 100 face."
      : "All scheduled payments have settled.";
    body.append(
      table(
        [
          "Payment date",
          "Coupon",
          "Principal",
          "Discount factor",
          "Present value",
        ],
        r.flows.map((f) => [
          prettyDate(f.pay),
          fmt(f.coupon),
          fmt(f.principal, 2),
          fmt(f.discount_factor, 6),
          fmt(f.pv),
        ]),
      ),
    );
  } else if (tab === "risk") {
    heading.textContent = "Parallel rate shocks";
    desc.textContent =
      "Full repricing after a simultaneous shift in every continuous zero rate.";
    body.append(
      table(
        ["Shift (bp)", "Clean price", "Price change"],
        r.shocks.map((s) => [
          (s.bp > 0 ? "+" : "") + s.bp,
          fmt(s.clean),
          fmt(Number(s.clean) - Number(r.clean)),
        ]),
      ),
    );
  } else {
    heading.textContent = "Price elasticity of demand";
    const fit = r.demand;
    desc.textContent =
      fit.status === "Estimated"
        ? "Log–log slope " +
          fmt(fit.elasticity, 3) +
          " · R² " +
          fmt(fit.r_squared, 3) +
          " · " +
          fit.count +
          " observations. This describes association in the supplied sample."
        : fit.status + ".";
    const edit = document.createElement("button");
    edit.textContent = "Edit observations";
    edit.onclick = () => editor("demand", "Demand observations");
    body.append(
      table(
        ["Observed price", "Quantity demanded"],
        (active.input.demand || []).map((o) => [o.price, o.quantity]),
      ),
      edit,
    );
  }
}

function drawCurve() {
  if (!active) return;
  const canvas = byId("curveChart");
  const w = canvas.clientWidth,
    h = canvas.clientHeight,
    dpr = window.devicePixelRatio || 1;
  if (!w || !h) return;
  canvas.width = Math.round(w * dpr);
  canvas.height = Math.round(h * dpr);
  const c = canvas.getContext("2d");
  c.scale(dpr, dpr);
  c.font = "10px Arial";
  c.lineWidth = 1;
  const m = active.input.market,
    base = Date.parse(m.as_of);
  const nodes = m.curve.map((n) => [
    (Date.parse(n.date) - base) / 86400000,
    Number(n.zero_pct),
  ]);
  const rs = nodes.map((n) => n[1]),
    spread = Math.max(0.25, Math.max(...rs) - Math.min(...rs));
  const min = Math.min(...rs) - spread * 0.13,
    max = Math.max(...rs) + spread * 0.13;
  const left = 44,
    right = w - 15,
    top = 11,
    bottom = h - 24,
    horizon = nodes.at(-1)[0];
  const x = (days) => left + (days / horizon) * (right - left);
  const y = (rate) => bottom - ((rate - min) / (max - min)) * (bottom - top);
  for (let i = 0; i < 4; i++) {
    const rate = min + ((max - min) * i) / 3,
      line = y(rate);
    c.strokeStyle = "#e1e7dd";
    c.setLineDash([3, 4]);
    c.beginPath();
    c.moveTo(left, line);
    c.lineTo(right, line);
    c.stroke();
    c.fillStyle = "#58695f";
    c.textAlign = "right";
    c.fillText(rate.toFixed(2), left - 7, line + 3);
  }
  c.setLineDash([]);
  for (let i = 0; i < 5; i++) {
    const days = (horizon * i) / 4;
    c.textAlign = i === 4 ? "right" : i === 0 ? "left" : "center";
    c.fillText(
      (days / 365).toFixed(horizon < 365 ? 2 : 1) + "y",
      x(days),
      bottom + 17,
    );
  }
  // The curve interpolates log discount factors. Implied zero rates are curved between pillars.
  const points = [[0, nodes[0][1]]];
  let prev = points[0];
  for (const [days, rate] of nodes) {
    for (let i = 1; i <= 24; i++) {
      const a = i / 24,
        t = prev[0] + (days - prev[0]) * a;
      points.push([t, (prev[0] * prev[1] * (1 - a) + days * rate * a) / t]);
    }
    prev = [days, rate];
  }
  const path = () => {
    c.beginPath();
    points.forEach(([d, r], i) =>
      i ? c.lineTo(x(d), y(r)) : c.moveTo(x(d), y(r)),
    );
  };
  path();
  c.lineTo(right, bottom);
  c.lineTo(left, bottom);
  c.closePath();
  const grad = c.createLinearGradient(0, top, 0, bottom);
  grad.addColorStop(0, "#b7d7bb");
  grad.addColorStop(1, "#f7faf4");
  c.fillStyle = grad;
  c.fill();
  path();
  c.strokeStyle = "#267052";
  c.lineWidth = 2;
  c.stroke();
  nodes.forEach(([d, r]) => {
    c.beginPath();
    c.arc(x(d), y(r), 3, 0, Math.PI * 2);
    c.fillStyle = "white";
    c.fill();
    c.stroke();
  });
}

function render() {
  const { bond, market } = active.input,
    r = active.result;
  byId("bonds").options[index].textContent = bond.name + " · " + bond.id;
  for (const key of ["clean", "dirty", "accrued", "dv01"])
    byId(key).textContent = fmt(r[key], key === "dv01" ? 5 : 4);
  byId("value").textContent =
    market.currency + " " + fmt(r.settlement_value, 2);
  byId("duration").textContent =
    r.duration == null ? "—" : fmt(r.duration, 2) + " years";
  byId("payments").textContent = r.flows.length;
  byId("quoteName").textContent =
    bond.name +
    " · " +
    fmt(bond.coupon_pct, 2) +
    "% · " +
    bond.maturity.slice(0, 4);
  byId("asof").textContent = "Settlement · " + prettyDate(market.as_of);
  byId("fingerprint").textContent = active.sha256.slice(0, 12);
  byId("fingerprint").title = active.sha256;
  byId("proofStatus").textContent = "";
  details();
  drawCurve();
}

async function selectCase(i) {
  const requestVersion = ++version;
  const result = await api("price", cases[i]);
  if (requestVersion !== version) return;
  index = i;
  active = result;
  byId("bonds").value = String(i);
  render();
}

function showDialog(title) {
  const dialog = byId("modal");
  byId("modalTitle").textContent = title;
  const body = byId("modalBody");
  body.replaceChildren();
  dialog.showModal();
  return body;
}

function editor(field, title) {
  if (!active) return;
  const body = showDialog(title);
  const input = document.createElement("textarea"),
    error = document.createElement("p"),
    save = document.createElement("button");
  input.setAttribute("aria-label", title + " JSON");
  input.spellcheck = false;
  input.value = JSON.stringify(active.input[field] || [], null, 2);
  error.className = "error";
  error.setAttribute("role", "alert");
  save.className = "primary";
  save.textContent = "Apply and reprice";
  save.onclick = async () => {
    save.disabled = true;
    try {
      const candidate = { ...active.input, [field]: JSON.parse(input.value) };
      const result = await api("price", candidate);
      cases[index] = candidate;
      active = result;
      render();
      byId("modal").close();
    } catch (e) {
      error.textContent = e.message;
    } finally {
      save.disabled = false;
    }
  };
  body.append(input, error, save);
  input.focus();
}
byId("bonds").onchange = (e) =>
  selectCase(Number(e.target.value)).catch(
    (e) => (byId("notice").textContent = e.message),
  );
byId("terms").onclick = () => editor("bond", "Instrument terms");
byId("marketEdit").onclick = () => editor("market", "Market snapshot");
byId("guide").onclick = () => {
  const body = showDialog("Model notes");
  body.className = "notes";
  for (const line of [
    "Prices and cash flows use 100 units of face value. Settlement value scales the dirty price to the instrument’s face amount.",
    "Rates are annual continuously compounded percentages. Discount factors use ACT/365F and interpolate linearly in log space.",
    "DV01 is the local price decrease per basis point of parallel curve increase. The rate shocks tab fully reprices each scenario.",
    "Edits stay in this browser session. Export the receipt to preserve your inputs and replay the result.",
  ]) {
    const p = document.createElement("p");
    p.textContent = line;
    body.append(p);
  }
};
document.querySelectorAll("[data-tab]").forEach(
  (b) =>
    (b.onclick = () => {
      tab = b.dataset.tab;
      document
        .querySelectorAll("[data-tab]")
        .forEach((t) => t.setAttribute("aria-pressed", String(t === b)));
      details();
    }),
);
byId("download").onclick = () => {
  if (!active) return;
  const url = URL.createObjectURL(
    new Blob([JSON.stringify(active, null, 2) + "\n"], {
      type: "application/json",
    }),
  );
  const link = document.createElement("a");
  link.href = url;
  link.download = "ledgerline-" + active.sha256.slice(0, 12) + ".json";
  link.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
};
byId("replay").onclick = async () => {
  if (!active) return;
  const checked = active;
  try {
    await api("verify", checked);
    if (active === checked)
      byId("proofStatus").textContent =
        "Matched all inputs, cash flows and results.";
  } catch (e) {
    byId("proofStatus").textContent = e.message;
  }
};
byId("verifyOpen").onclick = () => byId("file").click();
byId("file").onchange = async (e) => {
  const f = e.target.files[0];
  if (!f) return;
  try {
    if (f.size > 2000000) throw new Error("Receipt exceeds the 2 MB limit.");
    const response = await fetch("/api/verify", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: f,
    });
    const r = await response.json();
    if (!response.ok) throw new Error(r.error);
    byId("notice").textContent =
      "Replay matched uploaded receipt " + r.verified.slice(0, 12) + ".";
  } catch (err) {
    byId("notice").textContent = "Verification failed. " + err.message;
  }
  e.target.value = "";
};
new ResizeObserver(drawCurve).observe(byId("curveChart"));
(async () => {
  cases = await api("examples");
  cases.forEach((s, i) =>
    byId("bonds").add(new Option(s.bond.name + " · " + s.bond.id, String(i))),
  );
  await selectCase(0);
})().catch((e) => (byId("notice").textContent = e.message));
