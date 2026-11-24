"use strict";
// Lab panels for the database-backed page. Every number comes from the local /api routes.
(() => {
  const $ = (id) => document.getElementById(id);
  const say = (id, value) => { $(id).textContent = value; };
  const share = (value) => (100 * value).toFixed(1) + "%";
  const NAMES = {"Porto": "Porto", "San Francisco": "San Francisco", "Chengdu": "Chengdu", "Xi'an": "Xi’an"};
  const MINUTES = [3, 5, 8], PAGE = 15;
  const lab = window.queryLab;
  if (!lab) return;

  function api(path, params = {}) {
    const query = new URLSearchParams(params).toString();
    return window.fetch(path + (query ? "?" + query : "")).then((response) => response.json().then((body) => {
      if (!response.ok) throw new Error(body.error || "Request failed");
      return body;
    }));
  }

  function cell(row, content) {
    const td = row.insertCell();
    if (typeof content === "string") td.textContent = content;
    else if (content) td.append(content);
    return td;
  }

  function link(label, href, name) {
    const a = document.createElement("a");
    a.textContent = label;
    a.href = href;
    if (name) a.setAttribute("download", name);
    return a;
  }

  // Journey explorer -------------------------------------------------------------------------
  let page = 0, total = 0;
  const filters = () => ({
    city: $("lab-city").value, checkpoint: $("lab-minute").value,
    p_min: String(Math.min(1, Math.max(0, Number($("lab-pmin").value) / 100))),
    p_max: String(Math.min(1, Math.max(0, Number($("lab-pmax").value) / 100))),
    limit: String(PAGE), offset: String(page * PAGE),
  });

  function search() {
    say("lab-count", "Searching…");
    api("/api/journeys", filters()).then((result) => {
      total = result.total;
      const body = $("lab-rows");
      body.replaceChildren();
      const cutoff = lab.threshold();
      for (const item of result.rows) {
        const row = body.insertRow();
        row.setAttribute("data-state", item.probability >= cutoff - 1e-12 ? "in" : "out");
        row.setAttribute("data-loaded", String(item.trip_id === lab.current().trip_id));
        cell(row, item.trip_id);
        cell(row, item.split);
        cell(row, item.start_at_utc.slice(0, 16).replace("T", " ") + " UTC");
        cell(row, share(item.raw));
        cell(row, share(item.probability));
        cell(row, item.median_min.toFixed(1) + " min");
        const actions = cell(row, null), load = document.createElement("button");
        load.type = "button";
        load.textContent = "Load";
        load.addEventListener("click", () => open(item.trip_id));
        actions.append(load, link("JSON", "/api/replay?trip=" + encodeURIComponent(item.trip_id),
                                  item.trip_id.replace(/[^A-Za-z0-9_-]+/g, "_") + ".json"));
      }
      const pages = Math.max(1, Math.ceil(total / PAGE));
      say("lab-count", total.toLocaleString("en-US") + " " + NAMES[$("lab-city").value] + " journeys between " +
          $("lab-pmin").value + "% and " + $("lab-pmax").value + "% at minute " + $("lab-minute").value + ".");
      say("lab-page", "Page " + (page + 1) + " of " + pages);
      $("lab-prev").disabled = page === 0;
      $("lab-next").disabled = page + 1 >= pages;
    }).catch((error) => say("lab-count", error.message));
  }

  function open(tripId) {
    say("lab-count", "Loading " + tripId + "…");
    api("/api/replay", {trip: tripId}).then((item) => {
      lab.load(item);
      say("lab-source", "Selected slot: " + item.trip_id);
      search();
    }).catch((error) => say("lab-count", error.message));
  }

  $("lab-form").addEventListener("submit", (event) => { event.preventDefault(); page = 0; search(); });
  $("lab-prev").addEventListener("click", () => { page = Math.max(0, page - 1); search(); });
  $("lab-next").addEventListener("click", () => { page++; search(); });

  // Cohort query for every city ---------------------------------------------------------------
  let mode = "calibrated", pending = null;
  function grid() {
    const threshold = Number($("grid-threshold").value) / 100, deadline = Number($("grid-deadline").value);
    say("grid-threshold-label", $("grid-threshold").value + "%");
    $("grid-calibrated").setAttribute("aria-pressed", String(mode === "calibrated"));
    $("grid-raw").setAttribute("aria-pressed", String(mode === "raw"));
    $("grid-deadline").disabled = mode !== "raw";
    say("grid-sql", mode === "calibrated" ?
      "SELECT trip FROM forecasts WHERE city = ? AND minute = m AND calibrated_p ≥ " + threshold.toFixed(2) :
      "SELECT trip, SUM(mass) AS p FROM atoms WHERE city = ? AND minute = m AND time_left ≤ " + deadline +
      " − m GROUP BY trip HAVING p ≥ " + threshold.toFixed(2));
    say("grid-note", mode === "calibrated" ?
      "Calibrated chances exist only for the fixed pickup + 13 min deadline, the one the calibrators were fitted for." :
      "Raw mode adds up the model's 13 equally weighted guesses that finish before your deadline. It is not calibrated.");
    const params = {threshold: String(threshold), mode, deadline: String(mode === "raw" ? deadline : 13)};
    api("/api/grid", params).then((result) => {
      const body = $("grid-rows");
      body.replaceChildren();
      for (const city of Object.keys(NAMES)) {
        const row = body.insertRow();
        cell(row, NAMES[city]);
        for (const minute of MINUTES) {
          const r = result.rows.find((item) => item.city === city && item.checkpoint_min === minute);
          const td = cell(row, r.selected.toLocaleString("en-US") + " of " + r.eligible.toLocaleString("en-US"));
          const bar = document.createElement("span"), fill = document.createElement("span");
          bar.className = "grid-bar";
          fill.setAttribute("style", "width:" + (r.eligible ? (100 * r.selected / r.eligible).toFixed(1) : 0) + "%");
          bar.append(fill);
          td.append(bar);
        }
        const downloads = cell(row, null);
        for (const minute of MINUTES) {
          const query = new URLSearchParams({city, checkpoint: String(minute), outcomes: $("grid-outcomes").checked ? "1" : "0"});
          downloads.append(link("m" + minute, "/api/export.csv?" + query, city.replace(/[^A-Za-z]+/g, "_") + "_minute" + minute + ".csv"));
        }
      }
    }).catch((error) => say("grid-note", error.message));
  }
  const soon = () => { window.clearTimeout(pending); pending = window.setTimeout(grid, 150); };
  $("grid-threshold").addEventListener("input", soon);
  $("grid-deadline").addEventListener("input", soon);
  $("grid-outcomes").addEventListener("change", grid);
  $("grid-calibrated").addEventListener("click", () => { mode = "calibrated"; grid(); });
  $("grid-raw").addEventListener("click", () => { mode = "raw"; grid(); });

  // Models and provenance --------------------------------------------------------------------
  api("/api/models").then((models) => {
    const body = $("model-rows");
    for (const model of models) {
      const row = body.insertRow();
      cell(row, model.label);
      cell(row, model.seeds ? String(model.seeds) : "—");
      cell(row, model.per_journey ? "Replayable" : "Metrics only");
    }
    const replayable = models.filter((m) => m.per_journey).length;
    say("models-note", replayable + " of " + models.length + " models have per-journey forecasts in the evidence release. " +
        "The others appear through their stored metrics in the city swap.");
  }).catch((error) => say("models-note", error.message));

  api("/api/meta").then((meta) => {
    const facts = [
      ["Evidence release", meta.evidence_release], ["Built", meta.built_at_utc.replace("T", " ").replace("+00:00", " UTC")],
      ["Journeys with forecasts", meta.report.journeys_with_forecasts.toLocaleString("en-US")],
      ["Forecast states", meta.report.states.toLocaleString("en-US")],
      ["Selection check", "matches the classroom store in all " + meta.report.selection.length + " city × minute cohorts"],
      ["GPS stored for", meta.fixes_scope],
    ];
    for (const [name, value] of facts) {
      const div = document.createElement("div"), dt = document.createElement("dt"), dd = document.createElement("dd");
      dt.textContent = name;
      dd.textContent = value;
      div.append(dt, dd);
      $("data-facts").append(div);
    }
  }).catch(() => {});

  say("lab-source", "Selected slot: " + lab.current().trip_id);
  search();
  grid();
})();
