/*
 * Public site behaviour (progressive enhancement — everything works without JS):
 * sticky header & mobile menu, active section indicator, scroll reveal, "show more" projects, collapsible experience descriptions,
 * screenshot lightbox and contact form feedback.
 */
(function () {
  "use strict";
  var root = document.documentElement;
  var desktop = window.matchMedia("(min-width: 1100px)");

  /* ---------------- Sticky header + mobile menu ---------------- */
  function initHeader() {
    var header = document.querySelector("[data-site-header]");
    var nav = document.querySelector("[data-site-nav]");
    var button = document.querySelector("[data-menu-button]");
    if (header) {
      var onScroll = function () { header.classList.toggle("is-scrolled", window.scrollY > 8); };
      window.addEventListener("scroll", onScroll, { passive: true });
      onScroll();
    }
    if (!button || !nav) return;
    button.hidden = false;
    var label = button.querySelector("[data-menu-label]");

    function isOpen() { return nav.classList.contains("is-open"); }

    function setOpen(open, restoreFocus) {
      nav.classList.toggle("is-open", open);
      button.setAttribute("aria-expanded", open ? "true" : "false");
      if (label) label.textContent = open ? "Close menu" : "Open menu";
      root.classList.toggle("menu-open", open);  // locks background scrolling
      if (header) header.classList.toggle("menu-is-open", open);
      if (open) {
        var first = nav.querySelector("a[href]");
        if (first) first.focus({ preventScroll: true });
      } else if (restoreFocus) {
        button.focus();
      }
    }

    button.addEventListener("click", function () { setOpen(!isOpen(), true); });
    // Close after choosing a link; the page then scrolls to the section.
    nav.addEventListener("click", function (event) {
      if (isOpen() && event.target.closest("a")) setOpen(false, false);
    });
    document.addEventListener("keydown", function (event) {
      if (!isOpen()) return;
      if (event.key === "Escape") {
        setOpen(false, true);
      } else if (event.key === "Tab") {
        var items = Array.prototype.slice.call(nav.querySelectorAll("a[href], button:not([disabled])"));
        items.push(button);
        var first = items[0];
        var last = items[items.length - 1];
        if (event.shiftKey && document.activeElement === first) {
          event.preventDefault();
          last.focus();
        } else if (!event.shiftKey && document.activeElement === last) {
          event.preventDefault();
          first.focus();
        }
      }
    });
    var onBreakpoint = function (e) { if (e.matches && isOpen()) setOpen(false, false); };
    if (desktop.addEventListener) desktop.addEventListener("change", onBreakpoint);
  }

  /* ---------------- Active section in navigation ---------------- */
  function initActiveNav() {
    var links = document.querySelectorAll("[data-nav-link]");
    var sections = document.querySelectorAll("[data-section]");
    if (!links.length || !sections.length || !("IntersectionObserver" in window)) return;
    // Only on the home page, where nav links are in-page anchors.
    if (!links[0].getAttribute("href").startsWith("#")) return;

    function setActive(key) {
      for (var i = 0; i < links.length; i++) {
        var active = links[i].getAttribute("data-nav-link") === key;
        links[i].classList.toggle("is-active", active);
        if (active) links[i].setAttribute("aria-current", "location");
        else links[i].removeAttribute("aria-current");
      }
    }

    var observer = new IntersectionObserver(function (entries) {
      entries.forEach(function (entry) {
        if (entry.isIntersecting) setActive(entry.target.getAttribute("data-section"));
      });
    }, { rootMargin: "-40% 0px -55% 0px" });
    sections.forEach(function (section) { observer.observe(section); });
  }

  /* ---------------- Project page section menu ---------------- */
  function initSectionTabs() {
    var nav = document.querySelector("[data-section-tabs]");
    if (!nav) return;
    var list = nav.querySelector("ul");
    var links = Array.prototype.slice.call(nav.querySelectorAll("[data-section-tab]"));
    var sections = links.map(function (link) {
      return document.getElementById(link.getAttribute("data-section-tab"));
    }).filter(Boolean);
    if (!sections.length) return;
    var header = document.querySelector("[data-site-header]");
    var current = null;
    var lockUntil = 0;  // keep a clicked tab highlighted while the page scrolls to it

    function setActive(id) {
      if (id === current) return;
      current = id;
      links.forEach(function (link) {
        var active = link.getAttribute("data-section-tab") === id;
        link.classList.toggle("is-active", active);
        if (active) {
          link.setAttribute("aria-current", "location");
          // Keep the active tab visible when the menu scrolls sideways (mobile).
          var box = list.getBoundingClientRect(), tab = link.getBoundingClientRect();
          if (tab.left < box.left) {
            list.scrollBy({ left: tab.left - box.left - 16, behavior: "smooth" });
          } else if (tab.right > box.right) {
            list.scrollBy({ left: tab.right - box.right + 16, behavior: "smooth" });
          }
        } else {
          link.removeAttribute("aria-current");
        }
      });
    }

    function update() {
      if (Date.now() < lockUntil) return;
      var line = (header ? header.offsetHeight : 0) + nav.offsetHeight + 32;
      var active = sections[0].id;
      sections.forEach(function (section) {
        if (section.getBoundingClientRect().top <= line) active = section.id;
      });
      // At the very bottom, the last section is the one being read.
      if (window.innerHeight + window.scrollY >= document.documentElement.scrollHeight - 2) {
        var last = sections[sections.length - 1];
        if (last.getBoundingClientRect().top < window.innerHeight) active = last.id;
      }
      setActive(active);
    }

    var ticking = false;
    window.addEventListener("scroll", function () {
      if (ticking) return;
      ticking = true;
      window.requestAnimationFrame(function () { ticking = false; update(); });
    }, { passive: true });
    window.addEventListener("resize", update);
    links.forEach(function (link) {
      link.addEventListener("click", function () {
        setActive(link.getAttribute("data-section-tab"));
        lockUntil = Date.now() + 900;
        window.setTimeout(update, 950);
      });
    });
    update();
  }

  /* ---------------- Scroll reveal ---------------- */
  function initReveal() {
    if (!root.classList.contains("motion-ok") || !("IntersectionObserver" in window)) return;
    var items = document.querySelectorAll(".reveal");
    if (!items.length) return;
    root.classList.add("reveal-ready");
    var observer = new IntersectionObserver(function (entries) {
      entries.forEach(function (entry) {
        if (entry.isIntersecting) {
          entry.target.classList.add("is-visible");
          observer.unobserve(entry.target);
        }
      });
    }, { rootMargin: "0px 0px -8% 0px", threshold: 0.05 });
    items.forEach(function (item) { observer.observe(item); });
  }

  /* ---------------- Show more projects ---------------- */
  function initShowMore() {
    var button = document.querySelector("[data-show-more]");
    var grid = document.querySelector("[data-project-grid]");
    if (!button || !grid) return;
    button.hidden = false;
    button.addEventListener("click", function () {
      var extras = grid.querySelectorAll(".is-extra");
      extras.forEach(function (item) { item.classList.add("is-shown", "is-visible"); });
      button.parentElement.remove();
      var firstLink = extras.length && extras[0].querySelector("a[href]");
      if (firstLink) firstLink.focus();
    });
  }

  /* ---------------- Collapsible descriptions ---------------- */
  // Long descriptions show a ~3-line preview with Read more / Read less. Links the preview
  // cuts off are repeated under it, so they stay visible and clickable while collapsed.
  function initCollapsible() {
    var blocks = Array.prototype.slice.call(document.querySelectorAll("[data-collapsible]"));
    if (!blocks.length) return;

    var items = blocks.map(function (el, i) {
      if (!el.id) el.id = "collapsible-" + (i + 1);
      var links = document.createElement("p");
      links.className = "collapsible-links";
      links.hidden = true;
      var button = document.createElement("button");
      button.type = "button";
      button.className = "read-more";
      button.hidden = true;
      button.setAttribute("aria-controls", el.id);
      el.insertAdjacentElement("afterend", links);
      links.insertAdjacentElement("afterend", button);
      var item = { el: el, links: links, button: button, expanded: false };
      button.addEventListener("click", function () {
        item.expanded = !item.expanded;
        update(item);
      });
      return item;
    });

    function update(item) {
      var el = item.el;
      // Reset: drop repeated links and give the originals back to keyboard / screen readers.
      item.links.textContent = "";
      Array.prototype.forEach.call(el.querySelectorAll("[data-collapsed-link]"), function (a) {
        a.removeAttribute("data-collapsed-link");
        a.removeAttribute("tabindex");
        a.removeAttribute("aria-hidden");
      });

      el.classList.add("is-collapsed");  // measure against the preview height
      if (el.scrollHeight - el.clientHeight <= 4) {  // already fits: no toggle
        el.classList.remove("is-collapsed");
        item.links.hidden = true;
        item.button.hidden = true;
        return;
      }
      item.button.hidden = false;
      item.button.textContent = item.expanded ? "Read less" : "Read more";
      item.button.setAttribute("aria-expanded", item.expanded ? "true" : "false");

      if (item.expanded) {
        el.classList.remove("is-collapsed");
        item.links.hidden = true;
        return;
      }

      var limit = el.getBoundingClientRect().bottom - parseFloat(getComputedStyle(el).fontSize) * 1.2;
      var cut = Array.prototype.filter.call(el.querySelectorAll("a[href]"), function (a) {
        return a.getBoundingClientRect().bottom > limit;
      });
      if (cut.length) {
        var label = document.createElement("span");
        label.className = "collapsible-links__label";
        label.textContent = "Links:";
        item.links.appendChild(label);
      }
      cut.forEach(function (a) {
        item.links.appendChild(a.cloneNode(true));
        a.setAttribute("data-collapsed-link", "");
        a.setAttribute("tabindex", "-1");
        a.setAttribute("aria-hidden", "true");
      });
      item.links.hidden = !cut.length;

    }

    function updateAll() { items.forEach(update); }

    // After "Read less", bring the card back into view if it collapsed above the screen.
    items.forEach(function (item) {
      item.button.addEventListener("click", function () {
        if (item.expanded) return;
        var card = item.el.closest(".card") || item.el;
        if (card.getBoundingClientRect().top < 0) card.scrollIntoView({ block: "nearest" });
      });
    });

    updateAll();
    window.addEventListener("load", updateAll);
    if (document.fonts && document.fonts.ready) document.fonts.ready.then(updateAll);
    var timer;
    window.addEventListener("resize", function () {
      window.clearTimeout(timer);
      timer = window.setTimeout(updateAll, 150);
    });
  }

  /* ---------------- Screenshot lightbox ---------------- */
  function initLightbox() {
    var dialog = document.querySelector("[data-lightbox]");
    var items = Array.prototype.slice.call(document.querySelectorAll("[data-gallery-item]"));
    if (!dialog || !items.length || typeof dialog.showModal !== "function") return;
    var img = dialog.querySelector("[data-lightbox-image]");
    var caption = dialog.querySelector("[data-lightbox-caption]");
    var count = dialog.querySelector("[data-lightbox-count]");
    var prev = dialog.querySelector("[data-lightbox-prev]");
    var next = dialog.querySelector("[data-lightbox-next]");
    var index = 0;
    var opener = null;

    function show(i) {
      index = (i + items.length) % items.length;
      var item = items[index];
      img.src = item.getAttribute("href");
      img.alt = item.getAttribute("data-alt") || "";
      caption.textContent = item.getAttribute("data-caption") || "";
      caption.hidden = !caption.textContent;
      count.textContent = (index + 1) + " / " + items.length;
      var single = items.length < 2;
      prev.hidden = single;
      next.hidden = single;
    }

    items.forEach(function (item, i) {
      item.addEventListener("click", function (event) {
        event.preventDefault();
        opener = item;
        show(i);
        dialog.showModal();
        dialog.querySelector("[data-lightbox-close]").focus();
      });
    });
    prev.addEventListener("click", function () { show(index - 1); });
    next.addEventListener("click", function () { show(index + 1); });
    dialog.querySelector("[data-lightbox-close]").addEventListener("click", function () { dialog.close(); });
    dialog.addEventListener("click", function (event) {
      if (event.target === dialog || event.target.classList.contains("lightbox__inner")) dialog.close();
    });
    dialog.addEventListener("keydown", function (event) {
      if (event.key === "ArrowLeft") show(index - 1);
      if (event.key === "ArrowRight") show(index + 1);
    });
    dialog.addEventListener("close", function () {
      img.removeAttribute("src");
      if (opener) opener.focus();
    });
  }

  /* ---------------- Contact form (HTMX feedback) ---------------- */
  function initContactFeedback() {
    document.body.addEventListener("htmx:afterSwap", function (event) {
      var target = event.detail && event.detail.target;
      var focusEl = document.querySelector("#contact-form [data-autofocus], #contact-form .field--error input, #contact-form .field--error textarea, #contact-form .alert--error");
      if (target && focusEl) focusEl.focus();
    });
    function networkError(event) {
      var form = event.detail && event.detail.elt && event.detail.elt.closest("[data-contact-form]");
      if (!form) return;
      var existing = form.querySelector("[data-network-error]");
      if (existing) existing.remove();
      var alert = document.createElement("div");
      alert.className = "alert alert--error";
      alert.setAttribute("role", "alert");
      alert.setAttribute("data-network-error", "");
      alert.textContent = "Your message couldn't be sent because of a connection problem. Please check your connection and try again.";
      form.insertBefore(alert, form.firstChild);
    }
    document.body.addEventListener("htmx:sendError", networkError);
    document.body.addEventListener("htmx:responseError", networkError);
  }

  function init() {
    initHeader();
    initActiveNav();
    initSectionTabs();
    initReveal();
    initShowMore();
    initCollapsible();
    initLightbox();
    initContactFeedback();
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", init);
  else init();
})();
