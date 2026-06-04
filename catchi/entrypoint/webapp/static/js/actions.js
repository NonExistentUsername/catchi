// User actions (adopt/rename/interact/buy/feed), data loads, and polling.
import { api, guarded, isBusy } from "./api.js";
import { state, applyMeData, upsertCat } from "./state.js";
import { haptic } from "./telegram.js";
import {
  translateError,
  reactionToText,
  foodIcon,
  STAGE_LABELS,
} from "./format.js";
import {
  renderAll,
  renderCat,
  renderCatsList,
  renderMe,
  renderShop,
  renderMemorialList,
  renderLeaderboard,
  switchTab,
  toast,
} from "./ui.js";

// ---------- Data sync ----------
export async function refreshMe() {
  applyMeData(await api("/api/me"));
  renderAll();
}

// ---------- Polling ----------
const POLL_INTERVAL_MS = 4000;
let pollTimer = null;

function detectLifecycleTransitions(prevCat, nextCat) {
  if (!nextCat) return;
  if (!prevCat || prevCat.cat_id !== nextCat.cat_id) return;
  if (prevCat.life_stage !== nextCat.life_stage && !nextCat.is_dead) {
    const label = STAGE_LABELS[nextCat.life_stage] || nextCat.life_stage;
    toast(`${nextCat.name} grew into ${label}!`);
    haptic("success");
  }
  if (!prevCat.is_dead && nextCat.is_dead) {
    toast(`${nextCat.name} has gone to the Cat Planet`);
    haptic("warning");
  }
}

export async function pollTick() {
  if (isBusy() || document.hidden) return;
  try {
    const data = await api("/api/me");
    // A user action may have started while we were awaiting; let it own the state.
    if (isBusy()) return;
    const prevCat = state.cat;
    const prevMax = state.maxCapacity;
    applyMeData(data);
    detectLifecycleTransitions(prevCat, state.cat);
    if (state.maxCapacity > prevMax) {
      toast(`New cat slot unlocked! House now holds ${state.maxCapacity} cats`);
      haptic("success");
    }
    renderAll();
    const shopBalance = document.getElementById("shop-balance");
    if (shopBalance) shopBalance.textContent = state.wallet.balance;
  } catch (_) {
    // Silent failure — background polls shouldn't toast on transient errors.
  }
}

export function startPolling() {
  if (pollTimer || document.hidden) return;
  pollTimer = setInterval(pollTick, POLL_INTERVAL_MS);
}

export function stopPolling() {
  if (!pollTimer) return;
  clearInterval(pollTimer);
  pollTimer = null;
}

// ---------- Actions ----------
export async function adopt() {
  return guarded(async () => {
    try {
      const { cat } = await api("/api/cat/adopt", { method: "POST" });
      state.selectedCatId = cat.cat_id; // focus the newly adopted cat
      applyMeData(await api("/api/me"));
      renderAll();
      toast(`Adopted ${cat.name}!`);
      haptic("success");
    } catch (err) {
      toast(translateError(err));
      haptic("error");
    }
  });
}

export function selectCat(catId) {
  state.selectedCatId = catId;
  state.cat = state.cats.find((c) => c.cat_id === catId) || null;
  renderCat();
  renderCatsList();
  switchTab("cat");
}

// Shared inline-editor toggle: hide a heading, reveal its edit form, focus+select
// the input. Used by both the cat-rename and username-rename forms.
function openInlineEditor(headingId, formId, inputId, value) {
  const input = document.getElementById(inputId);
  input.value = value;
  document.getElementById(headingId).classList.add("hidden");
  document.getElementById(formId).classList.remove("hidden");
  input.focus();
  input.select();
}

function closeInlineEditor(headingId, formId) {
  document.getElementById(formId).classList.add("hidden");
  document.getElementById(headingId).classList.remove("hidden");
}

export function openRenameForm() {
  if (!state.cat || state.cat.is_dead) return;
  openInlineEditor("cat-name", "rename-form", "rename-input", state.cat.name);
}

export function closeRenameForm() {
  closeInlineEditor("cat-name", "rename-form");
}

export async function rename(newName) {
  return guarded(async () => {
    try {
      const { cat } = await api("/api/cat/rename", {
        method: "POST",
        body: { cat_id: state.selectedCatId, name: newName },
      });
      upsertCat(cat);
      closeRenameForm();
      renderAll();
      toast(`Renamed to ${cat.name}`);
      haptic("success");
    } catch (err) {
      toast(translateError(err));
      haptic("error");
    }
  });
}

export async function doInteract(kind, foodId = null) {
  if (!state.selectedCatId) return;
  return guarded(async () => {
    try {
      const res = await api("/api/cat/interact", {
        method: "POST",
        body: { cat_id: state.selectedCatId, kind, food_id: foodId },
      });
      upsertCat(res.cat);
      state.wallet = res.wallet;
      state.inventory = res.inventory;
      if (res.level) state.level = res.level;
      renderAll();
      const reactionType = res.reaction && res.reaction.type;
      const negative =
        reactionType === "CatBites" ||
        reactionType === "CatScratches" ||
        (reactionType && reactionType.startsWith("CatRefused"));
      if (res.leveled_up && res.level) {
        // A level-up is the headline moment — let it own the toast.
        toast(`Level up! You're now level ${res.level.level}`);
        haptic("success");
      } else {
        toast(reactionToText(res.cat.name, res.reaction));
        haptic(negative ? "warning" : "success");
      }
    } catch (err) {
      toast(translateError(err));
      haptic("error");
    }
  });
}

export function openFeedPicker() {
  const picker = document.getElementById("feed-picker");
  const items = document.getElementById("feed-items");
  items.innerHTML = "";
  if (state.inventory.items.length === 0) {
    toast("No food in inventory — opening Shop");
    setTimeout(() => switchTab("shop"), 700);
    return;
  }
  for (const item of state.inventory.items) {
    const row = document.createElement("div");
    row.className = "picker-item";
    row.innerHTML = `<span class="picker-food">${foodIcon(item.food_type)} ${item.name}</span>`;
    row.addEventListener("click", () => {
      picker.classList.add("hidden");
      doInteract("feed", item.item_id);
    });
    items.appendChild(row);
  }
  picker.classList.remove("hidden");
}

// ---------- Leaderboard ----------
// Offset paging over a live ranking, made safe on the client: `lbSeen` tracks the
// ids already rendered so a row never appears twice (across pages or as the pinned
// "you" row); `lbLoading` debounces double-taps; `lbRequestId` lets a fresh load
// (e.g. re-opening the tab) supersede an in-flight page so its late response is
// discarded instead of corrupting the list.
const LB_PAGE = 50;
let lbOffset = 0;
let lbTotal = 0;
const lbSeen = new Set();
let lbLoading = false;
let lbRequestId = 0;

export async function loadLeaderboard() {
  const reqId = ++lbRequestId; // a fresh load preempts any in-flight page
  lbLoading = true;
  lbOffset = 0;
  lbTotal = 0;
  try {
    const data = await api(`/api/leaderboard?limit=${LB_PAGE}&offset=0`);
    if (reqId !== lbRequestId) return;
    lbTotal = data.total;
    lbOffset = data.entries.length;
    renderLeaderboard(data, { append: false, hasMore: lbOffset < lbTotal, seen: lbSeen });
  } catch (err) {
    if (reqId !== lbRequestId) return;
    renderLeaderboard(
      { entries: [], total: 0, me: null },
      { append: false, hasMore: false, seen: lbSeen }
    );
  } finally {
    if (reqId === lbRequestId) lbLoading = false;
  }
}

export async function loadMoreLeaderboard() {
  if (lbLoading || lbOffset >= lbTotal) return;
  const reqId = lbRequestId;
  lbLoading = true;
  try {
    const data = await api(`/api/leaderboard?limit=${LB_PAGE}&offset=${lbOffset}`);
    if (reqId !== lbRequestId) return; // a fresh load superseded this page
    lbOffset += data.entries.length;
    renderLeaderboard(data, { append: true, hasMore: lbOffset < lbTotal, seen: lbSeen });
  } catch (err) {
    if (reqId === lbRequestId) toast(translateError(err));
  } finally {
    if (reqId === lbRequestId) lbLoading = false;
  }
}

export function openUsernameForm() {
  openInlineEditor("me-name", "username-form", "username-input", state.username);
}

export function closeUsernameForm() {
  closeInlineEditor("me-name", "username-form");
}

export async function renameUsername(newName) {
  return guarded(async () => {
    try {
      const data = await api("/api/me/username", {
        method: "PATCH",
        body: { username: newName },
      });
      applyMeData(data);
      closeUsernameForm();
      renderAll();
      toast(`Username set to ${data.username}`);
      haptic("success");
    } catch (err) {
      toast(translateError(err));
      haptic("error");
    }
  });
}

export async function loadShop() {
  try {
    const data = await api("/api/shop");
    state.wallet = data.wallet;
    renderShop(data);
  } catch (err) {
    toast(translateError(err));
  }
}

export async function loadPlanet() {
  try {
    const data = await api("/api/me/memorial");
    renderMemorialList(data.memorials);
  } catch (err) {
    // Endpoint may legitimately return empty for new users.
    renderMemorialList([]);
  }
}

export async function buyItem(foodType) {
  return guarded(async () => {
    try {
      const res = await api("/api/shop/buy", {
        method: "POST",
        body: { food_type: foodType },
      });
      state.wallet = res.wallet;
      state.inventory = res.inventory;
      document.getElementById("shop-balance").textContent =
        state.wallet.balance;
      renderMe();
      toast(`Bought ${foodType}`);
      haptic("success");
    } catch (err) {
      toast(translateError(err));
      haptic("error");
    }
  });
}
