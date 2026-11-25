const statusNode = document.getElementById("status");
const messageNode = document.getElementById("message");
const loginPanel = document.getElementById("login-panel");
const sessionPanel = document.getElementById("session-panel");
const adminEmail = document.getElementById("admin-email");
let auditCursor = null;

function showMessage(message) {
  messageNode.textContent = message;
}

function showSession(admin) {
  loginPanel.hidden = true;
  sessionPanel.hidden = false;
  adminEmail.textContent = admin.email;
  loadServices();
  auditCursor = null;
  loadAudit(false);
}

function showLogin() {
  loginPanel.hidden = false;
  sessionPanel.hidden = true;
}


async function loadAudit(append = false) {
  const list = document.getElementById("audit-list");
  const more = document.getElementById("audit-more");
  if (!append) list.replaceChildren();
  more.disabled = true;
  try {
    const query = new URLSearchParams({ limit: "25" });
    if (append && auditCursor) {
      query.set("before_time", auditCursor.before_time);
      query.set("before_id", auditCursor.before_id);
    }
    const response = await fetch("/api/admin/audit?" + query.toString(), {
      credentials: "same-origin"
    });
    if (!response.ok) throw new Error("audit_load_failed");
    const data = await response.json();
    for (const event of data.events ?? []) {
      const item = document.createElement("li");
      const action = document.createElement("strong");
      action.textContent = event.action;
      const details = document.createElement("span");
      details.textContent = " — " + event.resource_type + " — " + event.outcome +
        " — " + event.occurred_at;
      item.append(action, details);
      list.append(item);
    }
    if (!list.childElementCount) {
      const item = document.createElement("li");
      item.textContent = "لا توجد نشاطات مسجلة بعد.";
      list.append(item);
    }
    auditCursor = data.next_cursor ?? null;
    more.hidden = !auditCursor;
  } catch {
    showMessage("تعذر تحميل سجل النشاطات.");
    more.hidden = true;
  } finally {
    more.disabled = false;
  }
}

document.getElementById("audit-more").addEventListener("click", () => loadAudit(true));

async function loadServices() {
  const list = document.getElementById("service-list");
  list.replaceChildren();
  try {
    const response = await fetch("/api/admin/services", { credentials: "same-origin" });
    if (!response.ok) throw new Error("services_load_failed");
    const data = await response.json();
    for (const service of data.services ?? []) {
      const item = document.createElement("li");
      const title = document.createElement("strong");
      title.textContent = service.service_name;
      const details = document.createElement("span");
      details.textContent = " — " + service.service_kind + " — " + service.status +
        (service.repository ? " — " + service.repository : "");
      item.append(title, details);
      list.append(item);
    }
    if (!list.childElementCount) {
      const item = document.createElement("li");
      item.textContent = "لا توجد خدمات مسجلة بعد.";
      list.append(item);
    }
  } catch {
    showMessage("تعذر تحميل قائمة الخدمات.");
  }
}

document.getElementById("service-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const button = event.currentTarget.querySelector("button[type=submit]");
  button.disabled = true;
  showMessage("جارٍ إضافة الخدمة…");
  try {
    const response = await fetch("/api/admin/services", {
      method: "POST",
      credentials: "same-origin",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        service_name: document.getElementById("service-name").value,
        service_kind: document.getElementById("service-kind").value,
        repository: document.getElementById("service-repository").value,
        branch_name: document.getElementById("service-branch").value,
        public_url: document.getElementById("service-url").value
      })
    });
    if (!response.ok) {
      showMessage(response.status === 401 ? "انتهت الجلسة، سجل الدخول مجددًا." : "تعذر إضافة الخدمة. راجع البيانات.");
      return;
    }
    event.currentTarget.reset();
    showMessage("تمت إضافة الخدمة.");
    await loadServices();
  } catch {
    showMessage("تعذر الاتصال بالمنصة.");
  } finally {
    button.disabled = false;
  }
});

async function refreshHealth() {
  try {
    const response = await fetch("/health", { headers: { Accept: "application/json" } });
    if (!response.ok) throw new Error("health_check_failed");
    const data = await response.json();
    statusNode.textContent = data.status === "ok" ? "متاحة" : "غير متاحة";
  } catch {
    statusNode.textContent = "تعذر الاتصال";
  }
}

async function refreshSession() {
  try {
    const response = await fetch("/api/admin/me", { credentials: "same-origin" });
    if (!response.ok) {
      showLogin();
      return;
    }
    const data = await response.json();
    if (data.status === "ok" && data.admin) showSession(data.admin);
    else showLogin();
  } catch {
    showLogin();
  }
}

document.getElementById("login-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const button = event.currentTarget.querySelector("button[type=submit]");
  button.disabled = true;
  showMessage("جارٍ التحقق من البيانات…");
  try {
    const response = await fetch("/api/admin/login", {
      method: "POST",
      credentials: "same-origin",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        email: document.getElementById("email").value,
        password: document.getElementById("password").value
      })
    });
    const data = await response.json();
    if (!response.ok) {
      showMessage(response.status === 429 ? "محاولات كثيرة. انتظر قليلًا ثم حاول." : "بيانات الدخول غير صحيحة أو الحساب غير مفعّل.");
      return;
    }
    document.getElementById("password").value = "";
    showSession(data.admin);
    showMessage("تم تسجيل الدخول بنجاح.");
  } catch {
    showMessage("تعذر الاتصال بالمنصة.");
  } finally {
    button.disabled = false;
  }
});

document.getElementById("logout").addEventListener("click", async () => {
  try {
    const response = await fetch("/api/admin/logout", {
      method: "POST",
      credentials: "same-origin"
    });
    if (!response.ok) throw new Error("logout_failed");
    showLogin();
    showMessage("تم تسجيل الخروج.");
  } catch {
    showMessage("تعذر تسجيل الخروج. حاول مرة أخرى.");
  }
});

refreshHealth();
refreshSession();
