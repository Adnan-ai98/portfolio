/*
 * Dashboard media previews (progressive enhancement):
 *  - media pickers: preview the selected library item or a newly chosen file
 *  - multi-file inputs: thumbnails of every selected file
 *  - screenshot "replace" inputs: swap the thumbnail before saving
 */
(function () {
  "use strict";
  var objectUrls = [];

  function objectUrl(file) {
    var url = URL.createObjectURL(file);
    objectUrls.push(url);
    return url;
  }

  function showPreview(picker, src, kind) {
    var img = picker.querySelector("[data-preview-img]");
    var video = picker.querySelector("[data-preview-video]");
    var empty = picker.querySelector("[data-preview-empty]");
    if (!img || !video || !empty) return;
    img.hidden = true;
    video.hidden = true;
    empty.hidden = false;
    if (!src) return;
    empty.hidden = true;
    if (kind === "video") {
      video.src = src;
      video.hidden = false;
    } else {
      img.src = src;
      img.hidden = false;
    }
  }

  function selectPreview(select) {
    var picker = select.closest("[data-media-picker]");
    if (!picker) return;
    var option = select.options[select.selectedIndex];
    var src = option ? option.getAttribute("data-preview") : "";
    showPreview(picker, src, select.getAttribute("data-media-select"));
  }

  function init() {
    document.querySelectorAll("[data-media-select]").forEach(function (select) {
      selectPreview(select);
      select.addEventListener("change", function () {
        var picker = select.closest("[data-media-picker]");
        var upload = picker && picker.querySelector("input[type=file]");
        if (upload) upload.value = "";
        selectPreview(select);
      });
    });

    document.querySelectorAll("input[type=file][data-upload-for]").forEach(function (input) {
      input.addEventListener("change", function () {
        var picker = input.closest("[data-media-picker]");
        var select = picker && picker.querySelector("[data-media-select]");
        if (!picker) return;
        var file = input.files && input.files[0];
        if (file) {
          var kind = file.type.indexOf("video") === 0 ? "video" : "image";
          showPreview(picker, objectUrl(file), kind);
        } else if (select) {
          selectPreview(select);
        }
      });
    });

    document.querySelectorAll("input[type=file][data-multi-preview]").forEach(function (input) {
      var target = document.querySelector('[data-multi-preview-target="' + input.id + '"]');
      if (!target) return;
      input.addEventListener("change", function () {
        target.innerHTML = "";
        Array.prototype.forEach.call(input.files || [], function (file) {
          if (file.type.indexOf("image") === 0) {
            var img = document.createElement("img");
            img.src = objectUrl(file);
            img.alt = file.name;
            target.appendChild(img);
          } else {
            var chip = document.createElement("span");
            chip.textContent = file.name;
            target.appendChild(chip);
          }
        });
      });
    });

    document.querySelectorAll("[data-replace-preview]").forEach(function (img) {
      var input = document.getElementById(img.getAttribute("data-replace-preview"));
      if (!input) return;
      var original = img.src;
      input.addEventListener("change", function () {
        var file = input.files && input.files[0];
        img.src = file ? objectUrl(file) : original;
      });
    });
  }

  window.addEventListener("pagehide", function () {
    objectUrls.forEach(function (url) { URL.revokeObjectURL(url); });
  });

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", init);
  else init();
})();
