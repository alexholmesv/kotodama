/* im-slideover.js — Improvazilla
   ─────────────────────────────────────────────────────────────
   Shared open/close logic for the .im-slideover right-edge panel
   pattern (see static/css/components.css). Originally written
   inline inside admin.html's "show_roster" branch for the Add
   Performer drawer (2026-11-07); pulled out into this global,
   page-wide script (2026-11-08) so every CRUD entry point across
   the vessel -- Add Performer, Add Show, and any future one -- can
   open/close the same way, instead of each admin.html branch (or
   future template) needing its own copy-pasted version.

   Usage: give any trigger `onclick="openModal('modal-id')"` and
   the panel itself `onclick="closeModal('modal-id')"` on its
   overlay / cancel button / × button. The panel markup must be
   `<div id="modal-id" class="im-slideover hidden"> ... <div
   class="im-slideover-inner">...</div></div>`.
   ───────────────────────────────────────────────────────────── */

function openModal(id) {
  const el = document.getElementById(id);
  if (!el) return;
  // Portal to <body>: base.html's content column is wrapped in a
  // `relative z-10` div, which caps every z-index inside it below
  // the fixed header's z-50 at the root stacking context -- so a
  // slide-over nested in there can never visually sit above the
  // header no matter its own z-index. Moving it to be a direct
  // child of <body> (its fixed positioning doesn't depend on its
  // DOM parent) escapes that capped context.
  if (el.parentElement !== document.body) document.body.appendChild(el);
  el.classList.remove('hidden');
  requestAnimationFrame(() => requestAnimationFrame(() => el.classList.add('open')));
  document.body.style.overflow = 'hidden';
  if (typeof ndWizardOnOpen === 'function') ndWizardOnOpen(id);
}

function closeModal(id) {
  if (typeof ndWizardOnClose === 'function') ndWizardOnClose(id);
  const el = document.getElementById(id);
  if (!el) return;
  el.classList.remove('open');
  const inner = el.querySelector('.im-slideover-inner');
  if (inner) {
    const done = () => { el.classList.add('hidden'); inner.removeEventListener('transitionend', done); };
    inner.addEventListener('transitionend', done);
  } else {
    el.classList.add('hidden');
  }
  document.body.style.overflow = '';
}

/* Esc closes the top-most open slide-over, otherwise the inbox panel (2026-11-09). */
document.addEventListener('keydown', function (e) {
  if (e.key !== 'Escape') return;
  const open = document.querySelectorAll('.im-slideover.open');
  if (open.length) { closeModal(open[open.length - 1].id); return; }
  const backdrop = document.getElementById('inbox-backdrop');
  if (backdrop && !backdrop.classList.contains('hidden') && typeof inboxClose === 'function') inboxClose();
});
