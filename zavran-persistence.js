// Local-first persistence shim for static hosting on Shubh AI
window.ZavranClient = {
  getAuthToken: function () {
    return localStorage.getItem("shubh_auth_token") || null;
  },
  setSessionState: function (user, token) {
    if (user) {
      localStorage.setItem("shubh_auth_user", JSON.stringify(user));
    }
    if (token) {
      localStorage.setItem("shubh_auth_token", token);
    }
  },
  clearSessionState: function () {
    localStorage.removeItem("shubh_auth_user");
    localStorage.removeItem("shubh_auth_token");
  },
  migrateLegacyBrowserStorage: async function () {
    return true;
  },
  apiFetch: async function (url, options) {
    // When no backend API is running on static localhost:8080, return a clean JSON response
    // so UI flows don't throw unhandled exceptions.
    if (typeof url === "string" && url.startsWith("/api/")) {
      return new Response(
        JSON.stringify({ success: false, offline: true, data: [] }),
        { status: 200, headers: { "Content-Type": "application/json" } }
      );
    }
    return fetch(url, options);
  }
};
