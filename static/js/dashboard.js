/*
 * Dashboard behaviour (progressive enhancement — every form also works without JS):
 * auto-submitting filters, confirmations, upload progress, video-type fields
 * and the live appearance preview.
 */
(function () {
  "use strict";
  var root = document.documentElement;
  root.classList.remove("no-js");
  root.classList.add("js");

  /* ---------------- Mobile navigation starts collapsed ---------------- */
  function initNav() {
    var nav = document.querySelector("[data-dash-nav]");
    if (nav && window.matchMedia("(max-width: 900px)").matches) nav.open = false;
  }

  /* ---------------- Filters & confirmations ---------------- */
  function initForms() {
    document.addEventListener("change", function (event) {
      var el = event.target;
      if (el.matches && el.matches("select[data-autosubmit]") && el.form) el.form.requestSubmit();
    });
    document.addEventListener("submit", function (event) {
      var form = event.target;
      var message = form.getAttribute && form.getAttribute("data-confirm");
      if (message && !window.confirm(message)) event.preventDefault();
    }, true);
  }

  /* ---------------- Upload progress ---------------- */
  function initUploadProgress() {
    document.addEventListener("submit", function (event) {
      var form = event.target;
      if (event.defaultPrevented || !form.matches || !form.matches("[data-upload-progress]")) return;
      var hasFiles = Array.prototype.some.call(form.querySelectorAll("input[type=file]"), function (input) {
        return input.files && input.files.length;
      });
      if (!hasFiles || !window.FormData || !window.XMLHttpRequest) return;
      event.preventDefault();

      var data;
      try {
        data = new FormData(form, event.submitter);
      } catch (err) {
        data = new FormData(form);
        if (event.submitter && event.submitter.name) data.append(event.submitter.name, event.submitter.value);
      }
      var box = form.querySelector("[data-progress]");
      var bar = form.querySelector("[data-progress-bar]");
      var text = form.querySelector("[data-progress-text]");
      var buttons = form.querySelectorAll("button[type=submit]");
      buttons.forEach(function (b) { b.disabled = true; });
      if (box) box.hidden = false;

      var xhr = new XMLHttpRequest();
      xhr.open("POST", form.getAttribute("action") || window.location.href);
      xhr.upload.addEventListener("progress", function (e) {
        if (!e.lengthComputable) return;
        var pct = Math.round((e.loaded / e.total) * 100);
        if (bar) bar.value = pct;
        if (text) text.textContent = "Uploading… " + pct + "%";
      });
      xhr.upload.addEventListener("load", function () {
        if (bar) bar.removeAttribute("value");
        if (text) text.textContent = "Processing…";
      });
      xhr.addEventListener("load", function () {
        // The XHR already followed any redirect, so the response is the page to
        // show (including its one-time success/error messages). Render it
        // directly instead of loading it a second time.
        if (xhr.status < 400 && xhr.responseURL && window.history.replaceState) {
          window.history.replaceState(null, "", xhr.responseURL);
        }
        document.open();
        document.write(xhr.responseText);
        document.close();
      });
      xhr.addEventListener("error", function () {
        buttons.forEach(function (b) { b.disabled = false; });
        if (text) text.textContent = "Upload failed. Check your connection and try again.";
      });
      xhr.send(data);
    });
  }

  /* ---------------- Project video fields ---------------- */
  function initVideoType() {
    var radios = document.querySelectorAll('input[name="video_type"]');
    if (!radios.length) return;
    function show(names, visible) {
      names.forEach(function (name) {
        document.querySelectorAll('[data-field="' + name + '"]').forEach(function (el) { el.hidden = !visible; });
      });
    }
    function update() {
      var checked = document.querySelector('input[name="video_type"]:checked');
      var value = checked ? checked.value : "none";
      show(["video", "video_poster"], value === "local");
      show(["video_url"], value === "external");
    }
    radios.forEach(function (radio) { radio.addEventListener("change", update); });
    update();
  }

  /* ---------------- Appearance live preview ---------------- */
  var FONT_STACKS = {
    inter: '"Inter", system-ui, -apple-system, "Segoe UI", Roboto, sans-serif',
    system: 'system-ui, -apple-system, "Segoe UI", Roboto, "Helvetica Neue", Arial, sans-serif',
    serif: 'Georgia, Cambria, "Times New Roman", Times, serif',
    mono: '"JetBrains Mono", ui-monospace, "Cascadia Code", Consolas, monospace'
  };
  var STATUS = {
    dark: { danger: "#ff6b81", success: "#64ffda", warning: "#ffd166" },
    light: { danger: "#c0263e", success: "#0d7c66", warning: "#9a6700" }
  };

  function hexToRgb(hex) {
    var h = (hex || "#000000").replace("#", "");
    return [parseInt(h.slice(0, 2), 16), parseInt(h.slice(2, 4), 16), parseInt(h.slice(4, 6), 16)];
  }
  function rgbToHex(rgb) {
    return "#" + rgb.map(function (c) { var v = Math.max(0, Math.min(255, Math.round(c))).toString(16); return v.length === 1 ? "0" + v : v; }).join("");
  }
  function blend(a, b, w) {
    var x = hexToRgb(a), y = hexToRgb(b);
    return rgbToHex([0, 1, 2].map(function (i) { return x[i] * w + y[i] * (1 - w); }));
  }
  function luminance(hex) {
    return hexToRgb(hex).map(function (c) {
      c = c / 255;
      return c <= 0.03928 ? c / 12.92 : Math.pow((c + 0.055) / 1.055, 2.4);
    }).reduce(function (sum, c, i) { return sum + c * [0.2126, 0.7152, 0.0722][i]; }, 0);
  }
  function contrast(a, b) {
    var x = luminance(a), y = luminance(b);
    return (Math.max(x, y) + 0.05) / (Math.min(x, y) + 0.05);
  }
  function rgba(hex, alpha) {
    var c = hexToRgb(hex);
    return "rgba(" + c[0] + ", " + c[1] + ", " + c[2] + ", " + alpha + ")";
  }
  function palette(colors, mode) {
    var p = {
      "--color-bg": colors.bg,
      "--color-surface": colors.surface,
      "--color-surface-2": blend(colors.surface, colors.text, 0.94),
      "--color-text": colors.text,
      "--color-text-secondary": colors.text_secondary,
      "--color-text-muted": blend(colors.text_secondary, colors.bg, 0.78),
      "--color-border": colors.border,
      "--color-accent": colors.accent,
      "--color-accent-contrast": contrast(colors.accent, "#0b1220") >= contrast(colors.accent, "#ffffff") ? "#0b1220" : "#ffffff",
      "--color-accent-tint": rgba(colors.accent, 0.1),
      "--color-header-bg": rgba(colors.bg, 0.86)
    };
    Object.keys(STATUS[mode]).forEach(function (k) { p["--color-" + k] = STATUS[mode][k]; });
    return p;
  }

  function initAppearance() {
    var form = document.querySelector("[data-appearance-form]");
    var frame = document.querySelector("[data-preview-frame]");
    if (!form || !frame) return;
    var keys = ["bg", "surface", "text", "text_secondary", "border", "accent"];
    var mode = form.elements.default_mode && form.elements.default_mode.value === "light" ? "light" : "dark";
    var initial = {};
    Array.prototype.forEach.call(form.elements, function (el) {
      if (el.name) initial[el.name] = el.type === "checkbox" ? el.checked : el.value;
    });

    function value(name) { var el = form.elements[name]; return el ? el.value : ""; }

    function colorsFor(m) {
      var c = {};
      keys.forEach(function (k) { c[k] = value(m + "_" + k).toLowerCase(); });
      return c;
    }

    function labelColors() {
      form.querySelectorAll('input[type="color"]').forEach(function (input) {
        var field = input.closest(".field");
        if (!field) return;
        var label = field.querySelector("[data-hex]");
        if (!label) {
          label = document.createElement("p");
          label.className = "help";
          label.setAttribute("data-hex", "");
          field.appendChild(label);
        }
        label.textContent = input.value.toUpperCase();
      });
    }

    function apply() {
      labelColors();
      var doc = frame.contentDocument;
      if (!doc || !doc.documentElement) return;
      var html = doc.documentElement;
      html.setAttribute("data-theme", mode);
      var p = palette(colorsFor(mode), mode);
      Object.keys(p).forEach(function (k) { html.style.setProperty(k, p[k]); });
      html.style.setProperty("--font-sans", FONT_STACKS[value("font_family")] || FONT_STACKS.inter);
      var width = parseInt(value("content_width"), 10);
      if (width >= 640 && width <= 1400) html.style.setProperty("--content-width", width + "px");
      var radius = parseInt(value("border_radius"), 10);
      if (radius >= 0 && radius <= 24) {
        html.style.setProperty("--radius", radius + "px");
        html.style.setProperty("--radius-sm", Math.round(radius * 0.66) + "px");
      }
      ["minimal", "solid", "bordered"].forEach(function (s) { html.classList.remove("nav-" + s); });
      html.classList.add("nav-" + (value("nav_style") || "minimal"));
      var hover = form.elements.enable_hover_effects;
      if (hover) html.setAttribute("data-hover", hover.checked ? "on" : "off");
    }

    function setMode(next) {
      mode = next;
      document.querySelectorAll("[data-preview-mode]").forEach(function (btn) {
        var active = btn.getAttribute("data-preview-mode") === mode;
        btn.classList.toggle("is-active", active);
        btn.setAttribute("aria-pressed", active ? "true" : "false");
      });
      apply();
    }

    function setValue(name, v) {
      var el = form.elements[name];
      if (el) el.value = v;
    }

    document.querySelectorAll("[data-preview-mode]").forEach(function (btn) {
      btn.addEventListener("click", function () { setMode(btn.getAttribute("data-preview-mode")); });
    });
    document.querySelectorAll("[data-preset-accent]").forEach(function (btn) {
      btn.addEventListener("click", function () {
        setValue("dark_accent", btn.getAttribute("data-dark"));
        setValue("light_accent", btn.getAttribute("data-light"));
        apply();
      });
    });
    document.querySelectorAll("[data-preset-background]").forEach(function (btn) {
      btn.addEventListener("click", function () {
        ["bg", "surface", "border", "text", "text_secondary"].forEach(function (k) {
          setValue("dark_" + k, btn.getAttribute("data-" + k));
        });
        setMode("dark");
      });
    });
    var revert = document.querySelector("[data-revert]");
    if (revert) {
      revert.addEventListener("click", function () {
        Object.keys(initial).forEach(function (name) {
          var el = form.elements[name];
          if (!el || el.type === "hidden") return;
          if (el.type === "checkbox") el.checked = initial[name];
          else if (el.length && el.tagName !== "SELECT") return;
          else el.value = initial[name];
        });
        apply();
      });
    }
    form.addEventListener("input", apply);
    form.addEventListener("change", function (e) {
      if (e.target.name === "default_mode" && e.target.value !== "system") setMode(e.target.value);
      else apply();
    });
    frame.addEventListener("load", apply);
    setMode(mode);
  }

  function init() {
    initNav();
    initForms();
    initUploadProgress();
    initVideoType();
    initAppearance();
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", init);
  else init();
})();
