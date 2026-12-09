/*
 * Theme bootstrap. Loaded synchronously in <head> so the correct colour
 * theme is applied before first paint (no flash).
 *
 * - The admin's default mode comes from data-default-theme on <html>.
 * - If the admin allows it, a visitor's choice is kept in localStorage.
 *   That choice only affects the visitor's own browser.
 */
(function () {
  "use strict";
  var root = document.documentElement;
  var KEY = "portfolio-theme";
  var allowToggle = root.getAttribute("data-allow-toggle") === "on";
  var defaultMode = root.getAttribute("data-default-theme") || "dark";
  var lightQuery = window.matchMedia ? window.matchMedia("(prefers-color-scheme: light)") : null;
  var reducedMotion = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;

  root.classList.remove("no-js");
  root.classList.add("js");
  if (root.getAttribute("data-animate") === "on" && !reducedMotion) {
    root.classList.add("motion-ok");
  }

  function storedChoice() {
    if (!allowToggle) return null;
    try {
      var value = window.localStorage.getItem(KEY);
      return value === "light" || value === "dark" ? value : null;
    } catch (e) {
      return null;
    }
  }

  function resolve() {
    var choice = storedChoice();
    if (choice) return choice;
    if (defaultMode === "system") return lightQuery && lightQuery.matches ? "light" : "dark";
    return defaultMode === "light" ? "light" : "dark";
  }

  function syncThemeColor() {
    var meta = document.querySelector('meta[name="theme-color"]');
    if (!meta || !window.getComputedStyle) return;
    var bg = getComputedStyle(root).getPropertyValue("--color-bg").trim();
    if (bg) meta.setAttribute("content", bg);
  }

  function updateToggles(theme) {
    var buttons = document.querySelectorAll("[data-theme-toggle]");
    for (var i = 0; i < buttons.length; i++) {
      var next = theme === "dark" ? "light" : "dark";
      buttons[i].setAttribute("aria-label", "Switch to " + next + " theme");
      buttons[i].setAttribute("title", "Switch to " + next + " theme");
    }
  }

  function apply(theme) {
    root.setAttribute("data-theme", theme);
    syncThemeColor();
    updateToggles(theme);
  }

  apply(resolve());

  if (lightQuery && defaultMode === "system") {
    var onChange = function () { if (!storedChoice()) apply(resolve()); };
    if (lightQuery.addEventListener) lightQuery.addEventListener("change", onChange);
    else if (lightQuery.addListener) lightQuery.addListener(onChange);
  }

  document.addEventListener("DOMContentLoaded", function () {
    var buttons = document.querySelectorAll("[data-theme-toggle]");
    updateToggles(root.getAttribute("data-theme"));
    syncThemeColor();
    if (!allowToggle) return;
    for (var i = 0; i < buttons.length; i++) {
      buttons[i].hidden = false;
      buttons[i].addEventListener("click", function () {
        var next = root.getAttribute("data-theme") === "dark" ? "light" : "dark";
        apply(next);
        try { window.localStorage.setItem(KEY, next); } catch (e) { /* private mode */ }
      });
    }
  });
})();
