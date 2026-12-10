// Shared JSON client for the SECSTAT backend API.
(function (global) {
  "use strict";

  const API_ROOT = "/api";

  class ApiError extends Error {
    constructor(message, status, body) {
      super(message);
      this.name = "ApiError";
      this.status = status;
      this.code = body && body.error ? body.error.code : "request_failed";
      this.details = body && body.error ? body.error.details : null;
      this.fields = this.details ? this.details.fields : null;
    }
  }

  async function request(path, options) {
    const settings = Object.assign({}, options || {});
    const headers = new Headers(settings.headers || {});
    const hasBody = settings.body !== undefined && settings.body !== null;

    if (hasBody && typeof settings.body !== "string" && !(settings.body instanceof FormData)) {
      headers.set("Content-Type", "application/json");
      settings.body = JSON.stringify(settings.body);
    }

    settings.headers = headers;
    const route = String(path || "");
    const response = await fetch(API_ROOT + (route.startsWith("/") ? route : "/" + route), settings);
    const body = response.status === 204 ? null : await response.json().catch(() => null);

    if (!response.ok) {
      const message = body && body.error && body.error.message
        ? body.error.message
        : "Request failed (" + response.status + ")";
      throw new ApiError(message, response.status, body);
    }

    return body && Object.prototype.hasOwnProperty.call(body, "data") ? body.data : body;
  }

  function get(path, options) {
    return request(path, Object.assign({}, options || {}, { method: "GET" }));
  }

  function post(path, payload, options) {
    return request(path, Object.assign({}, options || {}, { method: "POST", body: payload }));
  }

  global.SECSTATAPI = { request: request, get: get, post: post, ApiError: ApiError };
})(window);
