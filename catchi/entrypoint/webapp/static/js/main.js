// Entry point: initialize Telegram, wire DOM events, bootstrap data + polling.
import { initTelegram, haptic } from "./telegram.js";
import { state } from "./state.js";
import { translateError } from "./format.js";
import { toast, switchTab } from "./ui.js";
import {
  adopt,
  openRenameForm,
  closeRenameForm,
  rename,
  doInteract,
  openFeedPicker,
  refreshMe,
  startPolling,
  stopPolling,
  pollTick,
  loadMoreLeaderboard,
  openUsernameForm,
  closeUsernameForm,
  renameUsername,
} from "./actions.js";

initTelegram();

// ---------- Wire up ----------
document.querySelectorAll(".tab").forEach((tab) => {
  tab.addEventListener("click", () => switchTab(tab.dataset.tab));
});

document.querySelectorAll(".actions .btn").forEach((btn) => {
  btn.addEventListener("click", () => {
    if (state.cat && state.cat.is_asleep) {
      haptic("warning");
      toast(`${state.cat.name} is sleeping`);
      return;
    }
    haptic("light");
    const act = btn.dataset.act;
    if (act === "feed") openFeedPicker();
    else doInteract(act);
  });
});

document.getElementById("adopt-btn").addEventListener("click", adopt);
document.getElementById("death-adopt-btn").addEventListener("click", adopt);
document.getElementById("feed-cancel").addEventListener("click", () => {
  document.getElementById("feed-picker").classList.add("hidden");
});

document.getElementById("cat-name").addEventListener("click", openRenameForm);
document.getElementById("cat-name").addEventListener("keydown", (ev) => {
  if (ev.key === "Enter" || ev.key === " ") {
    ev.preventDefault();
    openRenameForm();
  }
});
document.getElementById("rename-cancel").addEventListener("click", closeRenameForm);
document.getElementById("rename-form").addEventListener("submit", (ev) => {
  ev.preventDefault();
  const value = document.getElementById("rename-input").value.trim();
  if (!value) {
    toast("Name can't be empty");
    haptic("warning");
    return;
  }
  if (state.cat && value === state.cat.name) {
    closeRenameForm();
    return;
  }
  rename(value);
});

// ---------- Leaderboard + username rename ----------
document.getElementById("lb-more").addEventListener("click", loadMoreLeaderboard);

const meName = document.getElementById("me-name");
meName.addEventListener("click", openUsernameForm);
meName.addEventListener("keydown", (ev) => {
  if (ev.key === "Enter" || ev.key === " ") {
    ev.preventDefault();
    openUsernameForm();
  }
});
document
  .getElementById("username-cancel")
  .addEventListener("click", closeUsernameForm);
document.getElementById("username-form").addEventListener("submit", (ev) => {
  ev.preventDefault();
  const value = document.getElementById("username-input").value.trim();
  if (!value) {
    toast("Username can't be empty");
    haptic("warning");
    return;
  }
  if (value === state.username) {
    closeUsernameForm();
    return;
  }
  renameUsername(value);
});

document.getElementById("details-toggle").addEventListener("click", () => {
  const btn = document.getElementById("details-toggle");
  const body = document.getElementById("details-body");
  const open = btn.classList.toggle("open");
  body.classList.toggle("hidden");
  btn.setAttribute("aria-expanded", open ? "true" : "false");
});

document.addEventListener("visibilitychange", () => {
  if (document.hidden) {
    stopPolling();
  } else {
    pollTick();
    startPolling();
  }
});

refreshMe().catch((err) => toast(translateError(err)));
startPolling();
