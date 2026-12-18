/* Chart.js charts. Every chart is filled from JSON endpoints backed by SQLite. */
(function () {
  "use strict";
  if (typeof Chart === "undefined") return;

  const C = { blue: "#3b6ef6", purple: "#7c3aed", green: "#16a34a", amber: "#d97706", red: "#dc2626", grey: "#a3aac6", ink: "#1e2340", grid: "#e9ecf5" };
  Chart.defaults.font.family = '"Inter", system-ui, sans-serif';
  Chart.defaults.color = "#6b7394";
  Chart.defaults.plugins.legend.labels.usePointStyle = true;
  const LEVEL_NAMES = ["", "Beginner", "Basic", "Intermediate", "Advanced", "Expert"];
  const levelAxis = { min: 0, max: 5, ticks: { stepSize: 1, callback: (v) => LEVEL_NAMES[v] || "" }, grid: { color: C.grid } };
  const noData = (canvas, msg) => {
    const p = document.createElement("div");
    p.className = "empty"; p.innerHTML = '<i class="bi bi-bar-chart"></i>' + msg;
    canvas.parentElement.replaceWith(p);
  };
  const get = (url) => fetch(url, { credentials: "same-origin", headers: { "X-Requested-With": "fetch" } }).then((r) => r.json());
  const el = (id) => document.getElementById(id);

  function skillBars(canvas, skills) {
    new Chart(canvas, {
      type: "bar",
      data: {
        labels: skills.labels,
        datasets: [
          { label: "Required", data: skills.required, backgroundColor: "rgba(124,58,237,.85)", borderRadius: 6 },
          { label: "Current (assessed only)", data: skills.current, backgroundColor: "rgba(59,110,246,.9)", borderRadius: 6 },
        ],
      },
      options: { maintainAspectRatio: false, scales: { y: levelAxis, x: { grid: { display: false } } },
        plugins: { tooltip: { callbacks: { label: (c) => c.dataset.label + ": " + (c.raw == null ? "Not assessed" : LEVEL_NAMES[c.raw]) } } } },
    });
  }
  function doughnut(canvas, status) {
    const total = status.values.reduce((a, b) => a + b, 0);
    if (!total) return noData(canvas, "Choose a career to see your skill status.");
    new Chart(canvas, {
      type: "doughnut",
      data: { labels: status.labels, datasets: [{ data: status.values, backgroundColor: [C.green, C.amber, C.red, C.grey], borderWidth: 2, borderColor: "#fff" }] },
      options: { maintainAspectRatio: false, cutout: "66%", plugins: { legend: { position: "bottom" } } },
    });
  }
  function weekly(canvas, w) {
    new Chart(canvas, {
      type: "bar",
      data: { labels: w.labels, datasets: [
        { label: "Tasks completed", data: w.tasks, backgroundColor: C.blue, borderRadius: 6 },
        { label: "Assessments", data: w.assessments, backgroundColor: C.purple, borderRadius: 6 } ] },
      options: { maintainAspectRatio: false, scales: { y: { beginAtZero: true, ticks: { stepSize: 1, precision: 0 }, grid: { color: C.grid } }, x: { grid: { display: false } } } },
    });
  }

  // ---- dashboard ----
  if (el("chartSkills")) get("/api/dashboard-data").then((d) => {
    skillBars(el("chartSkills"), d.skills);
    doughnut(el("chartStatus"), d.status);
    weekly(el("chartWeekly"), d.weekly);
  });

  // ---- skill gap page ----
  if (el("gapRadar") || el("gapBars")) get("/api/analysis").then((d) => {
    const assessed = d.skills.filter((s) => s.current != null);
    if (el("gapBars")) skillBars(el("gapBars"), { labels: d.skills.map((s) => s.name), required: d.skills.map((s) => s.required), current: d.skills.map((s) => s.current) });
    if (el("gapRadar")) {
      if (assessed.length < 3) return noData(el("gapRadar"), "Assess at least 3 skills to see the radar chart.");
      new Chart(el("gapRadar"), {
        type: "radar",
        data: { labels: assessed.map((s) => s.name), datasets: [
          { label: "Required", data: assessed.map((s) => s.required), borderColor: C.purple, backgroundColor: "rgba(124,58,237,.12)", pointBackgroundColor: C.purple },
          { label: "Current", data: assessed.map((s) => s.current), borderColor: C.blue, backgroundColor: "rgba(59,110,246,.2)", pointBackgroundColor: C.blue } ] },
        options: { maintainAspectRatio: false, scales: { r: { min: 0, max: 5, ticks: { stepSize: 1, backdropColor: "transparent" }, grid: { color: C.grid } } } },
      });
    }
  });

  // ---- progress page ----
  if (el("chartImprove")) get("/api/progress-data").then((d) => {
    if (d.improvement.labels.length) {
      new Chart(el("chartImprove"), {
        type: "bar",
        data: { labels: d.improvement.labels, datasets: [
          { label: "First assessment", data: d.improvement.first, backgroundColor: "rgba(163,170,198,.9)", borderRadius: 6 },
          { label: "Latest level", data: d.improvement.latest, backgroundColor: C.blue, borderRadius: 6 } ] },
        options: { maintainAspectRatio: false, scales: { y: levelAxis, x: { grid: { display: false } } } },
      });
    } else noData(el("chartImprove"), "Complete an assessment to track improvement.");
    weekly(el("chartWeeklyP"), d.weekly);
    if (d.scores.values.length) {
      new Chart(el("chartScores"), {
        type: "line",
        data: { labels: d.scores.labels, datasets: [{ label: "Quiz score %", data: d.scores.values, borderColor: C.purple, backgroundColor: "rgba(124,58,237,.12)", fill: true, tension: .3, pointRadius: 4 }] },
        options: { maintainAspectRatio: false, scales: { y: { min: 0, max: 100, grid: { color: C.grid } }, x: { grid: { display: false } } } },
      });
    } else noData(el("chartScores"), "No quiz attempts yet.");
    if (d.roadmap.labels.length) {
      new Chart(el("chartRoadmap"), {
        type: "bar",
        data: { labels: d.roadmap.labels, datasets: [
          { label: "Completed", data: d.roadmap.done, backgroundColor: C.green, borderRadius: 4 },
          { label: "Pending", data: d.roadmap.pending, backgroundColor: "#dfe3ee", borderRadius: 4 } ] },
        options: { maintainAspectRatio: false, scales: { x: { stacked: true, grid: { display: false } }, y: { stacked: true, beginAtZero: true, ticks: { precision: 0 }, grid: { color: C.grid } } } },
      });
    } else noData(el("chartRoadmap"), "Generate a roadmap to see completion by week.");
  });

  // ---- admin ----
  const adm = el("chartAdmin");
  if (adm) {
    const data = JSON.parse(adm.dataset.chart);
    new Chart(adm, {
      type: "bar",
      data: { labels: data.map((d) => d.title), datasets: [{ label: "Students", data: data.map((d) => d.students), backgroundColor: [C.blue, C.purple, C.green, C.amber, C.red, C.grey], borderRadius: 8 }] },
      options: { maintainAspectRatio: false, plugins: { legend: { display: false } }, scales: { y: { beginAtZero: true, ticks: { precision: 0 }, grid: { color: C.grid } }, x: { grid: { display: false } } } },
    });
  }
})();
