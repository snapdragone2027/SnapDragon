import test from "node:test";
import assert from "node:assert/strict";
import worker from "../src/index.ts";

const ORIGIN = "https://snapdragon-cloud-platform.example.workers.dev";
const SESSION = "a".repeat(43);

function makeEnv({ authenticated = false } = {}) {
  let databaseLookups = 0;
  const DB = {
    prepare() {
      return {
        bind() { return this; },
        async first() {
          databaseLookups += 1;
          return authenticated
            ? { admin_id: "admin-1", email: "admin@example.com" }
            : null;
        }
      };
    }
  };
  const ASSETS = {
    async fetch(request) {
      const path = new URL(request.url).pathname;
      if (path.endsWith(".js")) {
        return new Response("console.log('public asset')", {
          headers: { "Content-Type": "text/javascript; charset=utf-8" }
        });
      }
      return new Response("private dashboard document", {
        headers: { "Content-Type": "text/html; charset=utf-8" }
      });
    }
  };
  return {
    env: { DB, ASSETS, DASHBOARD_ORIGIN: ORIGIN },
    lookups: () => databaseLookups
  };
}

test("unauthenticated HTML is redirected even with Accept: */*", async () => {
  const mock = makeEnv();
  const request = new Request(`${ORIGIN}/settings?tab=users`, {
    headers: { Accept: "*/*" }
  });

  const response = await worker.fetch(request, mock.env);

  assert.equal(response.status, 302);
  const destination = new URL(response.headers.get("Location"));
  assert.equal(destination.origin, ORIGIN);
  assert.equal(destination.pathname, "/");
  assert.equal(destination.searchParams.get("returnTo"), "/settings?tab=users");
  assert.equal(mock.lookups(), 0);
});

test("login portal remains accessible without a session", async () => {
  const mock = makeEnv();
  const response = await worker.fetch(new Request(`${ORIGIN}/`), mock.env);

  assert.equal(response.status, 200);
  assert.match(await response.text(), /private dashboard document/);
  assert.equal(mock.lookups(), 0);
});

test("same-origin HTML is served when the server validates the session", async () => {
  const mock = makeEnv({ authenticated: true });
  const response = await worker.fetch(new Request(`${ORIGIN}/settings`, {
    headers: { Cookie: `sd_admin_session=${SESSION}`, Accept: "*/*" }
  }), mock.env);

  assert.equal(response.status, 200);
  assert.match(await response.text(), /private dashboard document/);
  assert.equal(mock.lookups(), 1);
});

test("static JavaScript assets remain fetchable without an admin session", async () => {
  const mock = makeEnv();
  const response = await worker.fetch(new Request(`${ORIGIN}/app.js`), mock.env);

  assert.equal(response.status, 200);
  assert.match(await response.text(), /public asset/);
  assert.equal(mock.lookups(), 0);
});

test("database errors fail closed instead of serving protected HTML", async () => {
  const env = {
    DASHBOARD_ORIGIN: ORIGIN,
    ASSETS: {
      async fetch() {
        return new Response("private dashboard document", {
          headers: { "Content-Type": "text/html" }
        });
      }
    },
    DB: {
      prepare() {
        return {
          bind() { return this; },
          async first() { throw new Error("database unavailable"); }
        };
      }
    }
  };
  const request = new Request(`${ORIGIN}/settings`, {
    headers: { Cookie: `sd_admin_session=${SESSION}` }
  });

  await assert.rejects(() => worker.fetch(request, env));
});
