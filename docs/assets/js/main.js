/* Линия — поведение страниц. Без библиотек и сборки. */
(function () {
  "use strict";

  /* ---------- Мобильное меню ---------- */
  var toggle = document.querySelector(".nav-toggle");
  var mobileNav = document.getElementById("mobile-nav");

  if (toggle && mobileNav) {
    toggle.addEventListener("click", function () {
      var open = toggle.getAttribute("aria-expanded") === "true";
      toggle.setAttribute("aria-expanded", String(!open));
      mobileNav.hidden = open;
    });

    mobileNav.addEventListener("click", function (event) {
      if (event.target.tagName === "A") {
        toggle.setAttribute("aria-expanded", "false");
        mobileNav.hidden = true;
      }
    });
  }

  /* ---------- Появление блоков при прокрутке ---------- */
  var revealItems = document.querySelectorAll(".reveal");
  var reduceMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;

  if (reduceMotion || !("IntersectionObserver" in window)) {
    revealItems.forEach(function (item) { item.classList.add("is-visible"); });
  } else {
    var observer = new IntersectionObserver(function (entries) {
      entries.forEach(function (entry) {
        if (entry.isIntersecting) {
          entry.target.classList.add("is-visible");
          observer.unobserve(entry.target);
        }
      });
    }, { rootMargin: "0px 0px -8% 0px", threshold: 0.12 });

    revealItems.forEach(function (item) { observer.observe(item); });
  }

  /* ---------- Год в подвале ---------- */
  var year = String(new Date().getFullYear());
  document.querySelectorAll("[data-year]").forEach(function (node) {
    node.textContent = year;
  });

  /* ---------- Форма заявки ---------- */
  var form = document.querySelector(".contact-form");

  function setError(field, message) {
    var wrapper = field.closest(".field");
    var box = wrapper ? wrapper.querySelector(".field-error") : null;
    if (wrapper) wrapper.classList.toggle("has-error", Boolean(message));
    if (box) box.textContent = message || "";
  }

  function validateField(field) {
    var value = (field.value || "").trim();
    if (field.required && value.length === 0) {
      setError(field, "Заполните это поле");
      return false;
    }
    if (field.minLength > 0 && value.length < field.minLength) {
      setError(field, "Минимум " + field.minLength + " символов");
      return false;
    }
    setError(field, "");
    return true;
  }

  if (form) {
    var fields = Array.prototype.slice.call(form.querySelectorAll("input, textarea"));
    var status = form.querySelector(".form-status");

    fields.forEach(function (field) {
      field.addEventListener("blur", function () { validateField(field); });
      field.addEventListener("input", function () {
        if (field.closest(".field").classList.contains("has-error")) {
          validateField(field);
        }
      });
    });

    form.addEventListener("submit", function (event) {
      var valid = fields.map(validateField).every(Boolean);
      if (!valid) {
        event.preventDefault();
        if (status) status.textContent = "Проверьте выделенные поля.";
        return;
      }

      /* Сервера нет: показываем подтверждение и не отправляем форму никуда,
         кроме почтового клиента, который откроется после сообщения. */
      event.preventDefault();
      if (status) {
        status.textContent = "Спасибо! Заявка принята — ответим в течение рабочего дня.";
      }
      form.reset();
    });
  }

  /* ---------- Фильтр проектов ---------- */
  var filters = document.querySelectorAll(".filter");
  var projectCards = document.querySelectorAll("[data-projects] .project");
  var emptyState = document.querySelector("[data-empty]");

  if (filters.length && projectCards.length) {
    filters.forEach(function (button) {
      button.addEventListener("click", function () {
        var kind = button.dataset.filter;

        filters.forEach(function (other) {
          var active = other === button;
          other.classList.toggle("is-active", active);
          other.setAttribute("aria-pressed", String(active));
        });

        var shown = 0;
        projectCards.forEach(function (card) {
          var match = kind === "all" || card.dataset.kind === kind;
          card.hidden = !match;
          if (match) shown += 1;
        });

        if (emptyState) emptyState.hidden = shown > 0;
      });
    });
  }
})();
