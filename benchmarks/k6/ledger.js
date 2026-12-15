import crypto from "k6/crypto";
import { b64encode } from "k6/encoding";
import exec from "k6/execution";
import http from "k6/http";
import { Counter, Rate, Trend } from "k6/metrics";

const config = JSON.parse(open(__ENV.FINAI_FIXTURE));
const mode = __ENV.FINAI_MODE || "ledger";
const rate = Number(__ENV.FINAI_RATE);
const rateUnit = __ENV.FINAI_RATE_UNIT || "1s";
const vus = Number(__ENV.FINAI_VUS);
const readPercent = Number(__ENV.FINAI_READ_PERCENT);
const offset = Number(__ENV.FINAI_OFFSET || "0");
const enforce = __ENV.FINAI_THRESHOLDS === "1";
const cachedTokens = {};
const responseOK = new Rate("bench_success_fraction");
const successes = new Counter("bench_successes");
const statusCodes = new Counter("bench_status");
const wall = new Trend("bench_wall_ms", true);
const failures = new Counter("bench_errors");
const routeSelectors = [
  ...(readPercent ? [["read", 200]] : []),
  ...(readPercent < 100 ? [["write", 300]] : []),
];
const latencyThresholds = mode === "ledger" && enforce
  ? Object.fromEntries(routeSelectors.map(([operation, p95]) => [
    "bench_wall_ms{op:" + operation + "}", ["p(95)<=" + p95, "p(99)<=750"],
  ]))
  : {};

export const options = {
  scenarios: {
    benchmark: {
      executor: "constant-arrival-rate",
      rate,
      timeUnit: rateUnit,
      duration: __ENV.FINAI_DURATION + "s",
      preAllocatedVUs: vus,
      maxVUs: vus,
      gracefulStop: "3s",
    },
  },
  maxRedirects: 0,
  summaryTrendStats: ["min", "med", "p(95)", "p(99)", "max"],
  systemTags: ["status", "method", "name", "scenario", "error_code"],
  thresholds: {
    ...(enforce ? { bench_success_fraction: ["rate>0.99"] } : {}),
    ...latencyThresholds,
    // These tagged counters make status classes visible in the compact summary.
    ...Object.fromEntries(["2xx", "429", "4xx", "5xx", "transport"].map(
      (name) => ["bench_status{class:" + name + "}", ["count>=0"]],
    )),
  },
};

function tokenFor(account) {
  const now = Math.floor(Date.now() / 1000);
  if (!cachedTokens[account] || now >= cachedTokens[account].exp - 30) {
    const header = b64encode(JSON.stringify({ alg: "HS256", typ: "JWT" }), "rawurl");
    const exp = now + 900;
    const payload = b64encode(JSON.stringify({
      userId: "bench-user-" + account, email: "bench-" + account + "@example.invalid",
      role: "USER", iat: now, exp,
    }), "rawurl");
    const message = header + "." + payload;
    const signature = b64encode(crypto.hmac("sha256", config.key, message, "binary"), "rawurl");
    cachedTokens[account] = { exp, value: message + "." + signature };
  }
  return cachedTokens[account].value;
}

function record(response, ok, elapsed, operation, endpoint, evidence) {
  const status = response.status;
  const bucket = status === 429 ? "429" : status === 0 ? "transport" : Math.floor(status / 100) + "xx";
  const labels = { op: operation, endpoint };
  statusCodes.add(1, { ...labels, class: bucket });
  wall.add(elapsed, labels);
  responseOK.add(ok, labels);
  successes.add(Number(ok), labels);
  failures.add(Number(!ok), { ...labels, reason: status >= 200 && status < 300 ? "correctness" : bucket });
  // Compact evidence supports the rolling safety limit and database persistence checks.
  console.log("B|" + Number(ok) + "|" + status + "|" + operation + "|" + elapsed + "|" + evidence);
  if (__ENV.FINAI_DIAGNOSTIC === "1") {
    console.log("D|" + Date.now() + "|" + elapsed + "|" + Number(ok) + "|" + status + "|" + operation + "|" + endpoint);
  }
}

export default function () {
  const index = exec.scenario.iterationInTest + offset;
  if (mode === "frontend" || mode === "agent") {
    const agent = mode === "agent";
    const started = Date.now();
    const response = agent
      ? http.post(config.url + "/agent/api/v1/agent/investigate",
        JSON.stringify({ incident: "Synthetic load fixture", scenario: "healthy" }),
        { timeout: "2s", headers: {
          "Content-Type": "application/json", Authorization: "Bearer " + config.operator,
        }, tags: { name: "agent mock investigation" } })
      : http.get(config.url + config.asset, { timeout: "2s", tags: { name: "frontend static asset" } });
    const elapsed = Date.now() - started;
    let ok = response.status === 200 && response.body && response.body.length > 0;
    if (agent && ok) {
      try { ok = response.json().data_mode === "simulation"; } catch (_) { ok = false; }
    }
    record(response, !!ok, elapsed, agent ? "mock" : "read", mode, "-");
    return;
  }
  const account = index % config.accounts;
  const owner = "bench-user-" + account;
  const write = (((index * 73) + Math.floor(index / config.accounts) * 17) % 100) >= readPercent;
  const budget = (index + Math.floor(index / 7)) % 2 === 0;
  const recordType = budget ? "budget" : "goal";
  if (mode === "transactions" || mode === "advisor") {
    const advisor = mode === "advisor";
    const writing = !advisor && write;
    const options = { timeout: "2s", tags: { name: mode },
      headers: { Authorization: "Bearer " + tokenFor(account),
        "Content-Type": "application/json", "X-CSRF-Token": config.csrf } };
    const base = config.url + "/api/v1/" + mode;
    const started = Date.now();
    const response = advisor ? http.post(base, JSON.stringify({ question: "Summarize my spending." }), options)
      : writing ? http.post(base, JSON.stringify({ amount: 53.25, type: "EXPENSE",
        description: "Synthetic request " + index, category: "Food & Dining", date: "2026-01-01" }), options)
      : http.get(base + "?limit=10", options);
    const elapsed = Date.now() - started;
    let ok = false;
    if (response.status === (writing ? 201 : 200)) {
      try {
        const result = response.json();
        ok = result.success === true && (advisor ? !!result.data
          : writing ? result.data.userId === owner && Number(result.data.amount) === 53.25
          : result.data.length > 0 && result.data.every((item) => item.userId === owner));
      } catch (_) { ok = false; }
    }
    record(response, ok, elapsed, advisor ? "mock" : writing ? "write" : "read", mode, "-");
    return;
  }
  const collection = budget ? "budgets" : "goals";
  const id = "bench-" + recordType + "-" + account;
  const amount = 1000 + (index % 8000);
  const params = { timeout: "2s", tags: { name: collection + (write ? " update" : " list") },
    headers: { Authorization: "Bearer " + tokenFor(account),
      "Content-Type": "application/json", "X-CSRF-Token": config.csrf } };
  const body = JSON.stringify(budget ? { amount } : { currentAmount: amount });
  const base = config.url + "/api/v1/" + collection;
  const started = Date.now();
  const response = write
    ? http.put(base + "/" + id, body, params)
    : http.get(base + "?page=1&limit=10", params);
  const elapsed = Date.now() - started;
  let ok = false;
  if (response.status === 200) {
    try {
      const result = response.json();
      ok = result.success === true && (write
        ? result.data.id === id && result.data.userId === owner &&
          Number(result.data[budget ? "amount" : "currentAmount"]) === amount
        : result.pagination.total === 1 && result.data.length === 1 &&
          result.data[0].id === id && result.data[0].userId === owner &&
          (!budget || Math.abs(Number(result.data[0].amount) - Number(result.data[0].spent) -
            Number(result.data[0].remaining)) < 0.01));
    } catch (_) { ok = false; }
  }
  record(response, ok, elapsed, write ? "write" : "read", collection,
    write ? [recordType, account, index, amount].join("|") : "-");
}

export function handleSummary(data) {
  return { [__ENV.FINAI_SUMMARY]: JSON.stringify(data, null, 2) };
}
