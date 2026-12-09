/*
 * Lightweight rich-text editor for Markdown textareas (data-rich-editor).
 *
 * Adds a formatting toolbar (heading, bold, italic, bullet list, numbered
 * list, link, image upload) and a Write/Preview switch. The text is stored
 * as Markdown and rendered + sanitised on the server, so the preview shows
 * exactly what visitors will see. Without JavaScript the plain textarea
 * still works.
 */
(function () {
  "use strict";

  var ICONS = {
    heading: "H",
    bold: "B",
    italic: "I",
    bullets: "• List",
    numbers: "1. List",
    link: "Link",
    image: "Image"
  };

  function csrfToken(textarea) {
    var form = textarea.form;
    var input = form && form.querySelector('input[name="csrfmiddlewaretoken"]');
    return input ? input.value : "";
  }

  /* Insert text while keeping the browser's undo history where supported. */
  function replaceSelection(textarea, text, selectStart, selectEnd) {
    var start = textarea.selectionStart;
    textarea.focus();
    var ok = false;
    try { ok = document.execCommand("insertText", false, text); } catch (e) { ok = false; }
    if (!ok) textarea.setRangeText(text, start, textarea.selectionEnd, "end");
    if (selectStart !== undefined) {
      textarea.setSelectionRange(start + selectStart, start + (selectEnd === undefined ? selectStart : selectEnd));
    }
    textarea.dispatchEvent(new Event("input", { bubbles: true }));
  }

  function selected(textarea) {
    return textarea.value.slice(textarea.selectionStart, textarea.selectionEnd);
  }

  function wrap(textarea, marker, placeholder) {
    var text = selected(textarea) || placeholder;
    replaceSelection(textarea, marker + text + marker, marker.length, marker.length + text.length);
  }

  /* Extend the selection to whole lines, then transform each line. */
  function eachLine(textarea, transform) {
    var value = textarea.value;
    var start = value.lastIndexOf("\n", textarea.selectionStart - 1) + 1;
    var endIndex = value.indexOf("\n", textarea.selectionEnd);
    var end = endIndex === -1 ? value.length : endIndex;
    textarea.setSelectionRange(start, end);
    var lines = value.slice(start, end).split("\n");
    var result = lines.map(transform).join("\n");
    replaceSelection(textarea, result, result.length);
  }

  function ensureBlankLineBefore(textarea) {
    var before = textarea.value.slice(0, textarea.selectionStart);
    if (!before) return "";
    if (before.endsWith("\n\n")) return "";
    return before.endsWith("\n") ? "\n" : "\n\n";
  }

  var actions = {
    heading: function (t) {
      eachLine(t, function (line) { return "### " + (line.replace(/^#{1,6}\s*/, "") || "Heading"); });
    },
    bold: function (t) { wrap(t, "**", "bold text"); },
    italic: function (t) { wrap(t, "*", "italic text"); },
    bullets: function (t) {
      eachLine(t, function (line) { return /^\s*[-*]\s/.test(line) ? line : "- " + line; });
    },
    numbers: function (t) {
      var n = 0;
      eachLine(t, function (line) { n += 1; return /^\s*\d+\.\s/.test(line) ? line : n + ". " + line; });
    },
    link: function (t) {
      var text = selected(t) || "link text";
      var snippet = "[" + text + "](https://)";
      replaceSelection(t, snippet, text.length + 3, snippet.length - 1);
    }
  };

  function setStatus(editor, message, isError) {
    var status = editor.querySelector("[data-editor-status]");
    status.textContent = message || "";
    status.classList.toggle("is-error", !!isError);
  }

  function uploadImage(textarea, editor, file) {
    var url = document.body.getAttribute("data-image-upload-url");
    if (!url || !file) return;
    var data = new FormData();
    data.append("file", file);
    setStatus(editor, "Uploading " + file.name + "…");
    fetch(url, {
      method: "POST",
      body: data,
      headers: { "X-CSRFToken": csrfToken(textarea) },
      credentials: "same-origin"
    }).then(function (response) {
      return response.json().then(function (body) { return { ok: response.ok, body: body }; });
    }).then(function (result) {
      if (!result.ok) throw new Error(result.body.error || "Upload failed.");
      var alt = (result.body.alt || "Image").replace(/[\[\]]/g, "");
      var snippet = ensureBlankLineBefore(textarea) + "![" + alt + "](" + result.body.url + ")\n";
      replaceSelection(textarea, snippet, snippet.length);
      setStatus(editor, "Image added (also saved in the media library). Edit the text in [ ] to change its description.");
    }).catch(function (error) {
      setStatus(editor, error.message || "Upload failed. Check your connection and try again.", true);
    });
  }

  function showPreview(textarea, editor, preview) {
    var url = document.body.getAttribute("data-preview-url");
    if (!url) return;
    preview.innerHTML = '<p class="muted">Loading preview…</p>';
    var data = new FormData();
    data.append("text", textarea.value);
    fetch(url, {
      method: "POST",
      body: data,
      headers: { "X-CSRFToken": csrfToken(textarea) },
      credentials: "same-origin"
    }).then(function (response) {
      if (!response.ok) throw new Error("Preview unavailable.");
      return response.text();
    }).then(function (html) {
      preview.innerHTML = html;  // sanitised server-side by the same code as the public site
    }).catch(function (error) {
      preview.innerHTML = "";
      setStatus(editor, error.message, true);
    });
  }

  function button(action, label, extraClass) {
    var b = document.createElement("button");
    b.type = "button";
    b.className = "rich-editor__btn" + (extraClass ? " " + extraClass : "");
    b.setAttribute("data-action", action);
    b.setAttribute("aria-label", label);
    b.title = label;
    b.textContent = ICONS[action] || label;
    return b;
  }

  function enhance(textarea) {
    var editor = document.createElement("div");
    editor.className = "rich-editor";
    var toolbar = document.createElement("div");
    toolbar.className = "rich-editor__toolbar";
    toolbar.setAttribute("role", "toolbar");
    toolbar.setAttribute("aria-label", "Formatting for " + (textarea.labels && textarea.labels[0] ? textarea.labels[0].textContent.trim() : "text"));

    var tools = [
      ["heading", "Heading"], ["bold", "Bold (Ctrl+B)"], ["italic", "Italic (Ctrl+I)"],
      ["bullets", "Bullet list"], ["numbers", "Numbered list"], ["link", "Link"], ["image", "Upload image"]
    ];
    tools.forEach(function (tool) { toolbar.appendChild(button(tool[0], tool[1])); });

    var modes = document.createElement("div");
    modes.className = "rich-editor__modes";
    modes.setAttribute("role", "group");
    modes.setAttribute("aria-label", "Editor mode");
    var write = document.createElement("button");
    write.type = "button"; write.textContent = "Write"; write.className = "is-active";
    write.setAttribute("aria-pressed", "true");
    var preview = document.createElement("button");
    preview.type = "button"; preview.textContent = "Preview";
    preview.setAttribute("aria-pressed", "false");
    modes.appendChild(write); modes.appendChild(preview);
    toolbar.appendChild(modes);

    var file = document.createElement("input");
    file.type = "file";
    file.accept = ".jpg,.jpeg,.png,.webp,image/jpeg,image/png,image/webp";
    file.hidden = true;
    file.tabIndex = -1;

    var pane = document.createElement("div");
    pane.className = "rich-editor__preview prose-preview";
    pane.hidden = true;
    pane.setAttribute("aria-live", "polite");

    var status = document.createElement("p");
    status.className = "rich-editor__status";
    status.setAttribute("data-editor-status", "");
    status.setAttribute("role", "status");

    textarea.parentNode.insertBefore(editor, textarea);
    editor.appendChild(toolbar);
    editor.appendChild(textarea);
    editor.appendChild(pane);
    editor.appendChild(file);
    editor.appendChild(status);

    function setMode(previewing) {
      textarea.hidden = previewing;
      pane.hidden = !previewing;
      write.classList.toggle("is-active", !previewing);
      preview.classList.toggle("is-active", previewing);
      write.setAttribute("aria-pressed", String(!previewing));
      preview.setAttribute("aria-pressed", String(previewing));
      toolbar.querySelectorAll(".rich-editor__btn").forEach(function (b) { b.disabled = previewing; });
      if (previewing) showPreview(textarea, editor, pane);
      else textarea.focus();
    }

    toolbar.addEventListener("click", function (event) {
      var target = event.target.closest(".rich-editor__btn");
      if (!target) return;
      var action = target.getAttribute("data-action");
      setStatus(editor, "");
      if (action === "image") file.click();
      else actions[action](textarea);
    });
    write.addEventListener("click", function () { setMode(false); });
    preview.addEventListener("click", function () { setMode(true); });
    file.addEventListener("change", function () {
      if (file.files && file.files[0]) uploadImage(textarea, editor, file.files[0]);
      file.value = "";
    });
    textarea.addEventListener("keydown", function (event) {
      if (!(event.ctrlKey || event.metaKey) || event.altKey) return;
      var key = event.key.toLowerCase();
      if (key === "b") { event.preventDefault(); actions.bold(textarea); }
      if (key === "i") { event.preventDefault(); actions.italic(textarea); }
    });
  }

  function init() {
    document.querySelectorAll("textarea[data-rich-editor]").forEach(enhance);
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", init);
  else init();
})();
