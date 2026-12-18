import assert from "node:assert/strict";
import test from "node:test";
import report from "../scripts/compatibility/report.cjs";

test("report only confirmed failures and recoveries in bot-owned issues", async () => {
  const calls = [];
  const open = [];
  const job = {
    name: "HA beta 2026.2.0b1",
    conclusion: "success",
    html_url: "https://example.org/run",
    steps: [
      { name: "Migration and Lovelace", conclusion: "failure" },
      { name: "Pytest", conclusion: "skipped" },
    ],
  };
  const issues = {
    listForRepo() {},
    listLabelsForRepo() {},
    async createLabel({ name }) {
      assert.notEqual(name, "bug");
    },
    async create(params) {
      calls.push("open");
      open.push({
        ...params,
        number: 42,
        user: { login: "github-actions[bot]" },
      });
    },
    async createComment(params) {
      assert.equal(params.issue_number, 42);
      calls.push("comment");
    },
    async update(params) {
      assert.equal(params.state, "closed");
      calls.push("close");
    },
  };
  const actions = {
    listJobsForWorkflowRun() {},
    async listWorkflowRuns() {
      return { data: { workflow_runs: [] } };
    },
  };
  const github = {
    rest: { actions, issues },
    async paginate(method) {
      if (method === issues.listForRepo) return open;
      if (method === issues.listLabelsForRepo) return [{ name: "Bug" }];
      return [job];
    },
  };
  const run = () =>
    report({
      github,
      context: { repo: {}, runId: 1, sha: "abcd" },
      core: { warning() {} },
    });
  await run();
  assert.ok(open[0].labels.includes("bug"));
  open.unshift({ ...open[0], user: { login: "someone" }, number: 1 });
  await run();
  job.steps[0].conclusion = "skipped";
  job.steps.push({
    name: "Prepare images and Chromium",
    conclusion: "failure",
  });
  await run();
  assert.ok(open.at(-1).labels.includes("test-environment"));
  job.steps.at(-1).conclusion = "skipped";
  await run();
  assert.deepEqual(calls, ["open", "comment", "open"]);
  job.steps.at(-1).conclusion = "success";
  job.steps[0].conclusion = "success";
  await run();
  assert.deepEqual(calls, [
    "open",
    "comment",
    "open",
    "comment",
    "close",
    "comment",
    "close",
  ]);
});

test("an older scheduled rerun cannot update a newer incident", async () => {
  const actions = {
    listJobsForWorkflowRun() {},
    async listWorkflowRuns() {
      return { data: { workflow_runs: [{ id: 2 }, { id: 1 }] } };
    },
  };
  await report({
    github: {
      rest: { actions },
      paginate: async () => assert.fail("stale run processed results"),
    },
    context: { repo: {}, runId: 1 },
    core: { info() {} },
  });
});
