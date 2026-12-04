// Clerk Configuration for Shubh AI (Application: app_3MzrQKl3XTFPN6vFX23McryamMe)
// Paste your Clerk Publishable Key (pk_test_... or pk_live_...) below, or set it via the in-page setup prompt.
window.SHUBH_CLERK_APP_ID = "app_3MzrQKl3XTFPN6vFX23McryamMe";
window.SHUBH_CLERK_PUBLISHABLE_KEY =
  localStorage.getItem("shubh_clerk_pk") ||
  "pk_test_ZW5hYmxpbmctbGFicmFkb3ItOTYwMC5jbGVyay5hY2NvdW50cy5kZXYk";

window.isClerkConfigured = function () {
  const key = (window.SHUBH_CLERK_PUBLISHABLE_KEY || "").trim();
  return (
    (key.startsWith("pk_test_") || key.startsWith("pk_live_")) &&
    !key.includes("REPLACE_WITH_YOUR_CLERK_PUBLISHABLE_KEY")
  );
};
