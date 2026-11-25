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

  // After the one central login succeeds, return to the protected page requested.
  const requested = new URLSearchParams(window.location.search).get("returnTo");
  if (requested) {
    try {
      // Resolve and validate against this origin; string-prefix checks alone
      // can miss browser URL normalization of backslashes and encoded paths.
      const destination = new URL(requested, window.location.origin);
      const isPortal = destination.pathname === "/" ||
        destination.pathname === "/index.html" || destination.pathname === "/login";
      if (destination.origin === window.location.origin && !isPortal) {
        window.location.replace(destination.pathname + destination.search + destination.hash);
        return;
      }
    } catch {
      // Ignore malformed return targets and stay on the login portal.
    }
  }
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


const setupForm = document.getElementById("setup-form");
const setupPanel = document.getElementById("setup-panel");

if (setupForm && setupPanel) {
  setupForm.addEventListener("submit", async (event) => {
    event.preventDefault();
    const button = setupForm.querySelector("button[type=submit]");
    const email = document.getElementById("setup-email").value.trim().toLowerCase();
    const secretInput = document.getElementById("bootstrap-secret");
    const passwordInput = document.getElementById("setup-password");
    const confirmInput = document.getElementById("setup-password-confirm");
    const secret = secretInput.value;
    const password = passwordInput.value;

    if (password !== confirmInput.value) {
      showMessage("كلمتا المرور غير متطابقتين.");
      confirmInput.focus();
      return;
    }
    if (password.length < 12) {
      showMessage("كلمة المرور يجب أن تكون 12 حرفًا على الأقل.");
      passwordInput.focus();
      return;
    }

    button.disabled = true;
    let enrolled = false;
    showMessage("جارٍ إنشاء حساب الأدمن الأول…");
    try {
      const inviteResponse = await fetch("/api/admin/bootstrap-invite", {
        method: "POST",
        credentials: "same-origin",
        headers: {
          "Content-Type": "application/json",
          "X-SnapDragon-Bootstrap": secret
        },
        body: JSON.stringify({ email })
      });
      const inviteData = await inviteResponse.json().catch(() => ({}));
      if (!inviteResponse.ok || typeof inviteData.invite_token !== "string") {
        if (inviteResponse.status === 409) {
          showMessage("تم إنشاء حساب أدمن بالفعل. استخدم تسجيل الدخول.");
          setupPanel.hidden = true;
        } else if (inviteResponse.status === 403) {
          showMessage("فشل التحقق من سر التأسيس أو عنوان المنصة (403). تأكد من إدخال نفس السر المحفوظ في Cloudflare.");
        } else {
          showMessage("فشل طلب إنشاء الدعوة (" + inviteResponse.status + "): " + (inviteData.error || "خطأ غير معروف") + ". بياناتك بقيت في الخانات؛ لا تعِد المحاولة قبل مراجعة الرسالة.");
        }
        return;
      }

      const enrollResponse = await fetch("/api/admin/enroll", {
        method: "POST",
        credentials: "same-origin",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          email,
          invite_token: inviteData.invite_token,
          password
        })
      });
      const enrollData = await enrollResponse.json().catch(() => ({}));
      if (!enrollResponse.ok) {
        showMessage("فشل إنشاء الحساب (" + enrollResponse.status + "): " + (enrollData.error || "خطأ غير معروف") + ". بيانات البريد وكلمة المرور بقيت محفوظة في الخانات.");
        return;
      }

      enrolled = true;
      setupPanel.hidden = true;
      loginPanel.hidden = false;
      document.getElementById("email").value = email;
      showMessage("تم إنشاء حساب الأدمن بنجاح. سجّل الدخول بكلمة المرور التي أنشأتها.");
    } catch {
      showMessage("تعذر الاتصال بالمنصة. حاول مرة أخرى.");
    } finally {
      secretInput.value = "";
      if (enrolled) {
        passwordInput.value = "";
        confirmInput.value = "";
      }
      button.disabled = false;
    }
  });
}
