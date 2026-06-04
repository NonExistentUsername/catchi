// The single client-side state object and its mutators (no rendering here).
export const state = {
  telegram_id: null,
  username: "",
  cats: [],
  selectedCatId: null,
  cat: null, // the currently-selected cat (derived from cats + selectedCatId)
  maxCapacity: 1,
  nextUnlock: null,
  wallet: { balance: 0 },
  inventory: { items: [], max_capacity: 10 },
  level: { level: 1, total_xp: 0, xp_into_level: 0, xp_for_next_level: 20 },
};

export function applyMeData(data) {
  state.telegram_id = data.telegram_id;
  if (data.username != null) state.username = data.username;
  state.cats = data.cats || [];
  state.maxCapacity = data.max_cat_capacity || 1;
  state.nextUnlock = data.next_unlock || null;
  state.wallet = data.wallet;
  state.inventory = data.inventory;
  state.level = data.level;
  // Keep the current selection if it still exists; otherwise default to the
  // first cat. `state.cat` is the resolved selected cat for the detail view.
  let selected = state.cats.find((c) => c.cat_id === state.selectedCatId);
  if (!selected) selected = state.cats[0] || null;
  state.selectedCatId = selected ? selected.cat_id : null;
  state.cat = selected;
}

export function upsertCat(cat) {
  const i = state.cats.findIndex((c) => c.cat_id === cat.cat_id);
  if (i >= 0) state.cats[i] = cat;
  else state.cats.push(cat);
  if (cat.cat_id === state.selectedCatId) state.cat = cat;
}
