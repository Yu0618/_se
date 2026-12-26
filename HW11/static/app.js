const state = {
  currentDate: todayISO(),
  presets: [],
};

const els = {
  dateInput: document.getElementById("dateInput"),
  prevDayBtn: document.getElementById("prevDayBtn"),
  nextDayBtn: document.getElementById("nextDayBtn"),
  todayBtn: document.getElementById("todayBtn"),
  dayTotal: document.getElementById("dayTotal"),
  dayTargetHint: document.getElementById("dayTargetHint"),
  monthSpent: document.getElementById("monthSpent"),
  budgetBar: document.getElementById("budgetBar"),
  monthBudgetHint: document.getElementById("monthBudgetHint"),
  monthDeliveryFees: document.getElementById("monthDeliveryFees"),
  deliveryRatioHint: document.getElementById("deliveryRatioHint"),
  presetList: document.getElementById("presetList"),
  togglePresetFormBtn: document.getElementById("togglePresetFormBtn"),
  presetForm: document.getElementById("presetForm"),
  expenseForm: document.getElementById("expenseForm"),
  expenseIsDelivery: document.getElementById("expenseIsDelivery"),
  expenseDeliveryFee: document.getElementById("expenseDeliveryFee"),
  dayCount: document.getElementById("dayCount"),
  expenseTableBody: document.getElementById("expenseTableBody"),
  budgetForm: document.getElementById("budgetForm"),
  topVendorsList: document.getElementById("topVendorsList"),
  toast: document.getElementById("toast"),
};

function todayISO() {
  const now = new Date();
  const offset = now.getTimezoneOffset() * 60000;
  return new Date(now.getTime() - offset).toISOString().slice(0, 10);
}

function shiftDate(isoDate, deltaDays) {
  const [y, m, d] = isoDate.split("-").map(Number);
  const dt = new Date(Date.UTC(y, m - 1, d + deltaDays));
  return dt.toISOString().slice(0, 10);
}

function formatMoney(n) {
  return `$${Number(n || 0).toLocaleString("zh-TW")}`;
}

function showToast(msg, isError = false) {
  els.toast.textContent = msg;
  els.toast.style.borderColor = isError ? "#f85149" : "#2f81f7";
  els.toast.classList.remove("hidden");
  clearTimeout(showToast._timer);
  showToast._timer = setTimeout(() => els.toast.classList.add("hidden"), 2400);
}

async function apiFetch(url, options = {}) {
  const res = await fetch(url, {
    headers: { "Content-Type": "application/json" },
    ...options,
  });
  const data = await res.json();
  if (!res.ok) {
    throw new Error(data.error || `請求失敗 (${res.status})`);
  }
  return data;
}

async function loadPresets() {
  const data = await apiFetch("/api/presets");
  state.presets = data.presets || [];
  renderPresets();
}

function renderPresets() {
  els.presetList.innerHTML = "";
  for (const preset of state.presets) {
    const btn = document.createElement("button");
    btn.type = "button";
    btn.className = "preset-btn";
    const badge = preset.is_delivery ? "外送" : preset.category;
    btn.innerHTML = `
      <strong>${escapeHtml(preset.name)}</strong>
      <span class="preset-meta">${escapeHtml(preset.vendor || badge)} · ${formatMoney(preset.default_price)}</span>
    `;
    btn.addEventListener("click", () => quickAddPreset(preset));
    els.presetList.appendChild(btn);
  }
}

async function quickAddPreset(preset) {
  try {
    await apiFetch("/api/expenses", {
      method: "POST",
      body: JSON.stringify({
        date: state.currentDate,
        item_name: preset.name,
        vendor: preset.vendor,
        category: preset.category,
        amount: preset.default_price,
        is_delivery: preset.is_delivery,
        delivery_fee: preset.is_delivery ? 35 : 0,
      }),
    });
    showToast(`已新增「${preset.name}」`);
    await refreshDashboard();
  } catch (err) {
    showToast(err.message, true);
  }
}

async function loadDay() {
  const data = await apiFetch(`/api/day?date=${encodeURIComponent(state.currentDate)}`);
  els.dayTotal.textContent = formatMoney(data.total);

  const budget = data.budget;
  if (budget) {
    els.dayTargetHint.textContent = `每日目標：${formatMoney(budget.daily_target)}`;
    els.budgetForm.elements.monthly_limit.value = budget.monthly_limit;
    els.budgetForm.elements.daily_target.value = budget.daily_target;
  } else {
    els.dayTargetHint.textContent = "每日目標：未設定";
  }

  const summary = data.month_summary || {};
  const spent = summary.spent || 0;
  els.monthSpent.textContent = formatMoney(spent);

  if (budget && budget.monthly_limit > 0) {
    const pct = Math.min(100, Math.round((spent / budget.monthly_limit) * 100));
    els.budgetBar.style.width = `${pct}%`;
    els.budgetBar.className = "progress-fill";
    if (pct >= 100) els.budgetBar.classList.add("over");
    else if (pct >= 80) els.budgetBar.classList.add("warn");

    const remaining = budget.monthly_limit - spent;
    els.monthBudgetHint.textContent = `剩餘預算：${formatMoney(remaining)}（已用 ${pct}%）`;
  } else {
    els.budgetBar.style.width = "0%";
    els.monthBudgetHint.textContent = "剩餘預算：未設定";
  }

  renderExpenses(data.items || []);
}

function renderExpenses(items) {
  els.dayCount.textContent = `${items.length} 筆`;
  els.expenseTableBody.innerHTML = "";

  if (items.length === 0) {
    els.expenseTableBody.innerHTML =
      '<tr><td colspan="7" style="color:#8b949e;text-align:center;">這天還沒有消費紀錄</td></tr>';
    return;
  }

  for (const item of items) {
    const tr = document.createElement("tr");
    tr.innerHTML = `
      <td>${escapeHtml(item.item_name)}</td>
      <td>${escapeHtml(item.vendor || "—")}</td>
      <td>${escapeHtml(item.category)}</td>
      <td>${item.is_delivery ? "外送" : "內用/自取"}</td>
      <td class="num">${formatMoney(item.delivery_fee)}</td>
      <td class="num"><strong>${formatMoney(item.amount)}</strong></td>
      <td><button type="button" class="btn btn-danger" data-id="${item.id}">刪除</button></td>
    `;
    tr.querySelector("button").addEventListener("click", () => deleteExpense(item.id));
    els.expenseTableBody.appendChild(tr);
  }
}

async function deleteExpense(id) {
  try {
    await apiFetch(`/api/expenses/${id}`, { method: "DELETE" });
    showToast("已刪除消費紀錄");
    await refreshDashboard();
  } catch (err) {
    showToast(err.message, true);
  }
}

async function loadStats() {
  const month = state.currentDate.slice(0, 7);
  const stats = await apiFetch(`/api/stats?month=${encodeURIComponent(month)}`);
  els.monthDeliveryFees.textContent = formatMoney(stats.total_delivery_fees);
  const ratioPct = Math.round((stats.delivery_ratio || 0) * 100);
  els.deliveryRatioHint.textContent = `外送佔比：${ratioPct}%`;

  els.topVendorsList.innerHTML = "";
  const vendors = stats.top_vendors || [];
  if (vendors.length === 0) {
    els.topVendorsList.innerHTML = '<li class="vendor-item">尚無消費資料</li>';
    return;
  }

  vendors.forEach((v, idx) => {
    const li = document.createElement("li");
    li.className = "vendor-item";
    li.innerHTML = `
      <span>#${idx + 1} ${escapeHtml(v.label)} <small style="color:#8b949e;">(${v.order_count} 次)</small></span>
      <strong>${formatMoney(v.total_amount)}</strong>
    `;
    els.topVendorsList.appendChild(li);
  });
}

async function refreshDashboard() {
  els.dateInput.value = state.currentDate;
  await Promise.all([loadDay(), loadStats()]);
}

function escapeHtml(text) {
  return String(text)
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;");
}

// 事件綁定
els.prevDayBtn.addEventListener("click", () => {
  state.currentDate = shiftDate(state.currentDate, -1);
  refreshDashboard();
});

els.nextDayBtn.addEventListener("click", () => {
  state.currentDate = shiftDate(state.currentDate, 1);
  refreshDashboard();
});

els.todayBtn.addEventListener("click", () => {
  state.currentDate = todayISO();
  refreshDashboard();
});

els.dateInput.addEventListener("change", (e) => {
  if (e.target.value) {
    state.currentDate = e.target.value;
    refreshDashboard();
  }
});

els.expenseIsDelivery.addEventListener("change", (e) => {
  els.expenseDeliveryFee.disabled = !e.target.checked;
  if (!e.target.checked) els.expenseDeliveryFee.value = 0;
});

els.expenseForm.addEventListener("submit", async (e) => {
  e.preventDefault();
  const fd = new FormData(e.target);
  const isDelivery = fd.get("is_delivery") === "on";
  try {
    await apiFetch("/api/expenses", {
      method: "POST",
      body: JSON.stringify({
        date: state.currentDate,
        item_name: fd.get("item_name"),
        vendor: fd.get("vendor"),
        category: fd.get("category"),
        amount: Number(fd.get("amount")),
        is_delivery: isDelivery ? 1 : 0,
        delivery_fee: isDelivery ? Number(fd.get("delivery_fee") || 0) : 0,
      }),
    });
    e.target.reset();
    els.expenseDeliveryFee.disabled = true;
    showToast("已新增消費紀錄");
    await refreshDashboard();
  } catch (err) {
    showToast(err.message, true);
  }
});

els.togglePresetFormBtn.addEventListener("click", () => {
  els.presetForm.classList.toggle("hidden");
});

els.presetForm.addEventListener("submit", async (e) => {
  e.preventDefault();
  const fd = new FormData(e.target);
  try {
    await apiFetch("/api/presets", {
      method: "POST",
      body: JSON.stringify({
        name: fd.get("name"),
        vendor: fd.get("vendor"),
        category: fd.get("category"),
        default_price: Number(fd.get("default_price")),
        is_delivery: fd.get("is_delivery") === "on" ? 1 : 0,
      }),
    });
    e.target.reset();
    els.presetForm.classList.add("hidden");
    showToast("已新增一鍵預設");
    await loadPresets();
  } catch (err) {
    showToast(err.message, true);
  }
});

els.budgetForm.addEventListener("submit", async (e) => {
  e.preventDefault();
  const fd = new FormData(e.target);
  const month = state.currentDate.slice(0, 7);
  try {
    await apiFetch("/api/budgets", {
      method: "POST",
      body: JSON.stringify({
        month,
        monthly_limit: Number(fd.get("monthly_limit")),
        daily_target: Number(fd.get("daily_target")),
      }),
    });
    showToast(`已更新 ${month} 預算`);
    await refreshDashboard();
  } catch (err) {
    showToast(err.message, true);
  }
});

// 初始化
(async () => {
  try {
    await Promise.all([loadPresets(), refreshDashboard()]);
  } catch (err) {
    showToast(err.message, true);
  }
})();
