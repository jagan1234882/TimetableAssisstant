// ============================================================================
// Periodly — Timetable Assistant frontend
// ============================================================================
const API = "/api";
let CURRENT_USER = null;
let SELECTED_ROLE = "student";

// ---------------------------------------------------------------------------
// Utilities
// ---------------------------------------------------------------------------
async function api(path, opts = {}) {
  const res = await fetch(API + path, {
    headers: { "Content-Type": "application/json" },
    credentials: "same-origin",
    ...opts,
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(data.error || "Request failed");
  return data;
}

function toast(msg) {
  let t = document.querySelector(".toast");
  if (!t) {
    t = document.createElement("div");
    t.className = "toast";
    document.body.appendChild(t);
  }
  t.textContent = msg;
  t.classList.add("show");
  setTimeout(() => t.classList.remove("show"), 2400);
}

function initials(name) {
  if (!name) return "?";
  return name.split(" ").map(w => w[0]).join("").slice(0, 2).toUpperCase();
}

// ---------------------------------------------------------------------------
// LOGIN
// ---------------------------------------------------------------------------
document.querySelectorAll(".role-btn").forEach(btn => {
  btn.addEventListener("click", () => {
    document.querySelectorAll(".role-btn").forEach(b => b.classList.remove("active"));
    btn.classList.add("active");
    SELECTED_ROLE = btn.dataset.role;
  });
});

document.getElementById("login-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const email = document.getElementById("login-email").value.trim();
  const password = document.getElementById("login-password").value;
  const errorEl = document.getElementById("login-error");
  errorEl.textContent = "";
  try {
    const data = await api("/login", {
      method: "POST",
      body: JSON.stringify({ email, password, role: SELECTED_ROLE }),
    });
    CURRENT_USER = data.user;
    enterApp();
  } catch (err) {
    errorEl.textContent = err.message;
  }
});

document.getElementById("logout-btn").addEventListener("click", async () => {
  await api("/logout", { method: "POST" });
  CURRENT_USER = null;
  document.getElementById("app-screen").classList.add("hidden");
  document.getElementById("login-screen").classList.remove("hidden");
  document.getElementById("login-form").reset();
});

function enterApp() {
  document.getElementById("login-screen").classList.add("hidden");
  document.getElementById("app-screen").classList.remove("hidden");
  document.getElementById("user-name").textContent = CURRENT_USER.name;
  document.getElementById("user-role").textContent = CURRENT_USER.role;
  document.getElementById("user-avatar").textContent = initials(CURRENT_USER.name);
  buildNav();
  startClock();
}

// ---------------------------------------------------------------------------
// NAVIGATION (role based)
// ---------------------------------------------------------------------------
const NAV_BY_ROLE = {
  student: [
    { id: "today", label: "📅 Today's Classes" },
    { id: "week", label: "🗓️ Weekly Timetable" },
    { id: "next", label: "⏭️ Next Class" },
    { id: "search", label: "🔍 Search" },
    { id: "free", label: "🟢 Free Period Finder" },
  ],
  faculty: [
    { id: "today", label: "📅 Today's Schedule" },
    { id: "week", label: "🗓️ Weekly Schedule" },
    { id: "next", label: "⏭️ Next Class" },
    { id: "search", label: "🔍 Search My Classes" },
    { id: "free", label: "🟢 Free Period Finder" },
  ],
  admin: [
    { id: "today", label: "📅 Today (All)" },
    { id: "week", label: "🗓️ Weekly (All)" },
    { id: "search", label: "🔍 Search" },
    { id: "free", label: "🟢 Free Period Finder" },
    { id: "manage-timetable", label: "🛠️ Manage Timetable", section: "Admin" },
    { id: "manage-faculty", label: "👤 Manage Faculty" },
    { id: "manage-classroom", label: "🏫 Manage Classrooms" },
    { id: "manage-department", label: "🏢 Manage Departments" },
    { id: "upload-csv", label: "📤 Upload Timetable CSV" },
  ],
};

function buildNav() {
  const nav = document.getElementById("nav-links");
  nav.innerHTML = "";
  let lastSection = null;
  NAV_BY_ROLE[CURRENT_USER.role].forEach(item => {
    if (item.section && item.section !== lastSection) {
      const label = document.createElement("div");
      label.className = "nav-section-label";
      label.textContent = item.section;
      nav.appendChild(label);
      lastSection = item.section;
    }
    const btn = document.createElement("button");
    btn.className = "nav-item";
    btn.textContent = item.label;
    btn.dataset.view = item.id;
    btn.addEventListener("click", () => setView(item.id, item.label));
    nav.appendChild(btn);
  });
  setView(NAV_BY_ROLE[CURRENT_USER.role][0].id, NAV_BY_ROLE[CURRENT_USER.role][0].label);
}

function setView(id, label) {
  document.querySelectorAll(".nav-item").forEach(b => b.classList.toggle("active", b.dataset.view === id));
  document.getElementById("view-title").textContent = label.replace(/^\S+\s/, "");
  const renderers = {
    today: renderToday,
    week: renderWeek,
    next: renderNext,
    search: renderSearch,
    free: renderFree,
    "manage-timetable": renderManageTimetable,
    "manage-faculty": renderManageFaculty,
    "manage-classroom": renderManageClassroom,
    "manage-department": renderManageDepartment,
    "upload-csv": renderUploadCSV,
  };
  (renderers[id] || (() => {}))();
}

function container() { return document.getElementById("view-container"); }

// ---------------------------------------------------------------------------
// Clock
// ---------------------------------------------------------------------------
function startClock() {
  const el = document.getElementById("live-clock");
  const tick = () => {
    const now = new Date();
    el.textContent = now.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit", second: "2-digit" });
  };
  tick();
  setInterval(tick, 1000);
}

// ---------------------------------------------------------------------------
// VIEW: Today's classes
// ---------------------------------------------------------------------------
async function renderToday() {
  container().innerHTML = `<div class="card"><p class="empty-state">Loading…</p></div>`;
  try {
    const data = await api("/timetable/today");
    if (!data.classes.length) {
      container().innerHTML = `<div class="card"><p class="empty-state">No classes scheduled for ${data.day}. 🎉</p></div>`;
      return;
    }
    const now = new Date().toTimeString().slice(0, 5);
    container().innerHTML = `<div class="card">
      <h3 style="margin-bottom:14px;">${data.day}</h3>
      ${data.classes.map(c => periodRowHTML(c, now)).join("")}
    </div>`;
  } catch (err) { toast(err.message); }
}

function periodRowHTML(c, now) {
  const isCurrent = now >= c.start_time && now <= c.end_time;
  return `<div class="period-row ${isCurrent ? "current" : ""}">
    <div class="period-time">${c.start_time}<br>${c.end_time}</div>
    <div class="period-main">
      <div class="period-subject">${c.subject} <span style="color:var(--ink-soft); font-weight:400;">(${c.subject_code})</span></div>
      <div class="period-meta">${c.faculty} · ${c.classroom} · ${c.department} Yr${c.year}</div>
    </div>
    ${isCurrent ? '<span class="period-badge">Now</span>' : ""}
  </div>`;
}

// ---------------------------------------------------------------------------
// VIEW: Weekly timetable
// ---------------------------------------------------------------------------
async function renderWeek() {
  container().innerHTML = `<div class="card"><p class="empty-state">Loading…</p></div>`;
  try {
    const week = await api("/timetable/week");
    const days = Object.keys(week);
    const maxPeriods = Math.max(1, ...days.map(d => week[d].length));
    let html = `<div class="card"><div class="week-grid">
      <div class="week-head"></div>
      ${days.map(d => `<div class="week-head">${d.slice(0, 3)}</div>`).join("")}`;

    for (let p = 0; p < maxPeriods; p++) {
      html += `<div class="week-time-label">P${p + 1}</div>`;
      days.forEach(d => {
        const c = week[d][p];
        html += c
          ? `<div class="week-cell"><div class="wc-subj">${c.subject_code}</div><div class="wc-meta">${c.start_time} · ${c.classroom}</div><div class="wc-meta">${c.faculty}</div></div>`
          : `<div class="week-cell"></div>`;
      });
    }
    html += `</div></div>`;
    container().innerHTML = html;
  } catch (err) { toast(err.message); }
}

// ---------------------------------------------------------------------------
// VIEW: Next class
// ---------------------------------------------------------------------------
async function renderNext() {
  container().innerHTML = `<div class="card"><p class="empty-state">Loading…</p></div>`;
  try {
    const data = await api("/timetable/next-class");
    if (data.message) {
      container().innerHTML = `<div class="card"><p class="empty-state">${data.message}</p></div>`;
      return;
    }
    container().innerHTML = `<div class="card-row grid-2">
      <div class="card">
        <div class="stat-label">Next up</div>
        <div class="stat-value">${data.subject}</div>
        <p class="period-meta" style="margin-top:8px;">${data.faculty} · ${data.classroom}</p>
        <p class="period-meta">${data.day}, ${data.start_time} – ${data.end_time}</p>
      </div>
      <div class="card">
        <div class="stat-label">Upcoming today</div>
        <div id="upcoming-list" style="margin-top:8px;"><p class="empty-state">Loading…</p></div>
      </div>
    </div>`;
    const up = await api("/timetable/upcoming");
    document.getElementById("upcoming-list").innerHTML = up.upcoming.length
      ? up.upcoming.map(c => `<div class="period-meta" style="margin-bottom:6px;">${c.start_time} — ${c.subject} (${c.classroom})</div>`).join("")
      : `<p class="empty-state">Nothing else today.</p>`;
  } catch (err) { toast(err.message); }
}

// ---------------------------------------------------------------------------
// VIEW: Search (subject / faculty / classroom)
// ---------------------------------------------------------------------------
function renderSearch() {
  container().innerHTML = `
    <div class="search-bar">
      <select id="search-type">
        <option value="subject">Subject</option>
        <option value="faculty">Faculty</option>
        <option value="classroom">Classroom</option>
      </select>
      <input type="text" id="search-query" placeholder="Type to search…">
      <button id="search-btn">Search</button>
    </div>
    <div class="card"><div id="search-results"><p class="empty-state">Search results will appear here.</p></div></div>
  `;
  const runSearch = async () => {
    const type = document.getElementById("search-type").value;
    const query = document.getElementById("search-query").value.trim();
    if (!query) return;
    try {
      const data = await api(`/search?type=${type}&query=${encodeURIComponent(query)}`);
      const box = document.getElementById("search-results");
      if (!data.results.length) {
        box.innerHTML = `<p class="empty-state">No matches for "${query}".</p>`;
        return;
      }
      box.innerHTML = `<table class="data-table"><thead><tr>
        <th>Day</th><th>Time</th><th>Subject</th><th>Faculty</th><th>Room</th></tr></thead><tbody>
        ${data.results.map(r => `<tr><td>${r.day}</td><td>${r.start_time}-${r.end_time}</td><td>${r.subject}</td><td>${r.faculty}</td><td>${r.classroom}</td></tr>`).join("")}
        </tbody></table>`;
    } catch (err) { toast(err.message); }
  };
  document.getElementById("search-btn").addEventListener("click", runSearch);
  document.getElementById("search-query").addEventListener("keydown", e => { if (e.key === "Enter") runSearch(); });
}

// ---------------------------------------------------------------------------
// VIEW: Free period finder
// ---------------------------------------------------------------------------
function renderFree() {
  container().innerHTML = `
    <div class="search-bar">
      <select id="free-day">
        ${["Monday","Tuesday","Wednesday","Thursday","Friday","Saturday"].map(d => `<option>${d}</option>`).join("")}
      </select>
      <input type="text" id="free-classroom" placeholder="Classroom (optional)">
      <input type="text" id="free-faculty" placeholder="Faculty name (optional)">
      <button id="free-btn">Find Free Periods</button>
    </div>
    <div class="card"><div id="free-results"><p class="empty-state">Choose filters and search.</p></div></div>
  `;
  document.getElementById("free-btn").addEventListener("click", async () => {
    const day = document.getElementById("free-day").value;
    const classroom = document.getElementById("free-classroom").value.trim();
    const faculty = document.getElementById("free-faculty").value.trim();
    const params = new URLSearchParams({ day });
    if (classroom) params.append("classroom", classroom);
    if (faculty) params.append("faculty", faculty);
    try {
      const data = await api(`/free-periods?${params}`);
      const box = document.getElementById("free-results");
      box.innerHTML = data.free_periods.length
        ? data.free_periods.map(p => `<div class="period-row"><div class="period-time">${p.start_time}</div><div class="period-main">Period ${p.period_no}</div><span class="period-badge free">Free</span></div>`).join("")
        : `<p class="empty-state">No free periods found for ${day}.</p>`;
    } catch (err) { toast(err.message); }
  });
}

// ---------------------------------------------------------------------------
// ADMIN: Manage timetable
// ---------------------------------------------------------------------------
async function renderManageTimetable() {
  container().innerHTML = `<div class="card"><p class="empty-state">Loading…</p></div>`;
  const [subjects, week] = await Promise.all([api("/subjects"), api("/timetable/week")]);
  const allRows = Object.values(week).flat();

  container().innerHTML = `
    <div class="card" style="margin-bottom:18px;">
      <h3 style="margin-bottom:12px;">Add timetable entry</h3>
      <div class="form-grid">
        <label>Day <select id="tt-day">${["Monday","Tuesday","Wednesday","Thursday","Friday","Saturday"].map(d=>`<option>${d}</option>`).join("")}</select></label>
        <label>Period No <input type="number" id="tt-period" value="1" min="1"></label>
        <label>Start Time <input type="time" id="tt-start" value="09:00"></label>
        <label>End Time <input type="time" id="tt-end" value="10:00"></label>
        <label>Subject Code <input type="text" id="tt-subject" placeholder="e.g. CS201"></label>
        <label>Faculty Email <input type="text" id="tt-faculty" placeholder="faculty email"></label>
        <label>Classroom Name <input type="text" id="tt-classroom" placeholder="e.g. Room 101"></label>
        <label>Department <input type="text" id="tt-dept" placeholder="CSE"></label>
        <label>Year <input type="number" id="tt-year" value="2" min="1" max="4"></label>
      </div>
      <button class="action-btn" id="tt-add-btn">Add Entry</button>
      <p style="font-size:11.5px;color:var(--ink-soft);margin-top:8px;">Available subject codes: ${subjects.map(s=>s.code).join(", ")}</p>
    </div>
    <div class="card">
      <h3 style="margin-bottom:12px;">All timetable entries</h3>
      <table class="data-table"><thead><tr><th>Day</th><th>Time</th><th>Subject</th><th>Faculty</th><th>Room</th><th>Dept/Yr</th><th></th></tr></thead>
      <tbody id="tt-table-body"></tbody></table>
    </div>
  `;

  function fillTable(rows) {
    document.getElementById("tt-table-body").innerHTML = rows.map(r => `
      <tr>
        <td>${r.day}</td><td>${r.start_time}-${r.end_time}</td><td>${r.subject_code}</td>
        <td>${r.faculty}</td><td>${r.classroom}</td><td>${r.department}/${r.year}</td>
        <td><button class="action-btn danger" data-del="${r.id}" style="padding:4px 10px;font-size:11px;">Delete</button></td>
      </tr>`).join("");
    document.querySelectorAll("[data-del]").forEach(btn => {
      btn.addEventListener("click", async () => {
        try {
          await api(`/admin/timetable/${btn.dataset.del}`, { method: "DELETE" });
          toast("Entry deleted");
          renderManageTimetable();
        } catch (err) { toast(err.message); }
      });
    });
  }
  fillTable(allRows);

  document.getElementById("tt-add-btn").addEventListener("click", async () => {
    try {
      const subj = subjects.find(s => s.code.toLowerCase() === document.getElementById("tt-subject").value.trim().toLowerCase());
      if (!subj) throw new Error("Unknown subject code");
      // resolve faculty & classroom ids via a lightweight search endpoint
      const facEmail = document.getElementById("tt-faculty").value.trim();
      const roomName = document.getElementById("tt-classroom").value.trim();
      const facList = await api(`/admin/faculty`);
      const fac = facList.find(f => f.email.toLowerCase() === facEmail.toLowerCase());
      if (!fac) throw new Error("Unknown faculty email");
      const roomList = await api(`/admin/classroom`);
      const room = roomList.find(r => r.name.toLowerCase() === roomName.toLowerCase());
      if (!room) throw new Error("Unknown classroom");

      await api("/admin/timetable", {
        method: "POST",
        body: JSON.stringify({
          day: document.getElementById("tt-day").value,
          period_no: parseInt(document.getElementById("tt-period").value),
          start_time: document.getElementById("tt-start").value,
          end_time: document.getElementById("tt-end").value,
          subject_id: subj.id,
          faculty_id: fac.id,
          classroom_id: room.id,
          department: document.getElementById("tt-dept").value,
          year: parseInt(document.getElementById("tt-year").value),
        }),
      });
      toast("Timetable entry added");
      renderManageTimetable();
    } catch (err) { toast(err.message); }
  });
}

// ---------------------------------------------------------------------------
// ADMIN: Manage faculty
// ---------------------------------------------------------------------------
async function renderManageFaculty() {
  const list = await api("/admin/faculty");
  container().innerHTML = `
    <div class="card" style="margin-bottom:18px;">
      <h3 style="margin-bottom:12px;">Add faculty</h3>
      <div class="form-grid">
        <label>Name <input id="f-name"></label>
        <label>Department <input id="f-dept"></label>
        <label>Email <input id="f-email"></label>
        <label>Login Password <input id="f-pass" placeholder="default: faculty123"></label>
      </div>
      <button class="action-btn" id="f-add">Add Faculty</button>
    </div>
    <div class="card">
      <table class="data-table"><thead><tr><th>Name</th><th>Department</th><th>Email</th></tr></thead>
      <tbody>${list.map(f => `<tr><td>${f.name}</td><td>${f.department}</td><td>${f.email}</td></tr>`).join("")}</tbody></table>
    </div>`;
  document.getElementById("f-add").addEventListener("click", async () => {
    try {
      await api("/admin/faculty", {
        method: "POST",
        body: JSON.stringify({
          name: document.getElementById("f-name").value,
          department: document.getElementById("f-dept").value,
          email: document.getElementById("f-email").value,
          password: document.getElementById("f-pass").value || "faculty123",
        }),
      });
      toast("Faculty added");
      renderManageFaculty();
    } catch (err) { toast(err.message); }
  });
}

// ---------------------------------------------------------------------------
// ADMIN: Manage classrooms
// ---------------------------------------------------------------------------
async function renderManageClassroom() {
  const list = await api("/admin/classroom");
  container().innerHTML = `
    <div class="card" style="margin-bottom:18px;">
      <h3 style="margin-bottom:12px;">Add classroom</h3>
      <div class="form-grid">
        <label>Name <input id="c-name" placeholder="Room 103"></label>
        <label>Capacity <input id="c-cap" type="number"></label>
        <label>Department <input id="c-dept"></label>
      </div>
      <button class="action-btn" id="c-add">Add Classroom</button>
    </div>
    <div class="card">
      <table class="data-table"><thead><tr><th>Name</th><th>Capacity</th><th>Department</th></tr></thead>
      <tbody>${list.map(c => `<tr><td>${c.name}</td><td>${c.capacity ?? "-"}</td><td>${c.department ?? "-"}</td></tr>`).join("")}</tbody></table>
    </div>`;
  document.getElementById("c-add").addEventListener("click", async () => {
    try {
      await api("/admin/classroom", {
        method: "POST",
        body: JSON.stringify({
          name: document.getElementById("c-name").value,
          capacity: parseInt(document.getElementById("c-cap").value) || null,
          department: document.getElementById("c-dept").value,
        }),
      });
      toast("Classroom added");
      renderManageClassroom();
    } catch (err) { toast(err.message); }
  });
}

// ---------------------------------------------------------------------------
// ADMIN: Manage departments
// ---------------------------------------------------------------------------
async function renderManageDepartment() {
  const list = await api("/admin/department");
  container().innerHTML = `
    <div class="card" style="margin-bottom:18px;">
      <h3 style="margin-bottom:12px;">Add department</h3>
      <div class="form-grid"><label>Name <input id="d-name" placeholder="IT"></label></div>
      <button class="action-btn" id="d-add">Add Department</button>
    </div>
    <div class="card">
      <table class="data-table"><thead><tr><th>Department</th></tr></thead>
      <tbody>${list.map(d => `<tr><td>${d.name}</td></tr>`).join("")}</tbody></table>
    </div>`;
  document.getElementById("d-add").addEventListener("click", async () => {
    try {
      await api("/admin/department", { method: "POST", body: JSON.stringify({ name: document.getElementById("d-name").value }) });
      toast("Department added");
      renderManageDepartment();
    } catch (err) { toast(err.message); }
  });
}

// ---------------------------------------------------------------------------
// ADMIN: Upload timetable CSV
// ---------------------------------------------------------------------------
function renderUploadCSV() {
  container().innerHTML = `
    <div class="card">
      <h3 style="margin-bottom:10px;">Upload timetable CSV</h3>
      <p style="font-size:12.5px; color:var(--ink-soft); margin-bottom:14px;">
        Required columns: <span class="mono">day,period_no,start_time,end_time,subject_code,faculty_email,classroom,department,year,section</span>
      </p>
      <div class="file-drop">
        <input type="file" id="csv-file" accept=".csv">
      </div>
      <button class="action-btn" id="csv-upload-btn">Upload</button>
      <div id="csv-result" style="margin-top:14px;"></div>
    </div>`;
  document.getElementById("csv-upload-btn").addEventListener("click", async () => {
    const fileInput = document.getElementById("csv-file");
    if (!fileInput.files.length) return toast("Choose a CSV file first");
    const form = new FormData();
    form.append("file", fileInput.files[0]);
    try {
      const res = await fetch(API + "/admin/timetable/upload-csv", { method: "POST", body: form, credentials: "same-origin" });
      const data = await res.json();
      document.getElementById("csv-result").innerHTML = `
        <p style="color:var(--green); font-weight:600;">${data.inserted} rows inserted.</p>
        ${data.errors?.length ? `<p style="color:var(--red); font-size:12px;">${data.errors.join("<br>")}</p>` : ""}`;
    } catch (err) { toast(err.message); }
  });
}

// ---------------------------------------------------------------------------
// AI CHATBOT
// ---------------------------------------------------------------------------
const launcher = document.getElementById("chatbot-launcher");
const panel = document.getElementById("chatbot-panel");
launcher.addEventListener("click", () => panel.classList.toggle("hidden"));
document.getElementById("chatbot-close").addEventListener("click", () => panel.classList.add("hidden"));

document.getElementById("chatbot-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const input = document.getElementById("chatbot-input");
  const question = input.value.trim();
  if (!question) return;
  addMsg(question, "user");
  input.value = "";
  try {
    const data = await api("/chatbot/ask", { method: "POST", body: JSON.stringify({ question }) });
    addMsg(data.answer, "bot");
  } catch (err) {
    addMsg("Sorry, I couldn't process that. Please log in and try again.", "bot");
  }
});

function addMsg(text, who) {
  const box = document.getElementById("chatbot-messages");
  const div = document.createElement("div");
  div.className = `msg ${who}`;
  div.textContent = text;
  box.appendChild(div);
  box.scrollTop = box.scrollHeight;
}

// ---------------------------------------------------------------------------
// Restore session on reload
// ---------------------------------------------------------------------------
(async function bootstrap() {
  try {
    const user = await api("/me");
    CURRENT_USER = user;
    enterApp();
  } catch {
    // not logged in — show login screen (default state)
  }
})();
