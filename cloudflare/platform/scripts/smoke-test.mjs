const base = "https://snapdragon-ads-test.bbtt77290.workers.dev";

const productionBaseline = await fetch("https://snapdragon.bbtt77290.workers.dev/api/app/ads", {
  headers: { accept: "application/json", "cache-control": "no-cache" },
  signal: AbortSignal.timeout(30_000),
});
const productionBaselineBody = await productionBaseline.text();
console.log("READ-ONLY production active-version GET /api/app/ads HTTP", productionBaseline.status);
console.log("READ-ONLY production active-version headers", JSON.stringify(Object.fromEntries(productionBaseline.headers.entries())));
console.log("READ-ONLY production active-version body", productionBaselineBody);

const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms));

async function checkStableGet(path, expectedStatus, consecutiveRequired = 3) {
  let consecutive = 0;
  let last = null;
  for (let attempt = 1; attempt <= 12; attempt++) {
    const response = await fetch(base + path, {
      headers: { accept: "application/json", "cache-control": "no-cache" },
      signal: AbortSignal.timeout(30_000),
    });
    const body = await response.text();
    last = { status: response.status, headers: Object.fromEntries(response.headers.entries()), body };
    console.log(`GET ${path} attempt ${attempt}: HTTP ${response.status}`);
    console.log(`GET ${path} headers: ${JSON.stringify(last.headers)}`);
    console.log(`GET ${path} body: ${body}`);
    consecutive = response.status === expectedStatus ? consecutive + 1 : 0;
    if (consecutive >= consecutiveRequired) return last;
    if (attempt < 12) await sleep(5_000);
  }
  throw new Error(`GET ${path}: did not reach ${consecutiveRequired} consecutive HTTP ${expectedStatus} responses; last=${JSON.stringify(last)}`);
}

await checkStableGet("/health", 200);
await checkStableGet("/health/database", 200);
await checkStableGet("/api/app/config", 200);
await checkStableGet("/api/app/ads", 200);
await checkStableGet("/api/app/release", 503);
await checkStableGet("/__selftest", 404);

const email = `smoke-${Date.now()}-${Math.random().toString(36).slice(2)}@example.invalid`;
const login = await fetch(base + "/api/admin/login", {
  method: "POST",
  headers: { Origin: base, "Content-Type": "application/json" },
  body: JSON.stringify({ email, password: "smoke-invalid-password-only" }),
  signal: AbortSignal.timeout(30_000),
});
const loginBody = await login.text();
console.log("DIRECT wrong-password login HTTP", login.status);
console.log("DIRECT wrong-password login body", loginBody);
if (login.status !== 401) throw new Error(`Wrong-password login expected HTTP 401, got ${login.status}`);

console.log("All test Worker smoke checks passed; /__selftest is absent.");
