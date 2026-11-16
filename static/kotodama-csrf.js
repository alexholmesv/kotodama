/* Kotodama CSRF client (MASTER_PLAN 13.1). Injected into HTML by shared_backend/utils/csrf_guard.py.
 * Adds the session's CSRF token to every same-origin state-changing request so individual
 * templates never handle it: fetch(), XMLHttpRequest and POST <form>s (incl. form.submit()). */
(function () {
  'use strict';
  var meta = document.querySelector('meta[name="csrf-token"]');
  if (!meta) { return; }
  var TOKEN = meta.getAttribute('content');
  var HEADER = 'X-CSRFToken';
  var FIELD = 'csrf_token';
  var SAFE = /^(GET|HEAD|OPTIONS|TRACE)$/i;

  function sameOrigin(url) {
    try { return new URL(url, window.location.href).origin === window.location.origin; }
    catch (e) { return false; }
  }

  if (window.fetch) {
    var nativeFetch = window.fetch;
    window.fetch = function (input, init) {
      var isRequest = typeof Request !== 'undefined' && input instanceof Request;
      var method = (init && init.method) || (isRequest && input.method) || 'GET';
      var url = isRequest ? input.url : String(input);
      if (!SAFE.test(method) && sameOrigin(url)) {
        init = init || {};
        var headers = new Headers(init.headers || (isRequest ? input.headers : undefined));
        if (!headers.has(HEADER)) { headers.set(HEADER, TOKEN); }
        init.headers = headers;
      }
      return nativeFetch.call(this, input, init);
    };
  }

  var nativeOpen = XMLHttpRequest.prototype.open;
  var nativeSend = XMLHttpRequest.prototype.send;
  XMLHttpRequest.prototype.open = function (method, url) {
    this._kotoCsrf = !SAFE.test(method) && sameOrigin(url);
    return nativeOpen.apply(this, arguments);
  };
  XMLHttpRequest.prototype.send = function () {
    if (this._kotoCsrf) { this.setRequestHeader(HEADER, TOKEN); }
    return nativeSend.apply(this, arguments);
  };

  function addField(form) {
    if (!/^post$/i.test(form.method) || !sameOrigin(form.action)) { return; }
    if (form.querySelector('input[name="' + FIELD + '"]')) { return; }
    var input = document.createElement('input');
    input.type = 'hidden';
    input.name = FIELD;
    input.value = TOKEN;
    form.appendChild(input);
  }

  document.addEventListener('submit', function (event) { addField(event.target); }, true);
  var nativeSubmit = HTMLFormElement.prototype.submit;
  HTMLFormElement.prototype.submit = function () { addField(this); return nativeSubmit.call(this); };
})();
