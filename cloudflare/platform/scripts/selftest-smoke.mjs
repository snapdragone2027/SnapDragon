const endpoint = "https://snapdragon-ads-test.bbtt77290.workers.dev/__selftest";


const directAds = await fetch("https://snapdragon-ads-test.bbtt77290.workers.dev/api/app/ads", {
  method: "GET",
  headers: { accept: "application/json" },
  signal: AbortSignal.timeout(30_000),
});
const directBody = await directAds.text();
console.log("DIRECT GET /api/app/ads HTTP", directAds.status);
console.log("DIRECT GET /api/app/ads HEADERS", JSON.stringify(Object.fromEntries(directAds.headers.entries())));
console.log("DIRECT GET /api/app/ads BODY", directBody);
if (directAds.status !== 200) {
  throw new Error(`Direct GET /api/app/ads returned HTTP ${directAds.status}`);
}

const response = await fetch(endpoint, {
  method: "GET",
  headers: { accept: "application/json" },
  signal: AbortSignal.timeout(30_000),
});

const raw = await response.text();
console.log("SELFTEST HTTP", response.status);
console.log("SELFTEST BODY", raw);

if (!response.ok) {
  throw new Error(`Selftest endpoint returned HTTP ${response.status}`);
}

const report = JSON.parse(raw);
const expected = {
  "GET /api/app/ads": 200,
  "GET /health": 200,
  "GET /api/app/config": 200,
  "POST /api/admin/login (wrong password)": 401,
};

for (const [name, status] of Object.entries(expected)) {
  const actual = report.checks?.[name]?.status;
  console.log(name, "expected", status, "actual", actual);
  if (actual !== status) {
    throw new Error(`${name}: expected HTTP ${status}, received ${actual ?? "no response"}`);
  }
}

console.log("All internal API selftests passed.");
