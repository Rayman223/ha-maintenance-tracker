// Only scheduled runs have permission to publish results.
const {
  version,
} = require("../../custom_components/appliance_care/manifest.json");
const release = /^HA (minimum|previous|stable|beta|dev) ([\w.]+)$/;
const discovery = "Resolve Home Assistant releases";
const runtime = "Migration and Lovelace";

function checks(job) {
  if (job.name === discovery) {
    return [
      {
        key: "versions",
        step: discovery,
        result: job.conclusion,
        tooling: true,
      },
    ];
  }
  const match = release.exec(job.name);
  if (!match) return [];
  const [, channel, target] = match;
  // Key setup incidents by the step that failed. The job can be green when
  // pytest installation was skipped because no matching plugin was found.
  const results = (job.steps ?? []).map(({ name, conclusion }) => {
    const tooling = name !== runtime && name !== "Pytest";
    const key = tooling
      ? "setup-" + encodeURIComponent(name)
      : name === runtime
        ? "runtime"
        : "pytest";
    return {
      key: channel + "-" + key,
      step: name,
      result: conclusion,
      channel,
      target,
      tooling,
    };
  });
  const failed = (result) => ["failure", "timed_out"].includes(result);
  if (
    !results.some((check) => failed(check.result)) &&
    (failed(job.conclusion) || job.conclusion === "success")
  ) {
    results.push({
      key: channel + "-environment",
      channel,
      target,
      tooling: true,
      step: "Runner",
      result: job.conclusion,
    });
  }
  return results;
}

module.exports = async function report({ github, context, core }) {
  const { actions, issues } = github.rest;
  const repo = context.repo;
  // A rerun of an old scheduled commit must not supersede a newer result.
  const { data: runs } = await actions.listWorkflowRuns({
    ...repo,
    workflow_id: "compatibility.yml",
    event: "schedule",
    per_page: 11,
  });
  if (runs.workflow_runs.some((run) => run.id > context.runId)) {
    core.info("A newer scheduled run owns the compatibility issues.");
    return;
  }
  // Include completed dependencies when only the report job was retried.
  const jobs = await github.paginate(actions.listJobsForWorkflowRun, {
    ...repo,
    run_id: context.runId,
    filter: "latest",
  });
  const open = await github.paginate(issues.listForRepo, {
    ...repo,
    state: "open",
    creator: "github-actions[bot]",
    per_page: 100,
  });
  // Only look up history for new incidents. A skipped check is never evidence
  // of recovery, even when its parent workflow was green.
  const history = new Map();
  let knownLabels;
  async function ensureLabels(labels) {
    if (!knownLabels) {
      const current = await github.paginate(issues.listLabelsForRepo, {
        ...repo,
        per_page: 100,
      });
      knownLabels = new Set(current.map((label) => label.name.toLowerCase()));
    }
    for (const name of labels) {
      if (knownLabels.has(name)) continue;
      await issues.createLabel({
        ...repo,
        name,
        color: name === "bug" ? "d73a4a" : "1d76db",
      });
      knownLabels.add(name);
    }
  }
  async function lastSuccess(key) {
    for (const run of runs.workflow_runs) {
      if (run.id >= context.runId || run.status !== "completed") continue;
      if (!history.has(run.id)) {
        const { data } = await actions.listJobsForWorkflowRun({
          ...repo,
          run_id: run.id,
        });
        history.set(run.id, data.jobs);
      }
      for (const job of history.get(run.id)) {
        const ok = checks(job).find(
          (c) => c.key === key && c.result === "success",
        );
        if (ok) return `Last passing check — [${job.name}](${job.html_url})`;
      }
    }
    return "No passing check found in the last ten scheduled runs.";
  }
  for (const job of jobs) {
    for (const check of checks(job)) {
      const { key, step, channel, target, tooling, result } = check;
      if (!["success", "failure", "timed_out"].includes(result)) continue;
      const marker = `<!-- appliance-care:${key} -->`;
      const issue = open.find(
        (i) =>
          !i.pull_request &&
          i.user.login === "github-actions[bot]" &&
          i.body?.startsWith(marker),
      );
      const title = `[Compatibility] ${channel ?? "versions"} — ${step}`;
      const link = `[Run ${context.runId}](${job.html_url})`;
      const message = [
        `**${result}** · ${step} · ${link}`,
        `Appliance Care ${version} · \`${context.sha.slice(0, 8)}\``,
        target && `Home Assistant ${target} (${channel})`,
      ]
        .filter(Boolean)
        .join("\n\n");
      if (issue) {
        const ref = { ...repo, issue_number: issue.number };
        await issues.createComment({ ...ref, body: message });
        if (result === "success") {
          await issues.update({
            ...ref,
            state: "closed",
            state_reason: "completed",
          });
        }
      } else if (result !== "success") {
        core.warning(title);
        const labels = ["compatibility", tooling ? "test-environment" : "bug"];
        if (channel) labels.push("home-assistant-" + channel);
        await ensureLabels(labels);
        const previous = await lastSuccess(key).catch((error) => {
          core.warning(error.message);
          return "Run history unavailable.";
        });
        await issues.create({
          ...repo,
          title,
          labels,
          body: [marker, message, previous].join("\n\n"),
        });
      }
    }
  }
};
