/* Shared behaviour: sidebar, CSRF-aware fetch, validation, UI helpers. */
(function () {
  "use strict";
  const csrf = document.querySelector('meta[name="csrf-token"]')?.content || "";

  // fetch wrapper that always sends the CSRF token and parses JSON
  window.api = async function (url, { method = "GET", body } = {}) {
    const res = await fetch(url, {
      method,
      headers: { "X-CSRFToken": csrf, "X-Requested-With": "fetch", "Content-Type": "application/json" },
      body: body ? JSON.stringify(body) : undefined,
      credentials: "same-origin",
    });
    let data = {};
    try { data = await res.json(); } catch (e) { /* non-JSON error page */ }
    if (!res.ok) throw new Error(data.error || "Request failed (" + res.status + ")");
    return data;
  };

  // mobile sidebar
  const sidebar = document.getElementById("sidebar");
  const backdrop = document.getElementById("sidebarBackdrop");
  document.getElementById("sidebarToggle")?.addEventListener("click", () => {
    sidebar.classList.toggle("open");
    backdrop.classList.toggle("show");
  });
  backdrop?.addEventListener("click", () => { sidebar.classList.remove("open"); backdrop.classList.remove("show"); });

  // auto-dismiss flash messages
  document.querySelectorAll(".flash-wrap .alert").forEach((el) => {
    setTimeout(() => bootstrap.Alert.getOrCreateInstance(el).close(), 7000);
  });

  // show / hide password
  document.querySelectorAll(".toggle-pw").forEach((btn) => {
    btn.addEventListener("click", () => {
      const input = btn.parentElement.querySelector("input");
      const show = input.type === "password";
      input.type = show ? "text" : "password";
      btn.querySelector("i").className = show ? "bi bi-eye-slash" : "bi bi-eye";
    });
  });

  // password strength + confirm match (register / reset)
  const pw = document.querySelector("input[data-pw-main]");
  const confirmPw = document.querySelector("input[data-pw-confirm]");
  if (pw) {
    const meter = document.querySelector(".pw-meter span");
    const score = (v) => [v.length >= 8, /[A-Za-z]/.test(v), /\d/.test(v), /[^A-Za-z0-9]/.test(v), v.length >= 12].filter(Boolean).length;
    pw.addEventListener("input", () => {
      const s = score(pw.value);
      if (meter) { meter.style.width = s * 20 + "%"; meter.style.background = s <= 2 ? "#dc2626" : s <= 3 ? "#d97706" : "#16a34a"; }
      checkMatch();
    });
  }
  function checkMatch() {
    if (!pw || !confirmPw) return;
    confirmPw.setCustomValidity(confirmPw.value && confirmPw.value !== pw.value ? "Passwords do not match" : "");
  }
  confirmPw?.addEventListener("input", checkMatch);

  // Bootstrap validation for every form with .needs-validation
  document.querySelectorAll("form.needs-validation").forEach((form) => {
    form.addEventListener("submit", (e) => {
      checkMatch();
      if (!form.checkValidity()) { e.preventDefault(); e.stopPropagation(); }
      form.classList.add("was-validated");
    });
  });

  // confirm dialogs: <form data-confirm="Are you sure?">
  document.querySelectorAll("form[data-confirm]").forEach((f) => {
    f.addEventListener("submit", (e) => { if (!confirm(f.dataset.confirm)) e.preventDefault(); });
  });

  // prevent double submission and show a spinner (needed for the AI call, which can take a while)
  document.querySelectorAll("form[data-loading]").forEach((f) => {
    f.addEventListener("submit", () => {
      if (!f.checkValidity()) return;
      const btn = f.querySelector('button[type="submit"]');
      if (btn) { btn.disabled = true; btn.innerHTML = '<span class="spinner-border spinner-border-sm me-2"></span>' + f.dataset.loading; }
    });
  });

  // image preview on the profile page
  document.getElementById("profileImageInput")?.addEventListener("change", (e) => {
    const file = e.target.files[0];
    if (!file) return;
    if (file.size > 2 * 1024 * 1024) { alert("Image must be 2 MB or smaller."); e.target.value = ""; return; }
    const img = document.getElementById("profilePreview");
    if (img) { img.src = URL.createObjectURL(file); img.classList.remove("d-none"); document.getElementById("profileInitial")?.classList.add("d-none"); }
  });

  // profile: edit / save toggle
  const profileForm = document.getElementById("profileForm");
  if (profileForm) {
    const fields = profileForm.querySelectorAll("input:not([type=hidden]), select, textarea");
    const setEditing = (on) => {
      fields.forEach((f) => (f.disabled = !on));
      document.getElementById("editBtn").classList.toggle("d-none", on);
      document.getElementById("saveBar").classList.toggle("d-none", !on);
    };
    setEditing(profileForm.dataset.startEditing === "1");
    document.getElementById("editBtn").addEventListener("click", () => setEditing(true));
    document.getElementById("cancelBtn").addEventListener("click", () => location.reload());
  }

  // assessment: answered counter + highlight
  const quiz = document.getElementById("assessmentForm");
  if (quiz) {
    const counter = document.getElementById("answeredCount");
    const update = () => {
      const answered = new Set([...quiz.querySelectorAll("input[type=radio]:checked")].map((r) => r.name)).size;
      const rated = [...quiz.querySelectorAll("select[data-self]")].filter((s) => s.value !== "").length;
      if (counter) counter.textContent = answered + " answers, " + rated + " self-ratings";
      quiz.querySelectorAll(".question").forEach((q) => q.classList.toggle("answered", !!q.querySelector("input:checked")));
    };
    quiz.addEventListener("change", update);
    update();

    // practice quiz level filter (All / Beginner / Intermediate / Expert) + optional 10m countdown timer
    const filterGroup = document.getElementById("practiceLevelFilter");
    filterGroup?.addEventListener("click", (e) => {
      const btn = e.target.closest("button[data-diff]");
      if (!btn) return;
      const diff = btn.dataset.diff;
      filterGroup.querySelectorAll("button").forEach((b) => {
        b.classList.toggle("btn-gradient", b === btn);
        b.classList.toggle("btn-soft", b !== btn);
        b.classList.toggle("active", b === btn);
      });
      quiz.querySelectorAll(".question[data-q-diff]").forEach((q) => {
        q.classList.toggle("d-none", diff !== "all" && q.dataset.qDiff !== diff);
      });
    });

    const pTimerBtn = document.getElementById("practiceTimerBtn");
    const pTimeText = document.getElementById("practiceTimeText");
    const pTimerBox = document.getElementById("practiceTimer");
    let pTimerId = null, pSeconds = 600;
    const fmtP = (s) => String(Math.floor(s / 60)).padStart(2, "0") + ":" + String(s % 60).padStart(2, "0");
    pTimerBtn?.addEventListener("click", () => {
      if (pTimerId) {
        clearInterval(pTimerId); pTimerId = null; pSeconds = 600;
        pTimeText.textContent = "00:00"; pTimerBox.classList.remove("warn");
        pTimerBtn.innerHTML = '<i class="bi bi-play-fill me-1"></i>Start 10m timer';
        return;
      }
      pSeconds = 600;
      pTimeText.textContent = fmtP(pSeconds);
      pTimerBtn.innerHTML = '<i class="bi bi-stop-fill me-1"></i>Reset timer';
      pTimerId = setInterval(() => {
        pSeconds = Math.max(0, pSeconds - 1);
        pTimeText.textContent = fmtP(pSeconds);
        pTimerBox.classList.toggle("warn", pSeconds <= 60);
        if (pSeconds === 0) {
          clearInterval(pTimerId); pTimerId = null;
          alert("10-minute practice timer finished! Submitting your current answers.");
          quiz.submit();
        }
      }, 1000);
    });
  }

  // adaptive timed quiz
  const aqBox = document.getElementById("adaptiveQuizBox");
  if (aqBox) {
    const setup = document.getElementById("aqSetup");
    const stage = document.getElementById("aqStage");
    const startBtn = document.getElementById("aqStartBtn");
    const submitBtn = document.getElementById("aqSubmitBtn");
    const nextBtn = document.getElementById("aqNextBtn");
    const finishEarlyBtn = document.getElementById("aqFinishEarlyBtn");
    const timerBox = document.getElementById("aqTimer");
    const timeText = document.getElementById("aqTimeText");
    const fb = document.getElementById("aqFeedback");
    const optsBox = document.getElementById("aqOptions");
    let currentQ = null, nextQ = null, timerId = null, secondsLeft = 0, answeredCount = 0;

    const diffPillClass = (d) => "pill " + (d === "easy" ? "pill-met" : d === "hard" ? "pill-high" : "pill-medium");
    const diffLabel = (d) => (d === "easy" ? "Beginner" : d === "hard" ? "Expert" : "Intermediate");
    const formatTime = (s) => String(Math.floor(s / 60)).padStart(2, "0") + ":" + String(s % 60).padStart(2, "0");

    function stopTimer() {
      if (timerId) { clearInterval(timerId); timerId = null; }
    }
    async function finishQuiz() {
      stopTimer();
      submitBtn.disabled = true; nextBtn.disabled = true; finishEarlyBtn.disabled = true;
      try {
        const res = await api("/assessment/adaptive/finish", { method: "POST" });
        window.location.href = res.redirect_url;
      } catch (err) {
        alert(err.message);
        window.location.reload();
      }
    }
    function startTimer(totalSeconds) {
      stopTimer();
      secondsLeft = totalSeconds;
      timeText.textContent = formatTime(secondsLeft);
      timerId = setInterval(() => {
        secondsLeft = Math.max(0, secondsLeft - 1);
        timeText.textContent = formatTime(secondsLeft);
        timerBox.classList.toggle("warn", secondsLeft <= 30);
        if (secondsLeft === 0) {
          stopTimer();
          if (answeredCount > 0) finishQuiz();
          else { alert("Time is up!"); window.location.reload(); }
        }
      }, 1000);
    }
    function renderQuestion(q, progress) {
      currentQ = q; nextQ = null;
      document.getElementById("aqCounter").textContent = "Question " + (progress.answered + 1) + " of " + progress.total;
      document.getElementById("aqSkillBadge").textContent = q.skill_name;
      const diffBadge = document.getElementById("aqDiffBadge");
      diffBadge.className = diffPillClass(q.difficulty);
      diffBadge.textContent = diffLabel(q.difficulty);
      const streakBadge = document.getElementById("aqStreakBadge");
      streakBadge.classList.toggle("d-none", progress.streak < 2);
      streakBadge.textContent = "Streak: " + progress.streak;
      document.getElementById("aqBar").style.width = Math.round((progress.answered * 100) / progress.total) + "%";
      document.getElementById("aqQuestionText").textContent = q.question_text;

      optsBox.innerHTML = "";
      q.options.forEach((o) => {
        const label = document.createElement("label");
        label.className = "q-option";
        label.dataset.oid = o.id;
        const inp = document.createElement("input");
        inp.type = "radio"; inp.name = "aq_opt"; inp.value = o.id;
        label.appendChild(inp);
        label.appendChild(document.createTextNode(o.option_text));
        optsBox.appendChild(label);
      });
      fb.className = "alert d-none mb-3";
      fb.textContent = "";
      submitBtn.classList.remove("d-none");
      submitBtn.disabled = false;
      nextBtn.classList.add("d-none");
    }

    startBtn?.addEventListener("click", async () => {
      startBtn.disabled = true;
      try {
        const res = await api("/assessment/adaptive/start", {
          method: "POST",
          body: {
            skill_id: document.getElementById("aqSkill").value || null,
            count: Number(document.getElementById("aqCount").value || 10),
            level: document.querySelector("input[name='aqLevel']:checked")?.value || "intermediate",
            quiz_style: document.getElementById("aqStyle")?.value || "adaptive",
          },
        });
        answeredCount = 0;
        setup.classList.add("d-none");
        stage.classList.remove("d-none");
        renderQuestion(res.question, res.progress);
        startTimer(res.time_limit_sec);
      } catch (err) {
        alert(err.message);
      } finally {
        startBtn.disabled = false;
      }
    });

    submitBtn?.addEventListener("click", async () => {
      const checked = optsBox.querySelector("input[name='aq_opt']:checked");
      if (!checked) { alert("Please select an option first."); return; }
      submitBtn.disabled = true;
      try {
        const res = await api("/assessment/adaptive/answer", {
          method: "POST",
          body: { question_id: currentQ.id, option_id: Number(checked.value) },
        });
        answeredCount = res.progress.answered;
        finishEarlyBtn.classList.remove("d-none");
        optsBox.querySelectorAll("input").forEach((i) => (i.disabled = true));
        optsBox.querySelectorAll(".q-option").forEach((lbl) => {
          const oid = Number(lbl.dataset.oid);
          if (oid === res.correct_option_id) lbl.classList.add("opt-correct");
          else if (oid === Number(checked.value) && !res.is_correct) lbl.classList.add("opt-wrong");
        });
        fb.className = "alert mb-3 " + (res.is_correct ? "alert-success" : "alert-danger");
        fb.innerHTML = "";
        const strong = document.createElement("strong");
        strong.textContent = res.is_correct ? "Correct! " : "Not quite. ";
        fb.appendChild(strong);
        fb.appendChild(document.createTextNode(res.explanation));
        document.getElementById("aqBar").style.width = Math.round((res.progress.answered * 100) / res.progress.total) + "%";

        nextQ = res.next_question;
        if (nextQ) nextQ._progress = res.progress;
        submitBtn.classList.add("d-none");
        nextBtn.textContent = nextQ ? "Next Question →" : "Finish & Save Results";
        nextBtn.classList.remove("d-none");
      } catch (err) {
        alert(err.message);
        submitBtn.disabled = false;
      }
    });

    nextBtn?.addEventListener("click", () => {
      if (nextQ) renderQuestion(nextQ, nextQ._progress);
      else finishQuiz();
    });
    finishEarlyBtn?.addEventListener("click", finishQuiz);
  }

  // AI mock interview chat
  const ivForm = document.getElementById("interviewAnswerForm");
  if (ivForm) {
    const feed = document.getElementById("interviewFeed");
    const input = document.getElementById("interviewAnswerInput");
    const sendBtn = document.getElementById("interviewSendBtn");
    if (feed) feed.scrollTop = feed.scrollHeight;

    const pillCls = (d) => "pill text-capitalize " + (d === "easy" ? "pill-met" : d === "hard" ? "pill-high" : "pill-medium");

    ivForm.addEventListener("submit", async (e) => {
      e.preventDefault();
      const text = input.value.trim();
      if (text.length < 3) { alert("Please write a short answer before submitting."); return; }
      sendBtn.disabled = true;
      sendBtn.innerHTML = '<span class="spinner-border spinner-border-sm me-1"></span>Evaluating…';
      try {
        const id = ivForm.dataset.interviewId;
        const res = await api("/mock-interview/" + id + "/answer", { method: "POST", body: { answer: text } });

        const uBubble = document.createElement("div");
        uBubble.className = "chat-bubble chat-user";
        uBubble.textContent = text;
        feed.appendChild(uBubble);

        const eBubble = document.createElement("div");
        eBubble.className = "chat-bubble chat-eval";
        const scCls = res.turn.score >= 4 ? "pill-met" : res.turn.score === 3 ? "pill-medium" : "pill-high";
        eBubble.innerHTML = '<div class="d-flex justify-content-between align-items-center mb-1"><strong class="small"><i class="bi bi-clipboard2-check me-1 text-primary"></i>Evaluation</strong><span class="pill ' + scCls + '">Score: ' + res.turn.score + '/5</span></div>';
        const fbDiv = document.createElement("div"); fbDiv.className = "small mb-2"; fbDiv.textContent = res.turn.feedback;
        const stDiv = document.createElement("div"); stDiv.className = "small text-success"; stDiv.innerHTML = "<strong>Strengths:</strong> "; stDiv.appendChild(document.createTextNode(res.turn.strengths));
        const msDiv = document.createElement("div"); msDiv.className = "small text-muted"; msDiv.innerHTML = "<strong>To improve:</strong> "; msDiv.appendChild(document.createTextNode(res.turn.missing_points));
        eBubble.append(fbDiv, stDiv, msDiv);
        feed.appendChild(eBubble);

        if (res.completed) {
          window.location.href = "/mock-interview?id=" + id;
          return;
        }
        if (res.next_turn) {
          const qBubble = document.createElement("div");
          qBubble.className = "chat-bubble chat-ai";
          qBubble.innerHTML = '<div class="d-flex justify-content-between align-items-center gap-2 mb-1"><strong class="small text-primary"><i class="bi bi-robot me-1"></i>Interviewer · Q' + res.next_turn.turn_number + '</strong><span class="' + pillCls(res.next_turn.difficulty) + '">' + res.next_turn.difficulty + '</span></div>';
          const qTxt = document.createElement("div"); qTxt.textContent = res.next_turn.question_text;
          qBubble.appendChild(qTxt);
          feed.appendChild(qBubble);
        }
        input.value = "";
        feed.scrollTop = feed.scrollHeight;
      } catch (err) {
        alert(err.message);
      } finally {
        sendBtn.disabled = false;
        sendBtn.innerHTML = '<i class="bi bi-send me-1"></i>Submit answer';
      }
    });
  }

  // roadmap: tick tasks
  document.querySelectorAll(".task-check").forEach((box) => {
    box.addEventListener("change", async () => {
      const row = box.closest(".task");
      box.disabled = true;
      try {
        const res = await api("/roadmap/task/" + box.dataset.id + "/toggle", { method: "POST", body: { completed: box.checked } });
        row.classList.toggle("done", box.checked);
        updateRoadmapProgress(res.counts);
        const week = box.closest(".week-card");
        const done = week.querySelectorAll(".task-check:checked").length;
        week.querySelector(".week-done").textContent = done;
      } catch (err) {
        box.checked = !box.checked;
        alert(err.message);
      } finally { box.disabled = false; }
    });
  });
  function updateRoadmapProgress(c) {
    if (!c) return;
    document.querySelectorAll("[data-rm-percent]").forEach((el) => (el.textContent = c.percent + "%"));
    document.querySelectorAll("[data-rm-bar]").forEach((el) => (el.style.width = c.percent + "%"));
    document.querySelectorAll("[data-rm-done]").forEach((el) => (el.textContent = c.done));
    document.querySelectorAll("[data-rm-pending]").forEach((el) => (el.textContent = c.pending));
  }

  // resources: search + filters
  const resList = document.getElementById("resourceList");
  if (resList) {
    const q = document.getElementById("resSearch"), type = document.getElementById("resType"),
      cat = document.getElementById("resCategory"), none = document.getElementById("resNone"),
      count = document.getElementById("resCount");
    const apply = () => {
      const term = q.value.trim().toLowerCase();
      let shown = 0;
      resList.querySelectorAll("[data-res]").forEach((card) => {
        const ok = (!term || card.dataset.search.includes(term)) &&
          (!type.value || card.dataset.type === type.value) && (!cat.value || card.dataset.category === cat.value);
        card.classList.toggle("d-none", !ok);
        if (ok) shown++;
      });
      none.classList.toggle("d-none", shown > 0);
      count.textContent = shown;
    };
    [q, type, cat].forEach((el) => el.addEventListener("input", apply));
    document.getElementById("resReset").addEventListener("click", () => { q.value = type.value = cat.value = ""; apply(); });
    apply();
  }

  // career page: filter cards by keyword
  const careerSearch = document.getElementById("careerSearch");
  careerSearch?.addEventListener("input", () => {
    const t = careerSearch.value.trim().toLowerCase();
    document.querySelectorAll("[data-career]").forEach((c) => c.classList.toggle("d-none", t && !c.dataset.career.includes(t)));
  });

  // admin: open edit modal pre-filled from the row's data-json
  document.querySelectorAll("[data-edit-modal]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const modalEl = document.querySelector(btn.dataset.editModal);
      const data = JSON.parse(btn.dataset.json || "{}");
      const form = modalEl.querySelector("form");
      form.reset();
      Object.entries(data).forEach(([k, v]) => {
        const el = form.elements[k];
        if (!el) return;
        if (el.type === "checkbox") el.checked = !!v;
        else if (el.type === "radio" || el.length) { [...form.querySelectorAll('[name="' + k + '"]')].forEach((r) => (r.checked = String(r.value) === String(v))); }
        else el.value = v == null ? "" : v;
      });
      modalEl.querySelector(".modal-title").textContent = btn.dataset.title || "Edit";
      bootstrap.Modal.getOrCreateInstance(modalEl).show();
    });
  });
  document.querySelectorAll("[data-add-modal]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const modalEl = document.querySelector(btn.dataset.addModal);
      const form = modalEl.querySelector("form");
      form.reset();
      if (form.elements.id) form.elements.id.value = "";
      if (form.elements.is_active) form.elements.is_active.checked = true;
      modalEl.querySelector(".modal-title").textContent = btn.dataset.title || "Add";
      bootstrap.Modal.getOrCreateInstance(modalEl).show();
    });
  });
})();
