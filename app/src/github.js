async function gh(path, { token, method = "GET", body } = {}) {
  const res = await fetch(`https://api.github.com${path}`, {
    method,
    headers: {
      Accept: "application/vnd.github+json",
      Authorization: `Bearer ${token}`,
      "X-GitHub-Api-Version": "2022-11-28",
      ...(body ? { "Content-Type": "application/json" } : {}),
    },
    body: body ? JSON.stringify(body) : undefined,
  });
  const text = await res.text();
  let data = null;
  try {
    data = text ? JSON.parse(text) : null;
  } catch {
    data = { raw: text };
  }
  if (!res.ok) {
    throw new Error(data?.message || `GitHub ${res.status}`);
  }
  return data;
}

function splitRepo(repo) {
  const [owner, name] = (repo || "").split("/");
  if (!owner || !name) throw new Error("Repo inválido. Usa owner/nombre en Ajustes.");
  return { owner, name };
}

export async function putJsonFile({ repo, token, path, content, message, branch }) {
  const { owner, name } = splitRepo(repo);
  const ref = branch || "main";
  let sha;
  try {
    const existing = await gh(`/repos/${owner}/${name}/contents/${path}?ref=${encodeURIComponent(ref)}`, {
      token,
    });
    sha = existing.sha;
  } catch {
    sha = undefined;
  }
  const encoded = btoa(unescape(encodeURIComponent(JSON.stringify(content, null, 2) + "\n")));
  return gh(`/repos/${owner}/${name}/contents/${path}`, {
    token,
    method: "PUT",
    body: { message, content: encoded, sha, branch: ref },
  });
}

/** Dispara un workflow_dispatch. Requiere PAT con Actions: write. */
export async function dispatchWorkflow({ repo, token, workflow, ref, inputs }) {
  const { owner, name } = splitRepo(repo);
  const body = { ref: ref || "main" };
  if (inputs && Object.keys(inputs).length) body.inputs = inputs;
  await gh(`/repos/${owner}/${name}/actions/workflows/${encodeURIComponent(workflow)}/dispatches`, {
    token,
    method: "POST",
    body,
  });
  return { ok: true };
}

export async function latestWorkflowRun({ repo, token, workflow }) {
  const { owner, name } = splitRepo(repo);
  const data = await gh(
    `/repos/${owner}/${name}/actions/workflows/${encodeURIComponent(workflow)}/runs?per_page=1`,
    { token }
  );
  return (data.workflow_runs || [])[0] || null;
}

export async function waitForWorkflow({ repo, token, workflow, sinceIso, timeoutMs = 12 * 60 * 1000 }) {
  const started = Date.now();
  const since = sinceIso ? Date.parse(sinceIso) : Date.now() - 15_000;
  let run = null;
  while (Date.now() - started < timeoutMs) {
    const latest = await latestWorkflowRun({ repo, token, workflow });
    if (latest && Date.parse(latest.created_at) >= since - 5_000) {
      run = latest;
      if (latest.status === "completed") return latest;
    }
    await new Promise((r) => setTimeout(r, 8000));
  }
  return run;
}
