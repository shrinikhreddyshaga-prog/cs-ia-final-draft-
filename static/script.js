// ==========================================================================
// Personal Expense Tracker - Frontend Logic
// ==========================================================================

let categoryChart = null;
let timeChart = null;

// ---------- Helpers ----------

function todayStr() {
    return new Date().toISOString().split("T")[0];
}

async function apiCall(url, method = "GET", body = null) {
    const options = { method, headers: { "Content-Type": "application/json" } };
    if (body) options.body = JSON.stringify(body);
    const res = await fetch(url, options);
    const data = await res.json().catch(() => ({}));
    if (!res.ok) {
        throw new Error(data.error || "Something went wrong.");
    }
    return data;
}

function formatMoney(n) {
    return "$" + Number(n).toFixed(2);
}

// ---------- Category dropdown ----------

function refreshCategoryOptions() {
    const type = document.getElementById("txType").value;
    const select = document.getElementById("txCategory");
    const list = type === "income" ? INCOME_CATEGORIES : EXPENSE_CATEGORIES;
    select.innerHTML = list.map(c => `<option value="${c}">${c}</option>`).join("");
}

function populateFilterCategories() {
    const select = document.getElementById("filterCategory");
    const all = [...new Set([...EXPENSE_CATEGORIES, ...INCOME_CATEGORIES])];
    select.innerHTML = '<option value="">All Categories</option>' +
        all.map(c => `<option value="${c}">${c}</option>`).join("");
}

// ---------- Add Transaction ----------

document.getElementById("addForm").addEventListener("submit", async (e) => {
    e.preventDefault();
    const errorEl = document.getElementById("addError");
    errorEl.textContent = "";

    const payload = {
        type: document.getElementById("txType").value,
        category: document.getElementById("txCategory").value,
        amount: document.getElementById("txAmount").value,
        date: document.getElementById("txDate").value,
        description: document.getElementById("txDescription").value,
    };

    try {
        await apiCall("/api/transactions", "POST", payload);
        document.getElementById("addForm").reset();
        document.getElementById("txDate").value = todayStr();
        refreshCategoryOptions();
        await refreshAll();
    } catch (err) {
        errorEl.textContent = err.message;
    }
});

// ---------- Transactions Table ----------

async function loadTransactions() {
    const params = new URLSearchParams();
    const type = document.getElementById("filterType").value;
    const category = document.getElementById("filterCategory").value;
    const start = document.getElementById("filterStart").value;
    const end = document.getElementById("filterEnd").value;
    const search = document.getElementById("filterSearch").value;

    if (type) params.append("type", type);
    if (category) params.append("category", category);
    if (start) params.append("start_date", start);
    if (end) params.append("end_date", end);
    if (search) params.append("search", search);

    const rows = await apiCall("/api/transactions?" + params.toString());
    const tbody = document.getElementById("txTableBody");

    if (rows.length === 0) {
        tbody.innerHTML = '<tr><td colspan="6" class="muted">No transactions found.</td></tr>';
        return;
    }

    tbody.innerHTML = rows.map(r => `
        <tr>
            <td>${r.date}</td>
            <td class="${r.type === 'income' ? 'income-badge' : 'expense-badge'}">${r.type}</td>
            <td>${r.category}</td>
            <td>${formatMoney(r.amount)}</td>
            <td>${r.description ? r.description : ""}</td>
            <td>
                <button class="edit-btn" onclick='openEditModal(${JSON.stringify(r)})'>Edit</button>
                <button class="delete-btn" onclick="deleteTransaction(${r.id})">Delete</button>
            </td>
        </tr>
    `).join("");
}

function clearFilters() {
    document.getElementById("filterType").value = "";
    document.getElementById("filterCategory").value = "";
    document.getElementById("filterStart").value = "";
    document.getElementById("filterEnd").value = "";
    document.getElementById("filterSearch").value = "";
    loadTransactions();
}

async function deleteTransaction(id) {
    if (!confirm("Delete this transaction?")) return;
    await apiCall(`/api/transactions/${id}`, "DELETE");
    await refreshAll();
}

// ---------- Edit Modal ----------

function openEditModal(tx) {
    document.getElementById("editId").value = tx.id;
    document.getElementById("editType").value = tx.type;
    document.getElementById("editCategory").value = tx.category;
    document.getElementById("editAmount").value = tx.amount;
    document.getElementById("editDate").value = tx.date;
    document.getElementById("editDescription").value = tx.description || "";
    document.getElementById("editError").textContent = "";
    document.getElementById("editModal").classList.remove("hidden");
}

function closeEditModal() {
    document.getElementById("editModal").classList.add("hidden");
}

document.getElementById("editForm").addEventListener("submit", async (e) => {
    e.preventDefault();
    const errorEl = document.getElementById("editError");
    errorEl.textContent = "";

    const id = document.getElementById("editId").value;
    const payload = {
        type: document.getElementById("editType").value,
        category: document.getElementById("editCategory").value,
        amount: document.getElementById("editAmount").value,
        date: document.getElementById("editDate").value,
        description: document.getElementById("editDescription").value,
    };

    try {
        await apiCall(`/api/transactions/${id}`, "PUT", payload);
        closeEditModal();
        await refreshAll();
    } catch (err) {
        errorEl.textContent = err.message;
    }
});

// ---------- Summary ----------

async function loadSummary() {
    const year = document.getElementById("summaryYear").value;
    const month = document.getElementById("summaryMonth").value;
    const data = await apiCall(`/api/summary?year=${year}&month=${month}`);

    document.getElementById("sumIncome").textContent = formatMoney(data.income);
    document.getElementById("sumExpense").textContent = formatMoney(data.expense);
    document.getElementById("sumBalance").textContent = formatMoney(data.balance);
    document.getElementById("sumSavingsRate").textContent = data.savings_rate + "%";

    const catList = document.getElementById("categorySpendingList");
    const entries = Object.entries(data.category_spending);
    if (entries.length === 0) {
        catList.innerHTML = '<p class="muted">No spending recorded this month.</p>';
    } else {
        catList.innerHTML = "<h3 style='font-size:14px;margin-bottom:8px;'>Spending by Category</h3>" +
            entries.map(([cat, amt]) => `<div class="suggest-item"><span>${cat}</span><span>${formatMoney(amt)}</span></div>`).join("");
    }
}

// ---------- Abnormal Spending ----------

async function loadAbnormal() {
    const alerts = await apiCall("/api/abnormal");
    const el = document.getElementById("abnormalList");
    if (alerts.length === 0) {
        el.innerHTML = '<p class="muted">No abnormal spending detected.</p>';
        return;
    }
    el.innerHTML = alerts.map(a => `
        <div class="alert-item">
            <strong>${a.category}</strong>: spent ${formatMoney(a.current_spending)} this month,
            vs. average ${formatMoney(a.historical_average)}
            (${a.percent_over}% above normal).
        </div>
    `).join("");
}

// ---------- Prediction ----------

async function loadPrediction() {
    const data = await apiCall("/api/predict");
    const el = document.getElementById("predictBox");
    el.innerHTML = `
        <div class="summary-grid" style="grid-template-columns: repeat(3, 1fr);">
            <div class="stat"><span>${formatMoney(data.spent_so_far)}</span><label>Spent So Far</label></div>
            <div class="stat"><span>${data.days_elapsed}/${data.days_in_month}</span><label>Days Elapsed</label></div>
            <div class="stat"><span>${formatMoney(data.predicted_month_total)}</span><label>Predicted Month Total</label></div>
        </div>
    `;
}

// ---------- Suggested Budgets ----------

async function loadSuggestions() {
    const data = await apiCall("/api/suggest");
    document.getElementById("savingsGoalInput").value = data.savings_goal || 0;

    const el = document.getElementById("suggestList");
    if (data.suggestions.length === 0) {
        el.innerHTML = '<p class="muted">Add a few months of transactions to get suggestions.</p>';
        return;
    }
    el.innerHTML = `<p class="muted">Based on average income of ${formatMoney(data.average_income)}/month.</p>` +
        data.suggestions.map(s => `
            <div class="suggest-item">
                <span>${s.category} (avg ${formatMoney(s.recent_average)})</span>
                <span><strong>${formatMoney(s.suggested_budget)}</strong></span>
            </div>
        `).join("");
}

async function saveSavingsGoal() {
    const goal = document.getElementById("savingsGoalInput").value;
    try {
        await apiCall("/api/savings-goal", "POST", { savings_goal: goal });
        await loadSuggestions();
    } catch (err) {
        alert(err.message);
    }
}

// ---------- What-If Simulator ----------

document.getElementById("whatifForm").addEventListener("submit", async (e) => {
    e.preventDefault();
    const errorEl = document.getElementById("whatifError");
    errorEl.textContent = "";

    const payload = {
        category: document.getElementById("whatifCategory").value,
        amount: document.getElementById("whatifAmount").value,
    };

    try {
        const data = await apiCall("/api/whatif", "POST", payload);
        const el = document.getElementById("whatifResult");
        el.innerHTML = `
            <div class="summary-grid" style="grid-template-columns: repeat(2, 1fr);">
                <div class="stat"><span>${formatMoney(data.current_balance)} → ${formatMoney(data.projected_balance)}</span><label>Balance</label></div>
                <div class="stat"><span>${data.current_savings_rate}% → ${data.projected_savings_rate}%</span><label>Savings Rate</label></div>
            </div>
            <p class="${data.would_meet_savings_goal ? '' : 'error'}" style="margin-top:10px;">
                ${data.would_meet_savings_goal ? "✓ You'd still be on track to meet your savings goal." : "⚠ This would put you below your savings goal."}
            </p>
        `;
    } catch (err) {
        errorEl.textContent = err.message;
    }
});

// ---------- Reports / Charts ----------

async function loadReport() {
    const start = document.getElementById("reportStart").value;
    const end = document.getElementById("reportEnd").value;
    if (!start || !end) {
        alert("Please choose both a start and end date.");
        return;
    }

    const data = await apiCall(`/api/report?start_date=${start}&end_date=${end}`);

    const catLabels = Object.keys(data.by_category);
    const catValues = Object.values(data.by_category);

    if (categoryChart) categoryChart.destroy();
    categoryChart = new Chart(document.getElementById("categoryChart"), {
        type: "pie",
        data: {
            labels: catLabels,
            datasets: [{ data: catValues, backgroundColor: chartColors(catLabels.length) }],
        },
        options: { plugins: { title: { display: true, text: "Spending by Category" } } },
    });

    const dateLabels = Object.keys(data.by_date);
    const dateValues = Object.values(data.by_date);

    if (timeChart) timeChart.destroy();
    timeChart = new Chart(document.getElementById("timeChart"), {
        type: "line",
        data: {
            labels: dateLabels,
            datasets: [{ label: "Spending", data: dateValues, borderColor: "#2f6fed", fill: false }],
        },
        options: { plugins: { title: { display: true, text: "Spending Over Time" } } },
    });
}

function chartColors(n) {
    const palette = ["#2f6fed", "#e69500", "#1a9c53", "#c0392b", "#8e44ad", "#16a085", "#d35400", "#7f8c8d", "#2980b9"];
    const result = [];
    for (let i = 0; i < n; i++) result.push(palette[i % palette.length]);
    return result;
}

// ---------- Init ----------

async function refreshAll() {
    await Promise.all([
        loadTransactions(),
        loadSummary(),
        loadAbnormal(),
        loadPrediction(),
        loadSuggestions(),
    ]);
}

window.addEventListener("DOMContentLoaded", () => {
    const now = new Date();
    document.getElementById("summaryYear").value = now.getFullYear();
    document.getElementById("summaryMonth").value = now.getMonth() + 1;
    document.getElementById("txDate").value = todayStr();

    const monthStart = new Date(now.getFullYear(), now.getMonth(), 1).toISOString().split("T")[0];
    document.getElementById("reportStart").value = monthStart;
    document.getElementById("reportEnd").value = todayStr();

    refreshCategoryOptions();
    populateFilterCategories();
    refreshAll();
});
