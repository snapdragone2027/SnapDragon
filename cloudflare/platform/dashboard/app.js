const statusNode = document.getElementById("status");
const messageNode = document.getElementById("message");
const loginPanel = document.getElementById("login-panel");
const sessionPanel = document.getElementById("session-panel");
const adminEmail = document.getElementById("admin-email");

function showMessage(message) {
  messageNode.textContent = message;
}

function showSession(admin) {
  loginPanel.hidden = true;
  sessionPanel.hidden = false;
  adminEmail.textContent = admin.email;
}

function showLogin() {
  loginPanel.hidden = false;
  sessionPanel.hidden = true;
}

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
