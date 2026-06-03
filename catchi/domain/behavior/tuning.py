"""Tuning constants for the InteractionResolver.

Every magic number used by the behavior system lives here with a rationale
docstring. Tune by editing values; never inline a number in policy or
derivation code.

Docstring convention per constant:
- First line: short description.
- "Represents:" what the number physically/conceptually means.
- "Plausible range:" the interval a tuner should stay within.
- "Increase →" / "Decrease →" behavioral effects.
- "Default reasoning:" why the committed default was chosen.
"""

# ---------------------------------------------------------------------------
# Memory / decay (used by memory.py)
# ---------------------------------------------------------------------------

BOND_HALFLIFE_S: float = 3600.0
"""Half-life (seconds) of positive reactions in bond accumulation.

Represents: how long a single positive interaction keeps influencing bond.
Plausible range: 600..14400 (10 min .. 4 hours).
Increase → cats remember kindness longer; feel more loyal.
Decrease → cats "forget" quickly; each session starts near-neutral.
Default reasoning: 1 hour matches typical pet-session cadence. A cat petted
during a morning routine should still be bonded during evening routine, but
a single pet yesterday shouldn't overwhelm today's context.
"""

WARINESS_HALFLIFE_S: float = 900.0
"""Half-life (seconds) of negative reactions in wariness accumulation.

Represents: how long a single negative outcome keeps influencing wariness.
Plausible range: 300..3600 (5 min .. 1 hour).
Increase → holds grudges longer; harder to recover from bad runs.
Decrease → forgives fast; may feel emotionally shallow.
Default reasoning: 15 minutes — short enough that an "apology streak"
visibly heals within one session, long enough to carry a cooldown across
multiple interactions.
"""

FATIGUE_HALFLIFE_S: float = 600.0
"""Half-life (seconds) of the repetition-fatigue decay.

Represents: how long a specific interaction type stays "too recent" to repeat.
Plausible range: 120..1800 (2 min .. 30 min).
Increase → cats tolerate repeated brushing/petting over longer windows.
Decrease → cats reset tolerance faster; more permissive mid-session.
Default reasoning: 10 minutes captures "you just did this" without
extending past normal session boundaries.
"""

NEGATIVITY_BIAS: float = 1.3
"""Multiplier applied when accumulating negative valence.

Represents: the asymmetry between positive and negative events — negatives
weigh more psychologically (a well-documented bias in animals).
Plausible range: 1.0..2.0.
Increase → bad experiences dominate; resilient cats become rare.
Decrease → even-handed treatment; "pet abuse" is too easily forgiven.
Default reasoning: 1.3× keeps asymmetry visible without making the cat
feel inconsolable.
"""

BOND_SATURATION_SCALE: float = 3.0
"""Scale for the 1 - exp(-x/scale) saturation on bond accumulation.

Represents: how many "equivalent positive reactions" are needed before
bond begins to saturate toward 1.0.
Plausible range: 1.0..8.0.
Increase → more positive events required before maxing out; ceiling feels
earned.
Decrease → bond maxes quickly; easy mode.
Default reasoning: 3 positive outcomes push bond to ~0.63; 6 to ~0.86.
Feels earnable but not trivial.
"""

WARINESS_SATURATION_SCALE: float = 2.0
"""Scale for the 1 - exp(-x/scale) saturation on wariness accumulation.

Represents: how many negative events saturate wariness.
Plausible range: 1.0..5.0.
Increase → many bad events required to max wariness.
Decrease → a single scratch nearly maxes wariness; hair-trigger cat.
Default reasoning: lower than bond's scale so wariness climbs faster than
bond — consistent with NEGATIVITY_BIAS philosophy.
"""

COOLDOWN_WINDOW_S: float = 60.0
"""Window (seconds) after a bite/scratch during which wariness is bumped.

Represents: the "on edge" period immediately following aggression.
Plausible range: 15..300.
Increase → cats stay twitchy longer after biting.
Decrease → instant-reset feel; less natural.
Default reasoning: 1 minute matches the emotional half-life of an
unpleasant event and feels right to players.
"""

COOLDOWN_BUMP: float = 0.25
"""Amount of wariness added (clipped to 1.0) during the aggression cooldown.

Represents: how visibly elevated wariness becomes right after aggression.
Plausible range: 0.1..0.5.
Increase → post-bite cats are nearly unapproachable for COOLDOWN_WINDOW_S.
Decrease → cooldown is barely noticeable.
Default reasoning: 0.25 moves a mid-wariness cat into the "clearly edgy"
band without locking it there permanently.
"""

RECOVERY_SCALE: float = 0.2
"""Bond-gain amplification after a negative streak.

Represents: how much extra bond credit a positive reaction gets when
recovering from a run of negatives.
Plausible range: 0.0..0.5.
Increase → cats are quick to forgive once the user backs off.
Decrease → recovery is linear; bad runs permanently stain the relationship.
Default reasoning: 0.2 gives a gentle "apology bonus" — player-visible but
not gamable.
"""

FATIGUE_SOFT_CAP: float = 3.0
"""Decayed-repetition count at which fatigue saturates to 1.0.

Represents: how many "recent" repetitions saturate the fatigue signal.
Plausible range: 1.0..6.0.
Increase → cats tolerate more repetitions before fatigue maxes.
Decrease → fatigue kicks in after one or two actions; very pushy cats.
Default reasoning: 3 feels like "three-strikes-and-you're-out".
"""

# ---------------------------------------------------------------------------
# State derivation (used by state.py)
# ---------------------------------------------------------------------------

TOLERANCE_BASE: float = 0.2
"""Baseline floor on tolerance before personality/needs/memory contribute."""

TOLERANCE_FROM_SOCIABILITY: float = 0.6
"""How much human_sociability raises tolerance. Range 0..1."""

TOLERANCE_FROM_FEARFULNESS: float = 0.4
"""How much fearfulness drags tolerance down. Range 0..1."""

TOLERANCE_FROM_HAPPINESS: float = 0.3
"""How much needs.happiness raises tolerance. Range 0..1."""

TOLERANCE_FROM_WARINESS: float = 0.6
"""How much memory.wariness drags tolerance down. Range 0..1."""

AROUSAL_BASE: float = 0.2
"""Baseline arousal before contributions."""

AROUSAL_FROM_HUNGER: float = 0.4
"""How much hunger urgency (1 - hunger) raises arousal."""

AROUSAL_FROM_LOW_HAPPINESS: float = 0.3
"""How much (1 - happiness) raises arousal."""

AROUSAL_FROM_PLAYFULNESS: float = 0.3
"""How much playfulness raises arousal."""

AROUSAL_FROM_FEARFULNESS: float = 0.2
"""How much fearfulness raises arousal (startle-prone cats)."""

# ---------------------------------------------------------------------------
# Mood classification (used by state.py)
# ---------------------------------------------------------------------------

MOOD_AGGRESSIVE_WARINESS_THRESHOLD: float = 0.6
MOOD_AGGRESSIVE_AGGRESSION_THRESHOLD: float = 0.5
MOOD_SCARED_TOLERANCE_MAX: float = 0.35
MOOD_SCARED_AROUSAL_MIN: float = 0.6
MOOD_GRUMPY_TOLERANCE_MAX: float = 0.4
MOOD_NEEDY_TOLERANCE_MIN: float = 0.6
MOOD_NEEDY_AROUSAL_MIN: float = 0.6
MOOD_CONTENT_TOLERANCE_MIN: float = 0.6
MOOD_CONTENT_WARINESS_MAX: float = 0.3

# ---------------------------------------------------------------------------
# Pet policy (used by policies/pet.py)
# ---------------------------------------------------------------------------

PET_P_ACCEPT_STEEPNESS: float = 6.0
"""Multiplier applied inside the sigmoid for pet p_accept. Higher = sharper cliffs."""

PET_FATIGUE_PENALTY: float = 0.5
"""How much fatigue drags p_accept for Pet."""

PET_DURATION_TOLERANCE_S: float = 30.0
"""Duration threshold (seconds) at which a pet starts to feel 'long'."""

PET_DURATION_DRAG: float = 0.2
"""How much long-duration petting drags p_accept."""

PET_CHANNEL_VAL_WEIGHT: float = 0.3
"""How much the per-channel valence for Pet affects p_accept (positive valence raises)."""

PET_BASE_HAPPINESS_MEAN: float = 0.3
"""Mean happiness_increase for an accepted Pet at zero bond."""

PET_BOND_HAPPINESS_WEIGHT: float = 0.5
"""Additional happiness_increase at full bond."""

PET_HAPPINESS_NOISE_SIGMA: float = 0.08
"""Std-dev of the intensity gaussian."""

PET_REFUSE_HAPPINESS_BASE: float = 0.05
"""Minimum happiness_decrease on any refusal."""

PET_REFUSE_WARINESS_WEIGHT: float = 0.3
"""Wariness's contribution to refusal sting."""

PET_REFUSE_INTOLERANCE_WEIGHT: float = 0.2
"""(1 - tolerance)'s contribution to refusal sting."""

# ---------------------------------------------------------------------------
# Feed policy (used by policies/feed.py)
# ---------------------------------------------------------------------------

FEED_P_ACCEPT_STEEPNESS: float = 8.0
FEED_TOLERANCE_WEIGHT: float = 0.3
FEED_HUNGER_WEIGHT: float = 0.7
"""Hunger urgency dominates Feed acceptance — cats eat even when grumpy."""
FEED_BASELINE: float = 0.5
"""Subtracted from the score so the sigmoid centers at a meaningful threshold.
At 0.5 a fully-fed average cat has p_accept ≈ 0.05, keeping the
'nearly always refuses' property robust at 1000 seeds."""

FEED_AMOUNT_NOISE_SIGMA: float = 0.06
FEED_AMOUNT_MIN: float = 0.01
"""Fed.amount must be > 0, so clip to at least this."""

# ---------------------------------------------------------------------------
# Water policy (used by policies/water.py)
# ---------------------------------------------------------------------------

WATER_P_ACCEPT_STEEPNESS: float = 8.0
WATER_TOLERANCE_WEIGHT: float = 0.3
WATER_THIRST_WEIGHT: float = 0.7
"""Thirst urgency dominates Water acceptance — cats drink even when grumpy."""
WATER_BASELINE: float = 0.5
"""Subtracted from the score so the sigmoid centers at a meaningful threshold.
At 0.5 a fully-hydrated average cat has p_accept ≈ 0.05."""

WATER_AMOUNT_NOISE_SIGMA: float = 0.06
WATER_AMOUNT_MIN: float = 0.01
"""GotWater.amount must be > 0, so clip to at least this."""

# ---------------------------------------------------------------------------
# Play policy (used by policies/play.py)
# ---------------------------------------------------------------------------

PLAY_P_ACCEPT_STEEPNESS: float = 6.0
PLAY_TOLERANCE_WEIGHT: float = 0.4
PLAY_AROUSAL_WEIGHT: float = 0.6
PLAY_FATIGUE_PENALTY: float = 0.5
PLAY_CHANNEL_VAL_WEIGHT: float = 0.3
PLAY_BASELINE: float = 0.5

PLAY_HAPPINESS_BASE_MEAN: float = 0.3
PLAY_HAPPINESS_AROUSAL_WEIGHT: float = 0.4
PLAY_HAPPINESS_NOISE_SIGMA: float = 0.08

PLAY_REFUSE_HAPPINESS_MEAN: float = 0.1
PLAY_REFUSE_HAPPINESS_NOISE_SIGMA: float = 0.05

# ---------------------------------------------------------------------------
# Brush policy (used by policies/brush.py)
# ---------------------------------------------------------------------------

BRUSH_P_ACCEPT_STEEPNESS: float = 6.0
BRUSH_TOLERANCE_WEIGHT: float = 0.3
BRUSH_DIRTY_WEIGHT: float = 0.5
"""How much low-cleanliness (= dirty) raises p_accept."""
BRUSH_GROOMING_WEIGHT: float = 0.2
"""How much personality.grooming raises p_accept."""
BRUSH_FATIGUE_PENALTY: float = 1.5
"""Brushing fatigues fastest — cats hate repeated brushing.

Raised from 0.7 to 1.5 so that full fatigue (term=1.0) always outweighs
a saturated positive channel_valence contribution (~1.09 at 5 recent brushes
with weight 0.3).  Ensures the 'tired cat refuses more' invariant holds.
"""
BRUSH_CHANNEL_VAL_WEIGHT: float = 0.3
BRUSH_BASELINE: float = 0.5

BRUSH_CLEAN_GAIN_BASE: float = 0.2
BRUSH_CLEAN_GAIN_DIRTY_WEIGHT: float = 0.5
"""A very dirty cat gains much more cleanliness per brush."""
BRUSH_HAPPINESS_BASE: float = 0.15
BRUSH_HAPPINESS_BOND_WEIGHT: float = 0.25
BRUSH_NOISE_SIGMA: float = 0.06

BRUSH_REFUSE_CLEAN_DROP_MEAN: float = 0.05
BRUSH_REFUSE_HAPPINESS_MEAN: float = 0.1
BRUSH_REFUSE_NOISE_SIGMA: float = 0.04
