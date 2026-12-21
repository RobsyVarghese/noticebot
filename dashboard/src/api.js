async function call(path, options = {}) {
  const isForm = options.body instanceof FormData;
  const res = await fetch(path, {
    credentials: "same-origin",
    headers: isForm ? {} : { "Content-Type": "application/json" },
    ...options,
    body: isForm ? options.body : options.body && JSON.stringify(options.body),
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(data.error || `Request failed (${res.status})`);
  return data;
}

export const api = {
  me: () => call("/api/me"),
  login: (email, password) => call("/api/login", { method: "POST", body: { email, password } }),
  logout: () => call("/api/logout", { method: "POST" }),
  notices: () => call("/api/notices"),
  stats: () => call("/api/stats"),
  uploadText: (title, text) => call("/api/notices", { method: "POST", body: { title, text } }),
  upload: (form) => call("/api/notices", { method: "POST", body: form }),
  correct: (id, fields) => call(`/api/notices/${id}`, { method: "PATCH", body: fields }),
  withdraw: (id) => call(`/api/notices/${id}/withdraw`, { method: "POST" }),
  notice: (id) => call(`/api/notices/${id}`),
};
