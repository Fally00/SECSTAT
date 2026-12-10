// Shared frontend namespace and application-level helpers.
(function (global) {
  "use strict";

  const app = global.SECSTATApp || {};
  app.api = global.SECSTATAPI;

  app.emit = function (name, detail) {
    global.dispatchEvent(new CustomEvent(name, { detail: detail || {} }));
  };

  global.SECSTATApp = app;
})(window);
