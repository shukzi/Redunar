export function canRetryShortcuts(status, savedBindings) {
  return ['Inactive','Unavailable','Denied'].includes(status?.state)
    && savedBindings.some(binding=>typeof binding==='string' && binding.trim());
}

export function capturedShortcut(event) {
  const {key}=event;
  if (['Control','Alt','Shift','Meta'].includes(key)) return null;
  if (key==='Backspace'||key==='Delete') return '';
  const main=key===' '?'Space':/^[a-z0-9]$/i.test(key)?key.toUpperCase():key;
  if (!/^(?:[A-Z0-9]|F(?:[1-9]|1[0-2])|Space|Tab|Enter)$/.test(main))
    throw Error('Use a letter, digit, F1–F12, Tab, Enter or Space.');
  return [event.ctrlKey&&'Ctrl',event.altKey&&'Alt',event.shiftKey&&'Shift',event.metaKey&&'Super',main].filter(Boolean).join('+');
}

export function installShortcutCapture(report) {
  const selector='[data-shortcut],[data-game-shortcut]';
  let listening=null, previous='';
  function finish(value=previous) {
    if(!listening)return;
    listening.value=value;
    listening.removeAttribute('data-listening');
    listening=null;
  }
  function start(input) {
    if(!input||input.disabled||listening===input)return;
    finish();
    previous=input.value;
    listening=input;
    input.dataset.listening='true';
    input.value='Press a key…';
  }
  document.addEventListener('click',event=>start(event.target.closest(selector)),true);
  document.addEventListener('focusout',event=>{if(event.target===listening)finish();},true);
  document.addEventListener('keydown',event=>{
    const input=event.target.closest(selector);
    if(!input)return;
    if(input!==listening){
      if(event.key!=='Enter'||event.repeat)return;
      event.preventDefault();event.stopImmediatePropagation();start(input);return;
    }
    event.preventDefault();event.stopImmediatePropagation();
    if(event.key==='Escape'||input.disabled){finish();return;}
    if(event.repeat)return;
    try {
      const value=capturedShortcut(event);
      if(value===null)return;
      finish(value);
      input.dispatchEvent(new Event('input',{bubbles:true}));
    } catch(error) {report(error);}
  },true);
}
