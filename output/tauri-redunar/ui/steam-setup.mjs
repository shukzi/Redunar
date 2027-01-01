import {icon} from './icons.mjs';
import {copyButtonContent} from './copy-feedback.mjs';
const escape = value => String(value).replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const requests = new WeakMap();

export function steamSetupPanel() {
  return `<section class="steam-setup-card" aria-labelledby="steam-setup-title"><h3 id="steam-setup-title">Play from Steam</h3>
    <div data-steam-setup-content><div class="steam-configured-row" role="status">
      <div class="steam-checking"><span class="steam-configured-check" aria-hidden="true">${icon('pending')}</span>
      <span class="steam-configured-copy"><strong>Checking Steam setup…</strong><span aria-hidden="true">&nbsp;</span></span></div>
    </div></div></section>`;
}

const retry = '<button class="button steam-setup-retry" type="button" data-action="check-steam-setup">Check again</button>';

function setupContent(setup, compact) {
  if (!setup.available) return `<p class="steam-setup-status">Steam setup is unavailable</p><p>${escape(setup.status)}</p>${retry}`;
  const configured = setup.configured === true;
  const missing = setup.configuration_state === 'not-configured';
  const running = setup.configuration_state === 'steam-running';
  const options = escape(setup.launch_options || '');
  const instruction = !missing ? '<p>Check Launch Options in Steam. Only paste this command if the field is empty.</p>' : '<p>Paste this into the Launch Options for this game in Steam. Then press Play.</p>';
  const field = options ? `<div class="steam-options-field">
    <textarea id="steam-launch-options" aria-label="Steam Launch Options" rows="2" readonly spellcheck="false">${options}</textarea>
    <button class="button${configured?'':' primary'}" type="button" aria-label="Copy" data-copy-steam-options="${options}">${copyButtonContent(false)}</button>
  </div>` : '';
  if (compact && field && (missing || running)) {
    return `<p>Steam → Properties → General → Launch Options</p>${field}<p>Only paste this command if Launch Options is empty.</p>`;
  }
  if (field && (configured || missing || running)) {
    // While Steam runs, the option on disk can differ from the one in use.
    const [state, title, hint] = configured
      ? ['configured', 'Steam launch option found', 'Start this game in Steam or Redunar.']
      : missing
        ? ['missing', 'Steam launch option missing', 'Add it to show in-game metrics.']
        : ['running', 'Check Steam launch options', 'Use this option to show in-game metrics.'];
    return `<div class="steam-configured-row" data-steam-${state}>
      <details class="steam-configured-details">
        <summary aria-label="${title}. Launch options">
          <span class="steam-configured-check" aria-hidden="true">${icon(configured?'success':'info')}</span>
          <span class="steam-configured-copy"><strong>${title}</strong><span>${hint}</span></span>
          <span class="steam-configured-toggle"><span>Launch options</span>${icon('chevron-down')}</span>
        </summary>
        <div class="steam-configured-options">
          ${configured?'<label for="steam-launch-options">Saved launch option</label>':instruction}
          ${field}
        </div>
      </details>
    </div>`;
  }
  if (!field) return `<p class="steam-setup-status">Steam launch option is unavailable</p>${retry}`;
  return `${instruction}${field}<div class="steam-setup-notice"><p class="steam-setup-status">Steam setup needs attention</p><p>${escape(setup.status)}</p>${retry}</div>`;
}

// Keep late checks scoped to the panel that requested them. Never replace the
// game/profile workspace or let an earlier retry overwrite newer evidence.
export async function refreshSteamSetup(panel, gameId, call) {
  if (!panel) return;
  const request = {markup:requests.get(panel)?.markup};
  requests.set(panel, request);
  const content = panel.querySelector('[data-steam-setup-content]');
  const button = panel.querySelector('[data-action="check-steam-setup"]');
  const update = markup => {
    if (!panel.isConnected || panel.closest?.('dialog:not([open])') || requests.get(panel) !== request || request.markup === markup) return;
    content.innerHTML = markup;
    request.markup = markup;
  };
  if (button) button.disabled = true;
  try {
    const setup = await call('steam_setup_status', {gameId});
    update(setupContent(setup,panel.hasAttribute?.('data-compact')));
  } catch (error) {
    const note = error instanceof Error ? error.message : String(error);
    update(`<p class="steam-setup-status">Redunar cannot check Steam setup.</p><p>${escape(note)}</p>${retry}`);
  } finally {
    if (panel.isConnected && requests.get(panel) === request) {
      const retryButton = panel.querySelector('[data-action="check-steam-setup"]');
      if (retryButton) retryButton.disabled = false;
    }
  }
}

export async function copySteamOption(field,status){
 try{
  if(navigator.clipboard?.writeText)await navigator.clipboard.writeText(field.value);
  else{
   field.select();
   if(!field.ownerDocument.execCommand('copy'))throw Error();
  }
  status.textContent='Launch option copied.';
  return true;
 }catch{
  status.textContent='Couldn’t copy the launch option. Select the command and copy it manually.';
  if(field.isConnected&&!field.closest('dialog:not([open])'))field.select();
  return false;
 }
}
