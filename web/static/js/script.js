(function () {
  "use strict";

  var THEME_KEY = "watermist-theme";
  var root = document.documentElement;
  var topbar = document.getElementById("topbar");
  var scene = document.querySelector(".scene");

  function updateTopbar() {
    var scrollPosition = window.scrollY;
    if (topbar) topbar.classList.toggle("show", scrollPosition > window.innerHeight * 0.35);
    if (scene) scene.classList.toggle("is-blurred", scrollPosition > window.innerHeight * 0.25);
  }

  if (topbar || scene) {
    window.addEventListener("scroll", updateTopbar, { passive: true });
    updateTopbar();
  }

  var themeToggles = document.querySelectorAll(".theme-toggle");
  try {
    if (localStorage.getItem(THEME_KEY) === "dark") root.setAttribute("data-theme", "dark");
  } catch (error) {
    // Theme still works for this visit when storage is unavailable.
  }

  function updateThemeToggle() {
    var isDark = root.getAttribute("data-theme") === "dark";
    themeToggles.forEach(function (toggle) {
      toggle.textContent = isDark ? "☀" : "☾";
      toggle.setAttribute("aria-label", isDark ? "Ganti ke light mode" : "Ganti ke dark mode");
      toggle.setAttribute("aria-pressed", String(isDark));
    });
  }

  themeToggles.forEach(function (themeToggle) {
    themeToggle.addEventListener("click", function () {
      var nextTheme = root.getAttribute("data-theme") === "dark" ? "light" : "dark";
      if (nextTheme === "dark") root.setAttribute("data-theme", "dark");
      else root.removeAttribute("data-theme");

      try {
        localStorage.setItem(THEME_KEY, nextTheme);
      } catch (error) {
        // Keep the in-memory theme even when storage is unavailable.
      }
      updateThemeToggle();
    });
  });

  updateThemeToggle();

  document.querySelectorAll(".search").forEach(function (form) {
    form.addEventListener("submit", function (event) {
      if (form.action && form.getAttribute("action")) return;
      event.preventDefault();
    });
  });

  var cards = document.querySelectorAll(".card");
  if (!cards.length) return;

  if (!("IntersectionObserver" in window)) {
    cards.forEach(function (card) {
      card.classList.add("in");
    });
    return;
  }

  var observer = new IntersectionObserver(function (entries) {
    entries.forEach(function (entry) {
      if (!entry.isIntersecting) return;

      var index = Array.prototype.indexOf.call(cards, entry.target);
      entry.target.style.transitionDelay = (index % 2) * 140 + "ms";
      entry.target.classList.add("in");
      observer.unobserve(entry.target);

      setTimeout(function () {
        entry.target.style.transitionDelay = "";
      }, 800);
    });
  }, { threshold: 0.25 });

  cards.forEach(function (card) {
    observer.observe(card);
  });
})();
