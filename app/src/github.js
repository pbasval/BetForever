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

export async function putJsonFile({ repo, token, path, content, message, branch }) {
  const [owner, name] = repo.split("/");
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
