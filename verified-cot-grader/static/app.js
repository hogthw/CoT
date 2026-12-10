/* Verified-CoT AI Suite Frontend Application (6-Tab Flagship Product) */

const state = {
  problems: [],
  submissions: [],
  currentProblem: null,
  currentSubmissionId: null,
  lastGradeResult: null,
  lastExperimentsReport: null,
  suggestedRubric: null,
  config: null,
  // Socratic Tutor state
  tutorProblem: null,
  tutorCompleted: [],
  tutorHintLevel: 0,
};

const ERROR_BADGE_CLASS = {
  CORRECT: "badge-green",
  CORRECT_BY_CHANCE: "badge-amber",
  CALCULATOR_ERROR: "badge-amber",
  SYMBOL_MAPPING_ERROR: "badge-orange",
  ONE_STEP_MISSING: "badge-orange",
  SEMANTIC_ERROR: "badge-red",
};

const ERROR_LABELS = {
  CORRECT: "Đúng hoàn toàn",
  CORRECT_BY_CHANCE: "Đáp số đúng nhưng sai/thiếu lập luận",
  CALCULATOR_ERROR: "Lỗi tính toán / biến đổi đại số",
  SYMBOL_MAPPING_ERROR: "Gán nhầm số liệu đề bài",
  ONE_STEP_MISSING: "Thiếu bước suy luận",
  SEMANTIC_ERROR: "Hiểu sai đề / Lập luận sai",
};

const DIFF_LABELS = { easy: "Dễ (2 bước)", medium: "Trung bình (3–4 bước)", hard: "Khó (Đại số)" };

function $(id) {
  return document.getElementById(id);
}

function escapeHtml(str) {
  return String(str ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

function showToast(msg) {
  const el = $("toast");
  el.textContent = msg;
  el.classList.remove("hidden");
  clearTimeout(window._toastTimer);
  window._toastTimer = setTimeout(() => el.classList.add("hidden"), 3400);
}

async function api(path, options = {}) {
  const res = await fetch(path, {
    headers: { "Content-Type": "application/json", ...(options.headers || {}) },
    ...options,
  });
  const data = await res.json();
  if (!res.ok) throw new Error(data.error || `HTTP ${res.status}`);
  return data;
}

/* ==================== TAB NAVIGATION ==================== */
function switchTab(tabName) {
  document.querySelectorAll(".nav-item").forEach((btn) => {
    btn.classList.toggle("active", btn.dataset.tab === tabName);
  });
  document.querySelectorAll(".tab-panel").forEach((panel) => {
    panel.classList.toggle("active", panel.id === `tab-${tabName}`);
  });
  if (tabName === "tutor") initTutorIfNeeded();
  if (tabName === "batch") loadBatchSubmissions();
  if (tabName === "analytics") loadAnalyticsAndEda();
  if (tabName === "settings") loadSettings();
}

document.querySelectorAll(".nav-item").forEach((btn) => {
  btn.addEventListener("click", () => switchTab(btn.dataset.tab));
});

/* ==================== PROBLEMS & SAMPLES ==================== */
async function loadProblems(selectId = null) {
  const data = await api("/api/problems");
  state.problems = data.problems || [];

  const opts = state.problems
    .map((p) => `<option value="${escapeHtml(p.id)}">[${escapeHtml(p.id)}] ${escapeHtml(p.title)}</option>`)
    .join("");

  $("problemSelect").innerHTML = opts;
  $("tutorProblemSelect").innerHTML = opts;

  const batchSel = $("batchProblemFilter");
  const prevBatchVal = batchSel.value;
  batchSel.innerHTML = `<option value="">Tất cả đề bài</option>` + opts;
  batchSel.value = prevBatchVal;

  if (selectId && state.problems.some((p) => p.id === selectId)) {
    $("problemSelect").value = selectId;
  }
  await onProblemChange();
}

async function onProblemChange() {
  const pid = $("problemSelect").value;
  const prob = state.problems.find((p) => p.id === pid);
  if (!prob) return;
  state.currentProblem = prob;
  state.currentSubmissionId = null;

  $("problemGradeBadge").textContent = prob.grade || "Toán tự luận";
  $("problemDiffBadge").textContent = DIFF_LABELS[prob.difficulty] || "Trung bình";
  $("problemTextView").textContent = prob.problem_text;
  $("expectedAnswerView").textContent = prob.expected_answer ?? "Không xác định";
  $("maxScoreView").textContent = `${prob.max_score} điểm`;

  $("rubricPreviewList").innerHTML = (prob.rubric || [])
    .map((r) => `<li><strong>[${escapeHtml(r.id)} - ${r.points}đ]</strong> ${escapeHtml(r.title)}</li>`)
    .join("");

  const subData = await api(`/api/submissions?problem_id=${encodeURIComponent(pid)}`);
  const samples = subData.submissions || [];
  const chipsEl = $("sampleChips");

  if (!samples.length) {
    chipsEl.innerHTML = `<span class="muted">Chưa có bài nộp mẫu cho đề này.</span>`;
  } else {
    chipsEl.innerHTML = samples
      .map((s) => {
        const tag = s.ground_truth_error || s.ai_error_type || "";
        const shortTag =
          tag === "CORRECT"
            ? "Đúng"
            : tag === "CALCULATOR_ERROR"
            ? "Sai tính toán"
            : tag === "ONE_STEP_MISSING"
            ? "Thiếu bước"
            : tag === "SYMBOL_MAPPING_ERROR"
            ? "Nhầm số liệu"
            : tag === "CORRECT_BY_CHANCE"
            ? "Đoán đáp số"
            : tag === "SEMANTIC_ERROR"
            ? "Sai bản chất"
            : "Mẫu";
        return `<button class="chip" data-sid="${escapeHtml(s.id)}">${escapeHtml(s.id)}: ${shortTag}</button>`;
      })
      .join("");

    chipsEl.querySelectorAll(".chip").forEach((chip) => {
      chip.addEventListener("click", () => {
        chipsEl.querySelectorAll(".chip").forEach((c) => c.classList.remove("active"));
        chip.classList.add("active");
        const s = samples.find((item) => item.id === chip.dataset.sid);
        if (s) loadSubmissionIntoGrader(s);
      });
    });

    if (!$("studentSolutionInput").value.trim() && samples[0]) {
      loadSubmissionIntoGrader(samples[0]);
      const firstChip = chipsEl.querySelector(".chip");
      if (firstChip) firstChip.classList.add("active");
    }
  }
}

function loadSubmissionIntoGrader(s) {
  state.currentSubmissionId = s.id;
  $("studentNameInput").value = s.student_name || "";
  $("classNameInput").value = s.class_name || "5A1";
  $("studentSolutionInput").value = s.student_solution || "";
  if (s.ai_result) {
    renderGradeResult(s.ai_result, null, s);
  }
}

$("problemSelect").addEventListener("change", () => {
  $("studentSolutionInput").value = "";
  onProblemChange();
});

/* ==================== GRADING & OCR GUARD ==================== */
async function runGrade(save = false) {
  if (!state.currentProblem) return;
  const solution = $("studentSolutionInput").value.trim();
  if (!solution) {
    showToast("Vui lòng nhập bài làm của học sinh.");
    return;
  }

  const btn = save ? $("btnGradeAndSave") : $("btnGradeNow");
  const origText = btn.textContent;
  btn.disabled = true;
  btn.textContent = "Đang kiểm chứng & chấm bài...";

  try {
    const compareAll = $("compareAllToggle").checked;
    const payload = {
      problem_id: state.currentProblem.id,
      student_solution: solution,
      strategy: "verified_cot",
      compare_all: compareAll,
      save,
      student_name: $("studentNameInput").value.trim() || "Học sinh mới",
      class_name: $("classNameInput").value.trim() || "5A1",
      submission_id: save ? state.currentSubmissionId : null,
    };
    const data = await api("/api/grade", { method: "POST", body: JSON.stringify(payload) });
    state.lastGradeResult = data.result;
    if (data.submission) state.currentSubmissionId = data.submission.id;
    renderGradeResult(data.result, data.comparison, data.submission);
    showToast(save ? "Đã chấm và lưu vào Sổ điểm!" : `Chấm xong trong ${data.result.latency_ms} ms!`);
  } catch (err) {
    showToast(`Lỗi chấm bài: ${err.message}`);
  } finally {
    btn.disabled = false;
    btn.textContent = origText;
  }
}

function renderOcrGuardBanner(guard) {
  const banner = $("ocrGuardBanner");
  if (!guard || guard.risk_level === "none") {
    banner.classList.add("hidden");
    banner.innerHTML = "";
    return;
  }
  banner.className = `ocr-guard-banner ${guard.risk_level}`;
  const misreads = guard.suspected_misreads || [];
  const listHtml = misreads.length
    ? `<ul>${misreads
        .map(
          (m) =>
            `<li>${escapeHtml(m.message)} <button class="btn btn-outline btn-sm" style="margin-left:6px" onclick="applyOcrRepair('${escapeHtml(
              m.original_eq
            )}', '${escapeHtml(m.repaired_eq)}')">✨ Sửa thành '${escapeHtml(m.repaired_eq)}'</button></li>`
        )
        .join("")}</ul>`
    : "";

  const title =
    guard.triage === "REJECT_TO_TEACHER"
      ? "🛑 OCR Guard: CHỮ QUÁ MỜ — TỪ CHỐI CHẤM TỰ ĐỘNG"
      : "⚠️ OCR Guard: NGHI NGỜ ĐỌC NHẦM CHỮ VIẾT TAY";

  banner.innerHTML = `<strong>${title}</strong><br />${escapeHtml(guard.summary)}${listHtml}`;
  banner.classList.remove("hidden");
}

window.applyOcrRepair = function (origEq, repairedEq) {
  const ta = $("studentSolutionInput");
  if (ta.value.includes(origEq)) {
    ta.value = ta.value.replace(origEq, repairedEq);
    showToast(`Đã sửa '${origEq}' → '${repairedEq}'. Đang chấm lại...`);
    runGrade(false);
  }
};

function renderGradeResult(res, comparison = null, submission = null) {
  $("gradeEmptyState").classList.add("hidden");
  $("gradeResultPanel").classList.remove("hidden");

  renderOcrGuardBanner(res.ocr_guard);

  $("engineUsedBadge").textContent = `${res.engine || "builtin"} · ${res.latency_ms ?? 0}ms`;
  $("resScoreValue").textContent = Number(res.score).toFixed(2).replace(/\.00$/, ".0");
  $("resMaxScore").textContent = `/ ${res.max_score} đ`;

  const errBadge = $("resErrorBadge");
  const errCode = res.error_type || "SEMANTIC_ERROR";
  errBadge.className = `badge ${ERROR_BADGE_CLASS[errCode] || "badge-slate"}`;
  errBadge.textContent = (res.error_meta && res.error_meta.label_vi) || ERROR_LABELS[errCode] || errCode;

  $("resAltMethodBadge").classList.toggle("hidden", !res.alternative_method_accepted);
  $("resPaperRef").textContent = res.error_meta ? `Tham chiếu bài báo chuẩn: ${res.error_meta.paper_ref}` : "";
  $("resAnswerCompare").innerHTML = `Đáp số học sinh: <strong>${escapeHtml(
    res.student_final_answer ?? "Không tìm thấy"
  )}</strong> &nbsp;|&nbsp; Đáp số chuẩn: <strong>${escapeHtml(res.expected_answer ?? "?")}</strong>`;

  const cmpSec = $("comparisonSection");
  if (comparison) {
    cmpSec.classList.remove("hidden");
    const cards = [
      { key: "direct", title: "1. Direct Prompting", proposed: false },
      { key: "vanilla_cot", title: "2. Vanilla CoT (Wei et al.)", proposed: false },
      { key: "verified_cot", title: "3. Verified-CoT (Đề xuất)", proposed: true },
    ];
    $("compare3Grid").innerHTML = cards
      .map((c) => {
        const item = comparison[c.key];
        const ec = item.error_type;
        return `
          <div class="cmp-card ${c.proposed ? "proposed" : ""}">
            <div class="cmp-title">${c.title}</div>
            <div class="cmp-score">${item.score} / ${item.max_score} đ</div>
            <div class="cmp-err"><span class="badge ${ERROR_BADGE_CLASS[ec] || "badge-slate"}">${escapeHtml(
          ERROR_LABELS[ec] || ec
        )}</span></div>
            <div class="cmp-note">${escapeHtml(item.teacher_feedback || "")}</div>
          </div>
        `;
      })
      .join("");
  } else {
    cmpSec.classList.add("hidden");
  }

  const steps = res.step_verifications || [];
  $("stepVerifyList").innerHTML = steps.length
    ? steps
        .map((st) => {
          const statusLabel =
            st.status === "valid"
              ? `<span class="badge badge-green">✓ Biểu thức hợp lệ</span>`
              : st.status === "calculator_error"
              ? `<span class="badge badge-amber">✗ Lỗi tính toán</span>`
              : st.status === "algebra_error"
              ? `<span class="badge badge-red">✗ Biến đổi đại số sai</span>`
              : st.status === "ecf"
              ? `<span class="badge badge-indigo">↪ Lỗi dây chuyền (ECF)</span>`
              : `<span class="badge badge-slate">Lời dẫn / Kết luận</span>`;

          const eqPills = (st.equations || [])
            .map((eq) => {
              const cls = eq.is_valid === true ? "ok" : eq.is_valid === false ? "bad" : "";
              const icon = eq.is_valid === true ? "✓" : eq.is_valid === false ? "✗" : "•";
              return `<span class="eq-pill ${cls}" title="${escapeHtml(eq.message)}">${icon} ${escapeHtml(eq.raw)}</span>`;
            })
            .join("");

          return `
            <div class="step-card ${escapeHtml(st.status)}">
              <div class="step-top">
                <span class="step-num">Bước ${st.step_index}</span>
                ${statusLabel}
              </div>
              <div class="step-raw">${escapeHtml(st.raw_text)}</div>
              ${eqPills ? `<div class="step-eq-badges">${eqPills}</div>` : ""}
              ${st.error_detail ? `<div class="step-err-msg">⚠️ ${escapeHtml(st.error_detail)}</div>` : ""}
            </div>
          `;
        })
        .join("")
    : `<div class="muted">Không có bước nào được trích xuất.</div>`;

  $("rubricScoreList").innerHTML = (res.rubric_breakdown || [])
    .map((r) => {
      const cls = r.awarded_points >= r.max_points ? "full" : r.awarded_points > 0 ? "partial" : "zero";
      return `
        <div class="rubric-row">
          <div>
            <div class="rubric-row-title">[${escapeHtml(r.id)}] ${escapeHtml(r.title)}</div>
            <div class="rubric-row-reason">${escapeHtml(r.reason)}</div>
          </div>
          <div class="rubric-pts ${cls}">${r.awarded_points} / ${r.max_points}đ</div>
        </div>
      `;
    })
    .join("");

  const tScore = submission && submission.approved && submission.teacher_score != null ? submission.teacher_score : res.score;
  $("teacherScoreInput").value = tScore;
  $("teacherScoreInput").max = res.max_score;
  $("teacherFeedbackInput").value = (submission && submission.teacher_feedback) || res.teacher_feedback || "";
  $("approvalStatusText").innerHTML =
    submission && submission.approved
      ? `<span class="badge badge-green">✓ Giáo viên đã duyệt (${submission.teacher_score}đ)</span>`
      : submission
      ? `<span class="badge badge-amber">Đã lưu (${escapeHtml(submission.id)}) — Chờ GV duyệt</span>`
      : `<span class="badge badge-slate">Bản chấm xem trước (chưa lưu)</span>`;

  $("cotReasoningPre").textContent = res.cot_reasoning || "";
}

$("btnGradeNow").addEventListener("click", () => runGrade(false));
$("btnGradeAndSave").addEventListener("click", () => runGrade(true));

$("btnSimulateOcrNoise").addEventListener("click", async () => {
  const sol = $("studentSolutionInput").value.trim();
  if (!sol || !state.currentProblem) return;
  try {
    const res = await api("/api/ocr/simulate-noise", {
      method: "POST",
      body: JSON.stringify({ problem_id: state.currentProblem.id, student_solution: sol, noise_rate: 0.35 }),
    });
    $("studentSolutionInput").value = res.noisy_solution;
    showToast("Đã giả lập lỗi đọc nhầm chữ viết tay (OCR Noise) — Đang chạy Verified-CoT + OCR Guard!");
    await runGrade(false);
  } catch (err) {
    showToast(`Lỗi giả lập OCR: ${err.message}`);
  }
});

$("ocrImageInput").addEventListener("change", async (e) => {
  const file = e.target.files[0];
  if (!file) return;
  const reader = new FileReader();
  reader.onload = async () => {
    const dataUrl = String(reader.result);
    $("ocrPreviewImg").src = dataUrl;
    $("ocrPreviewBox").classList.remove("hidden");
    const b64 = dataUrl.split(",")[1];
    try {
      showToast("Đã nạp ảnh bài làm! Đang thử trích xuất OCR...");
      const res = await api("/api/ocr", {
        method: "POST",
        body: JSON.stringify({ image_base64: b64, mime_type: file.type || "image/png" }),
      });
      if (res.ok && res.text) {
        $("studentSolutionInput").value = res.text;
        showToast("Đã trích xuất văn bản bài làm thành công!");
      } else {
        showToast(res.message || "Ảnh đã hiển thị để đối chiếu (cấu hình Gemini/OpenAI Vision để tự đọc text).");
      }
    } catch (err) {
      showToast(`Lỗi OCR: ${err.message}`);
    }
  };
  reader.readAsDataURL(file);
  e.target.value = "";
});

$("btnClearOcrImage").addEventListener("click", () => {
  $("ocrPreviewBox").classList.add("hidden");
  $("ocrPreviewImg").src = "";
});

$("btnApproveSubmission").addEventListener("click", async () => {
  if (!state.currentProblem) return;
  try {
    if (!state.currentSubmissionId) await runGrade(true);
    if (!state.currentSubmissionId) return;
    const res = await api(`/api/submissions/${encodeURIComponent(state.currentSubmissionId)}/approve`, {
      method: "POST",
      body: JSON.stringify({
        teacher_score: parseFloat($("teacherScoreInput").value),
        teacher_feedback: $("teacherFeedbackInput").value.trim(),
      }),
    });
    $("approvalStatusText").innerHTML = `<span class="badge badge-green">✓ Giáo viên đã duyệt (${res.submission.teacher_score}đ)</span>`;
    showToast("Đã duyệt điểm và cập nhật vào Sổ điểm!");
  } catch (err) {
    showToast(`Lỗi duyệt điểm: ${err.message}`);
  }
});

/* ==================== TAB 2: SOCRATIC MATH TUTOR ==================== */
function initTutorIfNeeded() {
  if (!state.tutorProblem && state.problems.length) {
    loadTutorProblem(state.problems[0].id);
  }
}

function loadTutorProblem(pid) {
  const prob = state.problems.find((p) => p.id === pid);
  if (!prob) return;
  state.tutorProblem = prob;
  state.tutorCompleted = [];
  state.tutorHintLevel = 0;

  $("tutorProblemSelect").value = pid;
  $("tutorProblemText").textContent = prob.problem_text;
  $("tutorChatFeed").innerHTML = "";
  appendTutorMessage(
    "tutor",
    `Chào em! Mình cùng giải bài toán "${prob.title}" từng bước một nhé.\nBài này gồm ${(prob.rubric || []).length} bước chính. Em hãy viết bước tính đầu tiên (kèm phép tính có dấu '=') gửi cho thầy/cô nhé!`
  );
  renderTutorMilestones(0);
}

function renderTutorMilestones(progressPct) {
  const prob = state.tutorProblem;
  if (!prob) return;
  $("tutorProgressBadge").textContent = `${progressPct}% hoàn thành`;
  $("tutorProgressBar").style.width = `${progressPct}%`;

  const rubric = prob.rubric || [];
  let foundCurrent = false;
  $("tutorMilestones").innerHTML = rubric
    .map((r, idx) => {
      const isDone = state.tutorCompleted.includes(r.id);
      const isCurrent = !isDone && !foundCurrent;
      if (isCurrent) foundCurrent = true;
      const cls = isDone ? "done" : isCurrent ? "current" : "";
      const icon = isDone ? "✅" : isCurrent ? "👉" : "🔒";
      // Hide exact equation/answer in milestone label until completed!
      const title = isDone ? r.title : r.title.split("(")[0].trim();
      return `<div class="milestone-item ${cls}"><span>${icon}</span><span>Bước ${idx + 1}: ${escapeHtml(title)}</span></div>`;
    })
    .join("");
}

function appendTutorMessage(role, text) {
  const feed = $("tutorChatFeed");
  const div = document.createElement("div");
  div.className = `chat-msg ${role}`;
  div.textContent = text.replace(/\*\*/g, "");
  feed.appendChild(div);
  feed.scrollTop = feed.scrollHeight;
}

async function sendTutorMessage(forceHint = false) {
  if (!state.tutorProblem) return;
  const inputEl = $("tutorInput");
  let msg = inputEl.value.trim();
  if (forceHint) {
    state.tutorHintLevel += 1;
    msg = msg || "Em xin gợi ý cho bước hiện tại ạ";
  } else if (!msg) {
    showToast("Hãy nhập bước giải của em trước khi gửi nhé.");
    return;
  }

  appendTutorMessage("student", msg);
  inputEl.value = "";

  try {
    const res = await api("/api/tutor/step", {
      method: "POST",
      body: JSON.stringify({
        problem_id: state.tutorProblem.id,
        student_message: msg,
        completed_step_ids: state.tutorCompleted,
        hint_level: forceHint ? state.tutorHintLevel : 0,
      }),
    });
    if (res.status === "step_passed" || res.status === "completed") {
      state.tutorHintLevel = 0;
    }
    state.tutorCompleted = res.completed_step_ids || [];
    appendTutorMessage("tutor", res.reply);
    renderTutorMilestones(res.progress_pct || 0);
  } catch (err) {
    showToast(`Lỗi Gia sư: ${err.message}`);
  }
}

$("tutorProblemSelect").addEventListener("change", (e) => loadTutorProblem(e.target.value));
$("btnTutorReset").addEventListener("click", () => state.tutorProblem && loadTutorProblem(state.tutorProblem.id));
$("btnTutorSend").addEventListener("click", () => sendTutorMessage(false));
$("btnTutorHint").addEventListener("click", () => sendTutorMessage(true));
$("tutorInput").addEventListener("keydown", (e) => {
  if (e.key === "Enter" && !e.shiftKey) {
    e.preventDefault();
    sendTutorMessage(false);
  }
});

/* ==================== TAB 3: BATCH CLASS GRADING & IMPORT/EXPORT ==================== */
async function loadBatchSubmissions() {
  const pid = $("batchProblemFilter").value;
  const cname = $("batchClassFilter").value;
  const errFilter = $("batchErrorFilter").value;
  const params = new URLSearchParams();
  if (pid) params.set("problem_id", pid);
  if (cname) params.set("class_name", cname);

  const data = await api(`/api/submissions?${params.toString()}`);
  let subs = data.submissions || [];

  const clsSel = $("batchClassFilter");
  if (clsSel.options.length <= 1) {
    const allSubs = (await api("/api/submissions")).submissions || [];
    const classes = [...new Set(allSubs.map((s) => s.class_name).filter(Boolean))].sort();
    clsSel.innerHTML =
      `<option value="">Tất cả lớp</option>` +
      classes.map((c) => `<option value="${escapeHtml(c)}">${escapeHtml(c)}</option>`).join("");
    clsSel.value = cname;
  }

  if (errFilter) {
    subs = subs.filter((s) => s.ai_error_type === errFilter);
  }
  state.submissions = subs;

  $("btnExportCsv").href = `/api/submissions/export-csv?${params.toString()}`;
  $("btnExportJson").href = `/api/submissions/export-json?${params.toString()}`;
  const approvedCnt = subs.filter((s) => s.approved).length;
  $("batchCountInfo").textContent = `Hiển thị: ${subs.length} bài | Đã duyệt: ${approvedCnt}`;

  $("batchTableBody").innerHTML = subs
    .map((s) => {
      const ec = s.ai_error_type || "SEMANTIC_ERROR";
      const ocrRisk = s.ai_result && s.ai_result.ocr_guard ? s.ai_result.ocr_guard.risk_level : "none";
      const ocrBadge =
        ocrRisk === "high"
          ? `<span class="badge badge-red">Quá mờ</span>`
          : ocrRisk === "medium"
          ? `<span class="badge badge-amber">Nghi OCR</span>`
          : `<span class="badge badge-green">Rõ</span>`;
      return `
        <tr>
          <td><strong>${escapeHtml(s.id)}</strong></td>
          <td>${escapeHtml(s.student_name)}</td>
          <td>${escapeHtml(s.class_name)}</td>
          <td><span title="${escapeHtml(s.problem_title)}">${escapeHtml(s.problem_id)}</span></td>
          <td><strong>${s.ai_score != null ? `${s.ai_score}/${s.max_score}` : "—"}</strong></td>
          <td><span class="badge ${ERROR_BADGE_CLASS[ec] || "badge-slate"}">${escapeHtml(
        ERROR_LABELS[ec] || ec
      )}</span></td>
          <td>${ocrBadge}</td>
          <td>${s.teacher_score != null ? `<strong>${s.teacher_score}</strong>` : "—"}</td>
          <td>${
            s.approved
              ? `<span class="badge badge-green">✓ Đã duyệt</span>`
              : `<span class="badge badge-slate">Chờ duyệt</span>`
          }</td>
          <td><button class="btn btn-outline btn-sm" onclick="inspectSubmission('${escapeHtml(s.id)}')">Xem &amp; Duyệt</button></td>
        </tr>
      `;
    })
    .join("");
}

window.inspectSubmission = async function (sid) {
  const all = (await api("/api/submissions")).submissions || [];
  const sub = all.find((x) => x.id === sid);
  if (!sub) return;
  switchTab("grader");
  $("problemSelect").value = sub.problem_id;
  await onProblemChange();
  loadSubmissionIntoGrader(sub);
  if (!sub.ai_result) await runGrade(false);
};

$("batchProblemFilter").addEventListener("change", loadBatchSubmissions);
$("batchClassFilter").addEventListener("change", loadBatchSubmissions);
$("batchErrorFilter").addEventListener("change", loadBatchSubmissions);

$("btnBatchGradeAll").addEventListener("click", async () => {
  const btn = $("btnBatchGradeAll");
  btn.disabled = true;
  btn.textContent = "Đang chấm hàng loạt...";
  try {
    const res = await api("/api/submissions/batch-grade", {
      method: "POST",
      body: JSON.stringify({
        problem_id: $("batchProblemFilter").value || null,
        class_name: $("batchClassFilter").value || null,
        strategy: "verified_cot",
      }),
    });
    showToast(`Đã chấm xong ${res.graded_count} bài làm với Verified-CoT!`);
    await loadBatchSubmissions();
  } catch (err) {
    showToast(`Lỗi chấm hàng loạt: ${err.message}`);
  } finally {
    btn.disabled = false;
    btn.textContent = "⚡ Chấm lại cả lớp";
  }
});

/* Batch Import Modal */
$("btnOpenImportModal").addEventListener("click", () => $("importModal").classList.remove("hidden"));
$("btnCloseImportModal").addEventListener("click", () => $("importModal").classList.add("hidden"));
$("btnCancelImportModal").addEventListener("click", () => $("importModal").classList.add("hidden"));

$("btnFillSampleImport").addEventListener("click", () => {
  $("importFormat").value = "csv";
  $("importContentText").value =
    'problem_id,student_name,class_name,student_solution\n' +
    'P3,Nguyễn Tấn Phát,5A9,"Số bông hoa hồng là: 3 x 25 = 75 (bông)\nTổng số cái gai là: 75 x 8 = 600 (cái gai)\nĐáp số: 600 cái gai"\n' +
    'P3,Lê Bảo Trâm,5A9,"Số bông hoa hồng là: 3 x 25 = 75 (bông)\nTổng số cái gai là: 15 x 8 = 600 (cái gai)\nĐáp số: 600 cái gai"\n' +
    'P6,Trần Minh Quân,8A9,"Ta có: 2x + 6 = 20\nChuyển vế: 2x = 14\nChia hai vế cho 2: x = 7\nVậy x = 7."';
});

$("importFileInput").addEventListener("change", (e) => {
  const f = e.target.files[0];
  if (!f) return;
  if (f.name.endsWith(".json")) $("importFormat").value = "json";
  else $("importFormat").value = "csv";
  const r = new FileReader();
  r.onload = () => {
    $("importContentText").value = String(r.result || "");
  };
  r.readAsText(f);
});

$("btnRunImport").addEventListener("click", async () => {
  const content = $("importContentText").value.trim();
  if (!content) {
    showToast("Vui lòng nhập hoặc chọn file dữ liệu.");
    return;
  }
  try {
    const res = await api("/api/submissions/import", {
      method: "POST",
      body: JSON.stringify({ format: $("importFormat").value, content, auto_grade: true }),
    });
    $("importModal").classList.add("hidden");
    showToast(`Đã nhập & chấm tự động ${res.imported_count} bài làm (bỏ qua ${res.skipped_count})!`);
    $("batchClassFilter").innerHTML = `<option value="">Tất cả lớp</option>`;
    await loadBatchSubmissions();
  } catch (err) {
    showToast(`Lỗi import: ${err.message}`);
  }
});

/* ==================== TAB 4: EDA & CLASS ANALYTICS ==================== */
async function loadAnalyticsAndEda() {
  const [data, eda] = await Promise.all([api("/api/analytics"), api("/api/eda")]);
  const t = data.totals;

  $("analyticsKpiGrid").innerHTML = `
    <div class="kpi-card">
      <div class="kpi-label">Tổng số bài trong hệ thống</div>
      <div class="kpi-value">${t.total_submissions}</div>
      <div class="kpi-sub">Đã chấm AI: ${t.graded_count} bài</div>
    </div>
    <div class="kpi-card">
      <div class="kpi-label">Điểm trung bình toàn trường</div>
      <div class="kpi-value">${t.avg_score} <span style="font-size:14px;color:#64748b">/ 2.0</span></div>
      <div class="kpi-sub">Đạt điểm tối đa: ${t.perfect_rate}%</div>
    </div>
    <div class="kpi-card">
      <div class="kpi-label">Tốc độ Pipeline EDA (Map-Reduce)</div>
      <div class="kpi-value">${eda.pipeline.throughput_rec_per_sec}</div>
      <div class="kpi-sub">bản ghi/giây (${eda.pipeline.partitions} phân vùng)</div>
    </div>
    <div class="kpi-card">
      <div class="kpi-label">Tiến độ Giáo viên duyệt</div>
      <div class="kpi-value">${t.approved_count}/${t.total_submissions}</div>
      <div class="kpi-sub">Human-in-the-loop</div>
    </div>
  `;

  $("errorBarsChart").innerHTML = (data.error_distribution || [])
    .map(
      (e) => `
      <div class="bar-row">
        <div class="bar-label-row">
          <span><strong>${escapeHtml(e.label_vi)}</strong> <small style="color:#64748b">(${escapeHtml(e.code)})</small></span>
          <span><strong>${e.count} bài</strong> (${e.percent}%)</span>
        </div>
        <div class="bar-track">
          <div class="bar-fill fill-${escapeHtml(e.color)}" style="width: ${Math.max(e.percent, e.count ? 3 : 0)}%"></div>
        </div>
      </div>
    `
    )
    .join("");

  const maxBucket = Math.max(1, ...(data.score_buckets || []).map((b) => b.count));
  $("scoreBucketsChart").innerHTML = (data.score_buckets || [])
    .map(
      (b) => `
      <div class="bar-row">
        <div class="bar-label-row">
          <span>Mức điểm ${escapeHtml(b.range)}</span>
          <span><strong>${b.count} bài</strong></span>
        </div>
        <div class="bar-track">
          <div class="bar-fill fill-indigo" style="width: ${Math.round((100 * b.count) / maxBucket)}%"></div>
        </div>
      </div>
    `
    )
    .join("");

  $("classStatsBody").innerHTML = (data.by_class || [])
    .map(
      (c) => `
      <tr>
        <td><strong>${escapeHtml(c.class_name)}</strong></td>
        <td>${c.count}</td>
        <td><strong>${c.avg_score}</strong> / 2.0</td>
        <td>${c.perfect_count} bài</td>
      </tr>
    `
    )
    .join("");

  $("edaPipelineBadge").textContent = `${eda.pipeline.total_records} mẫu · ${eda.pipeline.num_features} đặc trưng · ${eda.pipeline.processing_time_ms}ms`;
  $("edaFeatureBody").innerHTML = (eda.feature_stats || [])
    .map((f) => {
      const rCls = f.corr_with_score >= 0.4 ? "badge-green" : f.corr_with_score <= -0.2 ? "badge-red" : "badge-slate";
      return `
        <tr>
          <td><code>${escapeHtml(f.feature)}</code></td>
          <td>${escapeHtml(f.label)}</td>
          <td>${f.mean}</td>
          <td>${f.std}</td>
          <td>${f.min} / ${f.max}</td>
          <td><span class="badge ${rCls}">${f.corr_with_score >= 0 ? "+" : ""}${f.corr_with_score.toFixed(4)}</span></td>
        </tr>
      `;
    })
    .join("");

  $("needsReviewBody").innerHTML = (data.needs_review || [])
    .map(
      (r) => `
      <tr>
        <td><strong>${escapeHtml(r.id)}</strong></td>
        <td>${escapeHtml(r.student_name)}</td>
        <td>${escapeHtml(r.class_name)}</td>
        <td>${escapeHtml(r.problem_id)}</td>
        <td><strong>${r.ai_score}</strong></td>
        <td><span class="badge ${ERROR_BADGE_CLASS[r.ai_error_type] || "badge-slate"}">${escapeHtml(r.error_label)}</span></td>
        <td><button class="btn btn-outline btn-sm" onclick="inspectSubmission('${escapeHtml(r.id)}')">Kiểm tra</button></td>
      </tr>
    `
    )
    .join("");
}

$("btnRefreshAnalytics").addEventListener("click", loadAnalyticsAndEda);

/* ==================== TAB 5: AI LAB (4 QUANTITATIVE EXPERIMENTS) ==================== */
$("btnRunExperiments").addEventListener("click", async () => {
  const btn = $("btnRunExperiments");
  btn.disabled = true;
  btn.textContent = "Đang chạy trọn bộ 4 thí nghiệm (120 mẫu)...";
  try {
    const report = await api("/api/experiments/run", { method: "POST", body: JSON.stringify({ use_external: false }) });
    state.lastExperimentsReport = report;
    renderAllExperiments(report);
    $("btnCopyMarkdown").disabled = false;
    showToast("Hoàn tất trọn bộ 4 thí nghiệm trên 120 mẫu!");
  } catch (err) {
    showToast(`Lỗi chạy thí nghiệm: ${err.message}`);
  } finally {
    btn.disabled = false;
    btn.textContent = "▶ Chạy trọn bộ 4 Thí nghiệm";
  }
});

function renderAllExperiments(rep) {
  $("benchmarkEmpty").classList.add("hidden");
  $("benchmarkResults").classList.remove("hidden");

  const main = rep.exp1_main_and_ablation;
  const summary = main.summary || [];

  $("benchQwkChart").innerHTML = summary
    .map((s) => {
      const pct = Math.max(0, Math.min(100, Math.round(s.metrics.qwk * 100)));
      const fill = s.id === "verified_cot" ? "fill-indigo" : s.group === "Ablation" ? "fill-amber" : "fill-slate";
      return `
        <div class="bar-row">
          <div class="bar-label-row"><span>${escapeHtml(s.name)}</span><strong>${s.metrics.qwk.toFixed(4)}</strong></div>
          <div class="bar-track"><div class="bar-fill ${fill}" style="width:${pct}%"></div></div>
        </div>`;
    })
    .join("");

  $("benchF1Chart").innerHTML = summary
    .map((s) => {
      const pct = Math.max(0, Math.min(100, Math.round(s.metrics.error_macro_f1)));
      const fill = s.id === "verified_cot" ? "fill-green" : s.group === "Ablation" ? "fill-orange" : "fill-slate";
      return `
        <div class="bar-row">
          <div class="bar-label-row"><span>${escapeHtml(s.name)}</span><strong>${s.metrics.error_macro_f1.toFixed(1)}%</strong></div>
          <div class="bar-track"><div class="bar-fill ${fill}" style="width:${pct}%"></div></div>
        </div>`;
    })
    .join("");

  $("benchmarkSummaryBody").innerHTML = summary
    .map((s) => {
      const m = s.metrics;
      return `
        <tr class="${s.id === "verified_cot" ? "highlight-row" : ""}">
          <td>${escapeHtml(s.name)}</td>
          <td><span class="badge ${s.id === "verified_cot" ? "badge-indigo" : "badge-slate"}">${escapeHtml(s.group)}</span></td>
          <td>${m.qwk.toFixed(4)}</td>
          <td>${m.pearson_r.toFixed(4)}</td>
          <td>${m.mae.toFixed(4)}</td>
          <td>${m.exact_acc.toFixed(1)}%</td>
          <td>${m.within_025_acc.toFixed(1)}%</td>
          <td>${m.error_macro_f1.toFixed(1)}%</td>
        </tr>`;
    })
    .join("");

  // Confusion matrix 6x6 heatmap
  const cm = rep.exp1_confusion_matrix;
  const maxCell = Math.max(1, ...cm.matrix.flat());
  const shortCodes = {
    CORRECT: "CORRECT",
    CALCULATOR_ERROR: "CALC_ERR",
    ONE_STEP_MISSING: "MISSING",
    SYMBOL_MAPPING_ERROR: "SYM_MAP",
    CORRECT_BY_CHANCE: "BY_CHANCE",
    SEMANTIC_ERROR: "SEMANTIC",
  };
  let cmHtml = `<table class="cm-table"><thead><tr><th>Thực tế \\ Dự đoán</th>`;
  cm.labels.forEach((l) => (cmHtml += `<th>${shortCodes[l] || l}</th>`));
  cmHtml += `</tr></thead><tbody>`;
  cm.matrix.forEach((row, i) => {
    cmHtml += `<tr><th>${shortCodes[cm.labels[i]] || cm.labels[i]}</th>`;
    row.forEach((val, j) => {
      const alpha = val > 0 ? Math.max(0.14, Math.min(0.85, val / maxCell)) : 0;
      const bg = val === 0 ? "#fff" : i === j ? `rgba(16,185,129,${alpha})` : `rgba(239,68,68,${alpha})`;
      const cls = val === 0 ? "" : i === j ? "cm-diag" : "cm-off";
      cmHtml += `<td style="background:${bg}" class="${cls}">${val}</td>`;
    });
    cmHtml += `</tr>`;
  });
  cmHtml += `</tbody></table>`;
  $("confusionMatrixWrap").innerHTML = cmHtml;

  // Exp 2: OCR Robustness
  $("ocrRobustnessBody").innerHTML = (rep.exp2_ocr_robustness.curves || [])
    .map(
      (r) => `
      <tr>
        <td><strong>${r.noise_pct}%</strong></td>
        <td>${r.perturbed_samples} / 120</td>
        <td>${r.direct_qwk.toFixed(4)}</td>
        <td>${r.vanilla_cot_qwk.toFixed(4)}</td>
        <td><strong>${r.verified_cot_qwk.toFixed(4)}</strong></td>
        <td>${r.verified_cot_mae.toFixed(4)}</td>
        <td><span class="badge badge-green">${r.ocr_guard_recall_pct}%</span></td>
      </tr>`
    )
    .join("");

  // Exp 3: Difficulty Stratification
  $("diffStratBody").innerHTML = (rep.exp3_difficulty_stratification.tiers || [])
    .map(
      (t) => `
      <tr>
        <td><strong>${escapeHtml(t.label)}</strong></td>
        <td>${t.n_samples}</td>
        <td>${t.direct.qwk.toFixed(4)}</td>
        <td>${t.vanilla_cot.qwk.toFixed(4)}</td>
        <td><strong>${t.verified_cot.qwk.toFixed(4)}</strong></td>
        <td><strong>${t.verified_cot.exact_acc.toFixed(1)}%</strong></td>
        <td><span class="badge badge-indigo">${t.verified_cot.error_macro_f1.toFixed(1)}%</span></td>
      </tr>`
    )
    .join("");

  // Exp 4: System Performance
  $("perfBenchBody").innerHTML = (rep.exp4_system_performance.benchmarks || [])
    .map(
      (b) => `
      <tr class="${b.strategy === "verified_cot" ? "highlight-row" : ""}">
        <td>${escapeHtml(b.label)}</td>
        <td>${b.total_ms} ms</td>
        <td>${b.avg_ms} ms</td>
        <td>${b.p50_ms} ms</td>
        <td>${b.p95_ms} ms</td>
        <td>${b.p99_ms} ms</td>
        <td><strong>${b.throughput_per_sec} bài/giây</strong></td>
      </tr>`
    )
    .join("");

  $("benchmarkCasesBody").innerHTML = (main.cases || [])
    .map((c) => {
      const d = c.predictions.direct || {};
      const v = c.predictions.vanilla_cot || {};
      const vc = c.predictions.verified_cot || {};
      return `
        <tr>
          <td><strong>${escapeHtml(c.id)}</strong></td>
          <td>${escapeHtml(c.problem_id)}</td>
          <td><strong>${c.ground_truth_score}đ</strong> <small>(${escapeHtml(c.ground_truth_error)})</small></td>
          <td>${d.score}đ <small>(${d.diff >= 0 ? "+" : ""}${d.diff})</small></td>
          <td>${v.score}đ <small>(${v.diff >= 0 ? "+" : ""}${v.diff})</small></td>
          <td><strong>${vc.score}đ</strong> <small>(${vc.diff >= 0 ? "+" : ""}${vc.diff})</small></td>
          <td><small>${escapeHtml(c.note)}</small></td>
        </tr>`;
    })
    .join("");

  $("benchmarkMarkdownPre").textContent = main.markdown_report || "";
}

$("btnCopyMarkdown").addEventListener("click", async () => {
  if (!state.lastExperimentsReport) return;
  try {
    await navigator.clipboard.writeText(state.lastExperimentsReport.exp1_main_and_ablation.markdown_report);
    showToast("Đã copy Bảng Markdown!");
  } catch {
    showToast("Hãy copy từ khung mã Markdown bên dưới.");
  }
});

/* ==================== NEW PROBLEM MODAL ==================== */
$("btnOpenNewProblem").addEventListener("click", () => {
  state.suggestedRubric = null;
  $("npRubricPreview").innerHTML = "";
  $("newProblemModal").classList.remove("hidden");
});
$("btnCloseModal").addEventListener("click", () => $("newProblemModal").classList.add("hidden"));
$("btnCancelModal").addEventListener("click", () => $("newProblemModal").classList.add("hidden"));

$("btnSuggestRubric").addEventListener("click", async () => {
  const refSol = $("npRefSolution").value.trim();
  if (!refSol) {
    showToast("Hãy nhập lời giải chuẩn để gợi ý biểu điểm.");
    return;
  }
  const res = await api("/api/rubric/suggest", {
    method: "POST",
    body: JSON.stringify({
      problem_text: $("npProblemText").value.trim(),
      reference_solution: refSol,
      max_score: parseFloat($("npMaxScore").value) || 2.0,
    }),
  });
  state.suggestedRubric = res.rubric;
  $("npRubricPreview").innerHTML =
    `<strong>Biểu điểm gợi ý tự động (${res.rubric.length} bước):</strong><ul class="rubric-preview-list">` +
    res.rubric.map((r) => `<li><strong>[${r.id} - ${r.points}đ]</strong> ${escapeHtml(r.title)}</li>`).join("") +
    `</ul>`;
  showToast("Đã phân rã biểu điểm tự động!");
});

$("btnCreateProblem").addEventListener("click", async () => {
  const title = $("npTitle").value.trim();
  const problemText = $("npProblemText").value.trim();
  if (!title || !problemText) {
    showToast("Vui lòng nhập Tên đề bài và Nội dung đề toán.");
    return;
  }
  const res = await api("/api/problems", {
    method: "POST",
    body: JSON.stringify({
      title,
      grade: $("npGrade").value.trim() || "Lớp 5–8",
      problem_text: problemText,
      reference_solution: $("npRefSolution").value.trim(),
      expected_answer: $("npExpectedAnswer").value === "" ? null : parseFloat($("npExpectedAnswer").value),
      max_score: parseFloat($("npMaxScore").value) || 2.0,
      rubric: state.suggestedRubric,
    }),
  });
  $("newProblemModal").classList.add("hidden");
  await loadProblems(res.problem.id);
  showToast(`Đã tạo đề mới [${res.problem.id}]!`);
});

/* ==================== TAB 6: SETTINGS ==================== */
function updateSidebarEngine(cfg) {
  const pill = $("sidebarEngineStatus");
  if (!cfg || cfg.provider === "builtin") {
    pill.innerHTML = `<span class="dot dot-green"></span><span>Offline Symbolic Engine</span>`;
  } else {
    pill.innerHTML = `<span class="dot dot-blue"></span><span>${escapeHtml(cfg.provider)}: ${escapeHtml(cfg.model)}</span>`;
  }
}

function toggleConfigFields() {
  const p = $("cfgProvider").value;
  $("cfgBaseUrlGroup").classList.toggle("hidden", p === "builtin" || p === "gemini");
  $("cfgApiKeyGroup").classList.toggle("hidden", p === "builtin" || p === "ollama");
  if (p === "ollama" && !$("cfgBaseUrl").value) $("cfgBaseUrl").value = "http://localhost:11434";
  if (p === "openai_compat" && !$("cfgBaseUrl").value) $("cfgBaseUrl").value = "https://api.openai.com/v1";
  if (p === "ollama" && (!$("cfgModel").value || $("cfgModel").value === "verified-symbolic-v1")) $("cfgModel").value = "qwen2.5:7b";
  if (p === "gemini" && (!$("cfgModel").value || $("cfgModel").value === "verified-symbolic-v1")) $("cfgModel").value = "gemini-2.0-flash";
  if (p === "openai_compat" && (!$("cfgModel").value || $("cfgModel").value === "verified-symbolic-v1")) $("cfgModel").value = "gpt-4o-mini";
  if (p === "builtin") $("cfgModel").value = "verified-symbolic-v1";
}
$("cfgProvider").addEventListener("change", toggleConfigFields);

async function loadSettings() {
  const cfgRes = await api("/api/config");
  state.config = cfgRes.config;
  $("cfgProvider").value = state.config.provider;
  $("cfgModel").value = state.config.model;
  $("cfgBaseUrl").value = state.config.base_url || "";
  $("cfgApiKey").value = state.config.api_key || "";
  toggleConfigFields();
  updateSidebarEngine(state.config);
}

$("btnSaveConfig").addEventListener("click", async () => {
  const res = await api("/api/config", {
    method: "POST",
    body: JSON.stringify({
      provider: $("cfgProvider").value,
      model: $("cfgModel").value.trim(),
      base_url: $("cfgBaseUrl").value.trim(),
      api_key: $("cfgApiKey").value.trim(),
    }),
  });
  state.config = res.config;
  updateSidebarEngine(state.config);
  showToast("Đã lưu cấu hình LLM!");
});

$("btnTestConfig").addEventListener("click", async () => {
  const box = $("configTestResult");
  box.classList.remove("hidden", "notice-ok", "notice-err");
  box.textContent = "Đang kiểm tra kết nối...";
  await api("/api/config", {
    method: "POST",
    body: JSON.stringify({
      provider: $("cfgProvider").value,
      model: $("cfgModel").value.trim(),
      base_url: $("cfgBaseUrl").value.trim(),
      api_key: $("cfgApiKey").value.trim(),
    }),
  });
  const res = await api("/api/config/test", { method: "POST", body: "{}" });
  box.classList.add(res.ok ? "notice-ok" : "notice-err");
  box.textContent = res.message;
});

/* ==================== INIT ==================== */
(async function init() {
  try {
    const health = await api("/api/health");
    updateSidebarEngine(health.llm);
    await loadProblems();
  } catch (err) {
    showToast(`Không kết nối được backend: ${err.message}`);
  }
})();
