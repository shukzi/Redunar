import {FPS_ONLY, panelPreset, selectOverlayLayout, selectedOverlayLayout} from './overlay-layout.mjs';
import {overrideDraftKeys as keys, draftFieldChanged} from './native-data.mjs';

// Catalog writes return every game. Merge saved data without treating an
// unrelated entry's pending profile as if the user had discarded it.
export function mergeGameDrafts(saved, current, baselines, committedId = null) {
  const previous = new Map(current.map(game => [game.id, game]));
  return saved.map(game => {
    const old = previous.get(game.id);
    const dirty = old && game.id !== committedId
      ? keys.filter(key => Object.hasOwn(old.overrides||{},key)!==Object.hasOwn(baselines.get(game.id)||{},key)||draftFieldChanged(old.overrides,baselines.get(game.id),key)) : [];
    const merged = {...game, overrides: {...game.overrides}, savedRevision: game.revision};
    for (const key of dirty) {
      if (Object.hasOwn(old.overrides, key)) merged.overrides[key] = old.overrides[key];
      else delete merged.overrides[key];
    }
    // A concurrent profile writer must still trigger the native conflict check.
    if (dirty.length) merged.revision = old.revision;
    return merged;
  });
}

// A manual revert restores the saved source as well as its displayed value.
// An inherited setting must not become a frozen copy of the Global default.
export function setGameDraftField(overrides, saved, inherited, key, value) {
  const baseline = Object.hasOwn(saved || {}, key) ? saved : inherited;
  if (draftFieldChanged({[key]: value}, baseline, key)) overrides[key] = value;
  else if (Object.hasOwn(saved || {}, key)) overrides[key] = structuredClone(saved[key]);
  else delete overrides[key];
}

// FPS only is stored as a preset. Keep the panel preset's source while it is hidden.
export function setGameDraftLayout(overrides, saved, inherited, layout, previousPreset) {
  const before = {...inherited, ...overrides};
  if (layout === selectedOverlayLayout(before)) return previousPreset;
  const next = {...before};
  if (layout === FPS_ONLY) previousPreset = overrides.preset;
  selectOverlayLayout(next, layout, previousPreset ?? panelPreset(inherited));
  if (layout === FPS_ONLY && (saved?.preset ?? inherited.preset) === FPS_ONLY) {
    next.layout = saved?.layout ?? inherited.layout;
  }
  if (next.layout !== before.layout) setGameDraftField(overrides, saved, inherited, 'layout', next.layout);
  if (next.preset !== before.preset) {
    if (layout !== FPS_ONLY && previousPreset === undefined && next.preset === inherited.preset) delete overrides.preset;
    else setGameDraftField(overrides, saved, inherited, 'preset', next.preset);
  }
  return previousPreset;
}
