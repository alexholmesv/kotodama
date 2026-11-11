/* im-dialog.js — Improvazilla
 * App-native replacements for window.confirm / window.alert.
 *   const yes = await imConfirm({ title, message, okLabel, cancelLabel, danger });  // true | false
 *   await imAlert({ title, message, okLabel });
 * Plain strings also work: imConfirm('Sure?'), imAlert('Oops').
 * Esc / backdrop click = cancel. Focus is moved into the dialog and restored afterwards.
 * Text is always set with textContent (messages can contain user-entered names).
 */
(function () {
  function build(opts, withCancel) {
    return new Promise(function (resolve) {
      const o = typeof opts === 'string' ? { message: opts } : (opts || {});
      const prev = document.activeElement;
      const overlay = document.createElement('div');
      overlay.className = 'im-dialog-overlay';
      const box = document.createElement('div');
      box.className = 'im-dialog';
      box.setAttribute('role', withCancel ? 'alertdialog' : 'dialog');
      box.setAttribute('aria-modal', 'true');
      const title = document.createElement('h3');
      title.className = 'im-dialog-title';
      title.id = 'im-dialog-title-' + Date.now();
      title.textContent = o.title || (withCancel ? 'Hold on a sec' : 'Heads up');
      box.setAttribute('aria-labelledby', title.id);
      box.appendChild(title);
      if (o.message) {
        const msg = document.createElement('p');
        msg.className = 'im-dialog-msg';
        msg.textContent = o.message;
        box.appendChild(msg);
      }
      const row = document.createElement('div');
      row.className = 'im-dialog-actions';
      let cancelBtn = null;
      if (withCancel) {
        cancelBtn = document.createElement('button');
        cancelBtn.type = 'button';
        cancelBtn.className = 'im-btn-outline';
        cancelBtn.textContent = o.cancelLabel || 'Never mind';
        row.appendChild(cancelBtn);
      }
      const okBtn = document.createElement('button');
      okBtn.type = 'button';
      okBtn.className = o.danger ? 'im-btn-danger' : 'im-btn-primary';
      okBtn.textContent = o.okLabel || (withCancel ? 'Yes, and…' : 'Got it');
      row.appendChild(okBtn);
      box.appendChild(row);
      overlay.appendChild(box);
      document.body.appendChild(overlay);

      function close(result) {
        document.removeEventListener('keydown', onKey, true);
        overlay.remove();
        if (prev && prev.focus) { try { prev.focus(); } catch (e) { /* element gone */ } }
        resolve(result);
      }
      function onKey(ev) {
        if (ev.key === 'Escape') { ev.preventDefault(); ev.stopPropagation(); close(false); }
        else if (ev.key === 'Tab') {  // keep focus inside the dialog
          const items = box.querySelectorAll('button');
          const first = items[0], last = items[items.length - 1];
          if (ev.shiftKey && document.activeElement === first) { ev.preventDefault(); last.focus(); }
          else if (!ev.shiftKey && document.activeElement === last) { ev.preventDefault(); first.focus(); }
        }
      }
      document.addEventListener('keydown', onKey, true);
      overlay.addEventListener('mousedown', function (ev) { if (ev.target === overlay) close(false); });
      okBtn.addEventListener('click', function () { close(true); });
      if (cancelBtn) cancelBtn.addEventListener('click', function () { close(false); });
      (o.danger && cancelBtn ? cancelBtn : okBtn).focus();  // danger: default focus is the safe choice
    });
  }
  window.imConfirm = function (opts) { return build(opts, true); };
  window.imAlert = function (opts) { return build(opts, false).then(function () { return undefined; }); };
})();
