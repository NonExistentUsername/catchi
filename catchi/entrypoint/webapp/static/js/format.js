// Pure presentation helpers + static label/emoji/text maps. No app state.

export const pct = (v) => `${Math.round(v * 100)}%`;
export const unslug = (s) => (s || "").replace(/_/g, " ");

// Inline pixel icon (monochrome PNG mask, tinted via CSS `color`).
// `extra` adds classes (e.g. size modifiers). Returns HTML string.
export function ico(name, extra = "") {
  return `<span class="ico ${extra}" style="--icon:url(/static/ui/icons/${name}.png)"></span>`;
}

// Food type -> pixel icon name (fallback to a generic bowl).
export const FOOD_ICONS = {
  apple: "apple",
  banana: "banana",
  chicken: "chicken",
  beef: "beef",
  fish: "fish",
  cookies: "cookies",
  cake: "cake",
};
export const foodIcon = (type) => ico(FOOD_ICONS[type] || "bowl");

// Markup for one label/bar/value row (shared by needs and personality).
// `barColor` is a CSS color/var (e.g. "var(--happy)") for the fill.
export function barRow(label, value, barColor = "var(--accent)") {
  return `
    <span class="need-label">${label}</span>
    <div class="pixel-bar"><div class="fill" style="width:${pct(value)};--bar-color:${barColor}"></div></div>
    <span class="need-value num">${pct(value)}</span>
  `;
}

// Per-need fill colors (keys match CatView.needs).
export const NEED_BAR_COLORS = {
  hunger: "var(--hunger)",
  thirst: "var(--thirst)",
  happiness: "var(--happy)",
  sleepiness: "var(--sleep)",
  cleanliness: "var(--clean)",
};

export function formatAge(seconds) {
  if (!seconds || seconds < 0) return "0d";
  const days = seconds / 86400;
  if (days < 1) {
    const hours = Math.max(1, Math.floor(seconds / 3600));
    return `${hours}h`;
  }
  if (days < 14) return `${Math.floor(days)}d`;
  const weeks = Math.floor(days / 7);
  if (weeks < 12) return `${weeks}w`;
  return `${Math.floor(days / 30)}mo`;
}

export function formatLifespan(seconds) {
  if (!seconds || seconds <= 0) return "0d";
  const days = seconds / 86400;
  return `${days.toFixed(1)}d`;
}

const REACTION_TEXT = {
  Fed: (name, r) => `${name} eats happily (+${pct(r.amount)} hunger)`,
  CatRefusedFood: (name) => `${name} sniffs the food and walks away.`,
  GotWater: (name, r) => `${name} laps up water (+${pct(r.amount)})`,
  CatRefusedWater: (name) => `${name} ignores the bowl.`,
  Petted: (name, r) => `${name} purrs (+${pct(r.happiness_increase)})`,
  CatRefusedPetting: (name) => `${name} pulls away.`,
  CatBites: (name) => `${name} bites you!`,
  CatScratches: (name) => `${name} scratches you!`,
  Played: (name, r) => `${name} pounces! (+${pct(r.happiness_increase)})`,
  CatRefusedPlay: (name) => `${name} isn't in the mood to play.`,
  Brushed: (name, r) =>
    `${name} feels fresh (+${pct(r.cleanliness_increase)} clean, +${pct(r.happiness_increase)})`,
  CatRefusedBrushing: (name) => `${name} dodges the brush.`,
};

const ERROR_TEXT = {
  insufficient_balance: "Not enough coins",
  inventory_full: "Inventory is full — feed your cat to free space",
  item_not_found: "That food is gone",
  no_cat: "Adopt a cat first",
  item_unavailable: "That item is gone — refreshing shop",
  food_id_required: "Pick a food first",
  cat_asleep: "Shh — your cat is sleeping",
  cat_dead: "Your cat has gone to the Cat Planet",
};

export const STAGE_LABELS = {
  kitten: "Kitten",
  adolescent: "Adolescent",
  adult: "Adult",
  mature: "Mature",
  senior: "Senior",
};

export const NEED_LABELS = {
  happiness: "Happiness",
  hunger: "Hunger",
  thirst: "Thirst",
  cleanliness: "Cleanliness",
  sleepiness: "Sleepiness",
};

export const PERSONALITY_LABELS = {
  playfulness: "Playfulness",
  human_sociability: "Human sociability",
  cat_sociability: "Cat sociability",
  grooming: "Grooming",
  aggression: "Aggression",
  fearfulness: "Fearfulness",
  litterbox_tendency: "Litterbox habit",
};

export const STAGE_CLASSES = [
  "stage-kitten",
  "stage-adolescent",
  "stage-adult",
  "stage-mature",
  "stage-senior",
];

export function reactionToText(name, reaction) {
  const fn = REACTION_TEXT[reaction.type];
  return fn ? fn(name, reaction) : `${name} reacts.`;
}

export function translateError(err) {
  if (!err) return "Something went wrong";
  return ERROR_TEXT[err.detail] || err.detail || err.message || "Error";
}
