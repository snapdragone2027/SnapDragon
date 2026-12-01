const base = "https://snapdragon-cloud-platform-2026.bbtt77290.workers.dev";
const origin = "https://snapdragon.bbtt77290.workers.dev";

async function checkGet(path, expectedStatus) {
  for (let attempt = 1; attempt <= 3; attempt++) {
    const response = await fetch(base + path, {
      headers: { accept: "application/json", "cache-control": "no-cache" },
      signal: AbortSignal.timeout(30_000),
    });
    const body = await response.text();
    const headers = Object.fromEntries(response.headers.entries());
    console.log(JSON.stringify({
      method: "GET", path, attempt, status: response.status,
      cf_ray: response.headers.get("cf-ray"), headers, body,
    }));
    if (response.status !== expectedStatus) {
      throw new Error(`GET ${path} attempt ${attempt}: expected HTTP ${expectedStatus}, got ${response.status}`);
    }
  }
}

async function checkWrongPassword() {
  for (let attempt = 1; attempt <= 3; attempt++) {
    const email = `smoke-invalid-${Date.now()}-${attempt}@example.invalid`;
    const response = await fetch(base + "/api/admin/login", {
      method: "POST",
      headers: { Origin: origin, "Content-Type": "application/json", "cache-control": "no-cache" },
      body: JSON.stringify({ email, password: "smoke-invalid-password-only" }),
      signal: AbortSignal.timeout(30_000),
    });
    const body = await response.text();
    const headers = Object.fromEntries(response.headers.entries());
    console.log(JSON.stringify({
      method: "POST", path: "/api/admin/login", attempt, status: response.status,
      cf_ray: response.headers.get("cf-ray"), headers, body,
    }));
    if (response.status !== 401) {
      throw new Error(`Wrong-password login attempt ${attempt}: expected HTTP 401, got ${response.status}`);
    }
  }
}

await checkGet("/health", 200);
await checkGet("/health/database", 200);
await checkGet("/api/app/config", 200);
await checkGet("/api/app/ads", 200);
await checkGet("/api/app/release", 200);
await checkGet("/__selftest", 404);
const resetProbe = await fetch(base + "/api/admin/password-reset", {
  method: "POST",
  headers: { Origin: origin, "Content-Type": "application/json", "cache-control": "no-cache" },
  body: JSON.stringify({}),
  signal: AbortSignal.timeout(30_000),
});
const resetProbeBody = await resetProbe.text();
console.log(JSON.stringify({ method: "POST", path: "/api/admin/password-reset", status: resetProbe.status, body: resetProbeBody }));
if (resetProbe.status !== 400) throw new Error(`Password-reset route probe: expected HTTP 400, got ${resetProbe.status}`);
await checkWrongPassword();
console.log("Production smoke test passed: all endpoints returned the expected status in 3 consecutive requests.");
