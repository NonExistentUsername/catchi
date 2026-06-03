// HTTP client + the global "one action at a time" busy lock.
import { initData, devTgId } from "./telegram.js";

let busy = false;

export const isBusy = () => busy;

export function setBusy(on) {
  busy = !!on;
  document.body.toggleAttribute("data-busy", busy);
}

// Run `fn` only if no other action is in flight; toggles the busy lock around it.
export async function guarded(fn) {
  if (busy) return;
  setBusy(true);
  try {
    return await fn();
  } finally {
    setBusy(false);
  }
}

export async function api(path, opts = {}) {
  const headers = Object.assign({}, opts.headers || {});
  if (initData) headers["X-Telegram-Init-Data"] = initData;
  if (opts.body) headers["Content-Type"] = "application/json";
  const url =
    devTgId && !initData ? `${path}${path.includes("?") ? "&" : "?"}tgWebAppData=${encodeURIComponent(devTgId)}` : path;
  const res = await fetch(url, {
    method: opts.method || "GET",
    headers,
    body: opts.body ? JSON.stringify(opts.body) : undefined,
  });
  if (!res.ok) {
    let detail;
    try {
      const j = await res.json();
      detail = j.detail;
    } catch {}
    const err = new Error(detail || `HTTP ${res.status}`);
    err.detail = detail;
    err.status = res.status;
    throw err;
  }
  return res.json();
}
