import {icon} from './icons.mjs';
// Shared dialog presentation. Native commands remain owned by the caller.
const escape = value => String(value).replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const kinds = ['standard','confirm','success','warning'];

export function dialogHeader(title, kind = 'standard', {titleId = 'dialog-title'} = {}) {
 const tone = kinds.includes(kind) ? kind : 'standard';
 return `<h2 data-kind="${tone}"${titleId ? ` id="${escape(titleId)}"` : ''}>${escape(title)}</h2><button class="dialog-close" type="button" aria-label="Close dialog" data-close>${icon('x')}</button>`;
}

export function restartConfirmationContent() {
 return '<p>You have unsaved settings.</p><p class="dialog-supporting">Choose whether to keep editing, restart without those changes, or save them before restarting.</p><div class="dialog-actions"><button class="button" type="button" data-close>Keep editing</button><button class="button" type="button" data-action="discard-and-restart">Restart without saving</button><button class="button primary" type="button" data-action="save-and-restart">Save changes &amp; restart</button></div>';
}

export function exportCompleteContent({fileName, destination, duration, size}) {
 return `<div class="export-complete"><strong>${escape(fileName)}</strong><p>${escape(destination)}</p><small>${escape(duration)} · ${escape(size)}</small></div><div class="dialog-actions"><button class="button" type="button" data-close>Done</button><button class="button" type="button" data-action="show-export-folder" data-file-name="${escape(fileName)}">Show in folder</button><button class="button primary" type="button" data-action="open-exported-clip" data-file-name="${escape(fileName)}">Open clip</button></div>`;
}
