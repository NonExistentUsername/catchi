// Telegram WebApp bridge: SDK handle, init data, haptics, and theme sync.
export const tg = window.Telegram && window.Telegram.WebApp;

export const initData = (tg && tg.initData) || "";
export const devTgId =
  new URLSearchParams(window.location.search).get("dev_tg_id") || "";

export function haptic(kind) {
  if (!tg || !tg.HapticFeedback) return;
  try {
    if (kind === "light" || kind === "medium" || kind === "heavy") {
      tg.HapticFeedback.impactOccurred(kind);
    } else if (kind === "success" || kind === "error" || kind === "warning") {
      tg.HapticFeedback.notificationOccurred(kind);
    } else if (kind === "selection") {
      tg.HapticFeedback.selectionChanged();
    }
  } catch (_) {}
}

// We ship our own art-directed pixel palette and do NOT inherit Telegram's
// arbitrary theme colors (they'd clash with the pixel art). We only honor the
// user's light/dark *preference* by toggling our own dark palette.
export function applyTelegramTheme() {
  const dark = tg ? tg.colorScheme === "dark" : false;
  document.body.classList.toggle("theme-dark", dark);
}

// Called once at startup: announce readiness, expand, apply + watch theme.
export function initTelegram() {
  if (tg) {
    try {
      tg.ready();
      tg.expand();
    } catch (_) {}
  }
  applyTelegramTheme();
  if (tg && tg.onEvent) {
    try {
      tg.onEvent("themeChanged", applyTelegramTheme);
    } catch (_) {}
  }
}
