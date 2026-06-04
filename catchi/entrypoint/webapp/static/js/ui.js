// View layer: sprite animation, toast, and all DOM rendering + tab switching.
import { state } from "./state.js";
import { haptic } from "./telegram.js";
import {
  barRow,
  NEED_BAR_COLORS,
  unslug,
  formatAge,
  formatLifespan,
  ico,
  foodIcon,
  NEED_LABELS,
  PERSONALITY_LABELS,
  STAGE_LABELS,
  STAGE_CLASSES,
} from "./format.js";
import {
  buyItem,
  selectCat,
  adopt,
  loadShop,
  loadPlanet,
  loadLeaderboard,
} from "./actions.js";

// Build an element with an optional class and text. Dynamic strings go through
// `textContent` (never parsed as HTML), so user-controlled values like cat
// names can't inject markup.
function el(tag, className, text) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text != null) node.textContent = text;
  return node;
}

// ---------- Sprite ----------
let spriteTimer = null;
let currentSpriteUrl = null;

export function setSprite(url) {
  const el = document.getElementById("cat-sprite");
  if (state.cat) {
    el.setAttribute(
      "aria-label",
      `${state.cat.name}, a ${unslug(state.cat.breed)} cat`
    );
  } else {
    el.removeAttribute("aria-label");
  }
  // Skip re-init when the sprite URL hasn't changed — prevents the animation
  // from restarting on each poll tick.
  if (url === currentSpriteUrl) return;
  currentSpriteUrl = url;
  if (spriteTimer) {
    clearInterval(spriteTimer);
    spriteTimer = null;
  }
  if (!url) {
    el.style.backgroundImage = "";
    return;
  }
  const img = new Image();
  img.onload = () => {
    const h = img.naturalHeight || 1;
    const w = img.naturalWidth || 1;
    const frames = Math.max(1, Math.round(w / h));
    const size = 160;
    el.style.backgroundImage = `url("${url}")`;
    el.style.backgroundSize = `${size * frames}px ${size}px`;
    let frame = 0;
    const step = () => {
      el.style.backgroundPosition = `-${frame * size}px 0`;
      frame = (frame + 1) % frames;
    };
    step();
    spriteTimer = setInterval(step, 180);
  };
  img.onerror = () => {
    el.style.backgroundImage = "";
  };
  img.src = url;
}

// Show a single (first) frame of a sprite-sheet, sized to `box` px — for the
// small thumbnails in the Cats roster (no animation).
export function setStaticSprite(el, url, box) {
  if (!url) return;
  const img = new Image();
  img.onload = () => {
    const h = img.naturalHeight || 1;
    const w = img.naturalWidth || 1;
    const frames = Math.max(1, Math.round(w / h));
    el.style.backgroundImage = `url("${url}")`;
    el.style.backgroundSize = `${box * frames}px ${box}px`;
    el.style.backgroundPosition = "0 0";
  };
  img.src = url;
}

// ---------- Rendering ----------
function applyStageVisuals(stage) {
  const stageClass = stage ? `stage-${stage}` : null;
  const root = document.querySelector(".cat-stage");
  for (const cls of STAGE_CLASSES) {
    root.classList.toggle(cls, cls === stageClass);
  }
}

export function renderCat() {
  const hasCat = !!state.cat;
  const isDead = hasCat && !!state.cat.is_dead;

  document.getElementById("adopt").classList.toggle("hidden", hasCat && !isDead);
  document.getElementById("death-overlay").classList.toggle("hidden", !isDead);
  document
    .querySelector(".cat-stage")
    .classList.toggle("hidden", !hasCat);
  document.querySelector(".needs").classList.toggle("hidden", !hasCat || isDead);
  document.getElementById("details").classList.toggle("hidden", !hasCat || isDead);
  document.querySelector(".actions").classList.toggle("hidden", !hasCat || isDead);
  if (!hasCat) {
    applyStageVisuals(null);
    document.querySelector(".cat-stage").classList.remove("dead");
    return;
  }

  document.getElementById("cat-name").textContent = state.cat.name;
  document.getElementById("cat-breed").textContent = unslug(state.cat.breed);
  document.getElementById("cat-mood").textContent = state.cat.mood;
  setSprite(state.cat.sprite_url);

  const stage = state.cat.life_stage;
  const stageLabel = STAGE_LABELS[stage] || stage;
  const stageEl = document.getElementById("cat-life-stage");
  stageEl.textContent = stageLabel;
  document.getElementById("cat-age").textContent = formatAge(state.cat.age_seconds);

  applyStageVisuals(stage);
  document.querySelector(".cat-stage").classList.toggle("dead", isDead);

  if (isDead) {
    const stats = `${state.cat.name} • ${unslug(state.cat.breed)} • lived ${formatLifespan(state.cat.age_seconds)}`;
    document.getElementById("death-stats").textContent = stats;
    // Tap on the rename heading should not open rename when dead.
    document.getElementById("cat-name").classList.remove("hidden");
    document.getElementById("rename-form").classList.add("hidden");
  }

  const asleep = !!state.cat.is_asleep && !isDead;
  document.querySelector(".cat-stage").classList.toggle("sleeping", asleep);
  document.getElementById("cat-sleeping").classList.toggle("hidden", !asleep);
  document.querySelectorAll(".actions .btn").forEach((btn) => {
    btn.toggleAttribute("disabled", asleep || isDead);
  });

  const needsRoot = document.getElementById("needs");
  needsRoot.innerHTML = "";
  for (const key of ["hunger", "thirst", "happiness", "sleepiness", "cleanliness"]) {
    const v = state.cat.needs[key];
    const row = document.createElement("div");
    row.className = "need";
    row.innerHTML = barRow(NEED_LABELS[key], v, NEED_BAR_COLORS[key]);
    needsRoot.appendChild(row);
  }

  renderDetails();
}

export function renderDetails() {
  if (!state.cat) return;
  const facts = document.getElementById("details-facts");
  facts.innerHTML = "";
  const factItems = [
    unslug(state.cat.breed),
    `${state.cat.interaction_count} interactions`,
    `#${state.cat.cat_id.slice(0, 8)}`,
  ];
  for (const text of factItems) {
    const el = document.createElement("span");
    el.className = "details-fact";
    el.textContent = text;
    facts.appendChild(el);
  }

  const root = document.getElementById("personality");
  root.innerHTML = "";
  for (const key of Object.keys(PERSONALITY_LABELS)) {
    const v = state.cat.personality[key];
    const row = document.createElement("div");
    row.className = "need";
    row.innerHTML = barRow(PERSONALITY_LABELS[key], v, "var(--sleep)");
    root.appendChild(row);
  }
}

export function renderShop(data) {
  document.getElementById("shop-balance").textContent = data.wallet.balance;
  const root = document.getElementById("shop-items");
  root.innerHTML = "";
  for (const item of data.shop.items_for_sale) {
    const row = document.createElement("div");
    row.className = "shop-item";
    row.innerHTML = `
      <div class="shop-item-info">
        <div class="shop-item-name">${foodIcon(item.food_type)} ${item.food_type}</div>
        <div class="breed">${item.price} ${ico("coin")}</div>
      </div>
      <button class="shop-item-buy" data-food="${item.food_type}">Buy</button>
    `;
    root.appendChild(row);
  }
  root.querySelectorAll(".shop-item-buy").forEach((btn) => {
    btn.addEventListener("click", () => buyItem(btn.dataset.food));
  });
}

export function renderMe() {
  const nameEl = document.getElementById("me-name");
  if (nameEl && !nameEl.classList.contains("hidden")) {
    nameEl.textContent = state.username || "Profile";
  }
  document.getElementById("me-balance").textContent = state.wallet.balance;
  document.getElementById("inv-count").textContent =
    `${state.inventory.items.length}/${state.inventory.max_capacity}`;
  const grid = document.getElementById("inv-grid");
  grid.innerHTML = "";
  if (state.inventory.items.length === 0) {
    const empty = document.createElement("button");
    empty.type = "button";
    empty.className = "inv-empty";
    empty.textContent = "Empty — buy food from the Shop";
    empty.addEventListener("click", () => switchTab("shop"));
    grid.appendChild(empty);
    return;
  }
  for (const item of state.inventory.items) {
    const cell = document.createElement("div");
    cell.className = "inv-cell";
    cell.title = item.name;
    cell.innerHTML = foodIcon(item.food_type);
    grid.appendChild(cell);
  }
}

export function renderCatsList() {
  const used = state.cats.length;
  const max = state.maxCapacity || 1;
  const cap = document.getElementById("cats-capacity");
  if (cap) cap.textContent = `${used}/${max}`;
  const unlock = document.getElementById("cats-unlock");
  if (unlock) {
    unlock.innerHTML = state.nextUnlock
      ? `${ico("star")} Reach level ${state.nextUnlock.level} to unlock a slot (${state.nextUnlock.capacity} total)`
      : `${ico("star")} All cat slots unlocked`;
  }
  const root = document.getElementById("cats-list");
  if (!root) return;
  root.innerHTML = "";
  for (const c of state.cats) {
    const card = document.createElement("button");
    card.type = "button";
    card.className = "cat-card" + (c.cat_id === state.selectedCatId ? " selected" : "");
    if (c.is_dead) card.classList.add("dead");
    const sprite = el("div", "cat-card-sprite");
    const info = el("div", "cat-card-info");
    info.append(
      el("div", "cat-card-name", c.name),
      el("div", "cat-card-sub", `${unslug(c.breed)} • ${c.mood}`)
    );
    card.append(sprite, info);
    setStaticSprite(sprite, c.sprite_url, 48);
    card.addEventListener("click", () => selectCat(c.cat_id));
    root.appendChild(card);
  }
  if (used < max) {
    const adoptCard = document.createElement("button");
    adoptCard.type = "button";
    adoptCard.className = "cat-card cat-card-adopt";
    adoptCard.innerHTML = `<div class="cat-card-plus">＋</div><div class="cat-card-info"><div class="cat-card-name">Adopt a cat</div><div class="cat-card-sub">${used}/${max} slots used</div></div>`;
    adoptCard.addEventListener("click", adopt);
    root.appendChild(adoptCard);
  }
}

export function renderLevel() {
  const lvl = state.level || { level: 1, xp_into_level: 0, xp_for_next_level: 20 };
  const badge = document.getElementById("cat-level");
  if (badge) badge.textContent = `Lv ${lvl.level}`;
  const meLevel = document.getElementById("me-level");
  if (meLevel) meLevel.textContent = lvl.level;
  const meXp = document.getElementById("me-level-xp");
  if (meXp) meXp.textContent = `${lvl.xp_into_level}/${lvl.xp_for_next_level}`;
  const fill = document.getElementById("me-level-fill");
  if (fill) {
    const span = lvl.xp_for_next_level || 1;
    const pct = Math.max(0, Math.min(100, (lvl.xp_into_level / span) * 100));
    fill.style.width = `${pct}%`;
  }
}

export function renderMemorialList(memorials) {
  const root = document.getElementById("memorial-list");
  root.innerHTML = "";
  if (!memorials || memorials.length === 0) {
    const empty = document.createElement("div");
    empty.className = "memorial-empty";
    empty.textContent =
      "No cats have left yet — your friend is still here with you.";
    root.appendChild(empty);
    return;
  }
  for (const m of memorials) {
    const card = document.createElement("div");
    card.className = "memorial-card";
    const info = document.createElement("div");
    info.append(
      el("div", "memorial-name", m.name),
      el("div", "memorial-sub", `${unslug(m.breed)} • ${unslug(m.cause_of_death)}`)
    );
    const memIcon = el("div", "memorial-icon");
    memIcon.innerHTML = ico("heart");
    card.append(
      memIcon,
      info,
      el("div", "memorial-lifespan", formatLifespan(m.lifespan_seconds))
    );

    const detail = el("div", "memorial-detail hidden");
    const detailRow = (label, value) => {
      const row = el("div", "row");
      row.append(el("span", null, label), el("strong", null, value));
      return row;
    };
    detail.append(
      detailRow("Final stage", STAGE_LABELS[m.final_stage] || m.final_stage),
      detailRow("Born", new Date(m.born_at).toLocaleDateString()),
      detailRow("Passed", new Date(m.died_at).toLocaleDateString()),
      detailRow("Interactions", String(m.interaction_count))
    );
    card.appendChild(detail);
    card.addEventListener("click", () => {
      detail.classList.toggle("hidden");
    });
    root.appendChild(card);
  }
}

function lbRow(entry) {
  const row = el("div", "lb-row" + (entry.is_me ? " me" : ""));
  row.append(
    el("span", "lb-rank", `#${entry.rank}`),
    el("span", "lb-name", entry.is_me ? `${entry.username} (You)` : entry.username),
    el("span", "lb-level", `Lv ${entry.level}`)
  );
  return row;
}

export function renderLeaderboard(
  data,
  { append = false, hasMore = false, seen = null } = {}
) {
  const list = document.getElementById("lb-list");
  if (!list) return;
  const count = document.getElementById("lb-count");
  const more = document.getElementById("lb-more");
  const meBar = document.getElementById("lb-me");
  const entries = data.entries || [];

  if (!append) {
    list.innerHTML = "";
    if (seen) seen.clear();
  }
  if (count) count.textContent = data.total ? `${data.total} players` : "";

  if (!append && entries.length === 0) {
    list.appendChild(el("div", "lb-empty", "No players ranked yet."));
  }
  // Skip ids already shown (offset paging over a live ranking can return a row
  // twice across pages); record what we render so the "you" row isn't duplicated.
  for (const entry of entries) {
    if (seen) {
      if (seen.has(entry.profile_id)) continue;
      seen.add(entry.profile_id);
    }
    list.appendChild(lbRow(entry));
  }
  if (more) more.classList.toggle("hidden", !hasMore);

  // Pin the caller's own row only when it hasn't already been rendered anywhere
  // in the loaded pages.
  if (meBar) {
    const meShown = data.me
      ? seen
        ? seen.has(data.me.profile_id)
        : entries.some((e) => e.is_me)
      : false;
    if (data.me && !meShown) {
      meBar.innerHTML = "";
      meBar.appendChild(lbRow(data.me));
      meBar.classList.remove("hidden");
      if (seen) seen.add(data.me.profile_id);
    } else {
      meBar.classList.add("hidden");
    }
  }
}

export function renderAll() {
  renderCat();
  renderMe();
  renderLevel();
  renderCatsList();
}

// ---------- Tabs ----------
export function switchTab(name) {
  for (const tab of document.querySelectorAll(".tab")) {
    const active = tab.dataset.tab === name;
    tab.classList.toggle("active", active);
    tab.setAttribute("aria-pressed", active ? "true" : "false");
  }
  for (const view of document.querySelectorAll(".view")) {
    view.classList.toggle("hidden", view.dataset.view !== name);
  }
  haptic("selection");
  if (name === "cats") renderCatsList();
  if (name === "shop") loadShop();
  if (name === "planet") loadPlanet();
  if (name === "leaderboard") loadLeaderboard();
  if (name === "me") renderMe();
}

// ---------- Toast ----------
let toastTimer = null;
export function toast(text) {
  const el = document.getElementById("toast");
  el.textContent = text;
  el.classList.remove("hidden");
  if (toastTimer) clearTimeout(toastTimer);
  toastTimer = setTimeout(() => el.classList.add("hidden"), 2600);
}
