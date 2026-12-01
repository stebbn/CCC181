// Served at /static/js/main.js and linked from templates/base.html.

const brandLogo = document.querySelector(".navbar-brand img");
if (brandLogo) {
  const storageKey = "warehouseq-brand-logo";
  const syncLogo = () => {
    const currentLogo = brandLogo.getAttribute("src");
    const previousLogo = sessionStorage.getItem(storageKey);

    if (previousLogo && previousLogo !== currentLogo) {
      const showLogo = () => {
        brandLogo.classList.remove("logo-transition-in");
        void brandLogo.offsetWidth;
        brandLogo.classList.add("logo-transition-in");
      };
      if (brandLogo.complete) {
        showLogo();
      } else {
        brandLogo.addEventListener("load", showLogo, { once: true });
      }
    }

    sessionStorage.setItem(storageKey, currentLogo);
  };

  syncLogo();
  window.addEventListener("pageshow", (event) => {
    if (event.persisted) {
      syncLogo();
    }
  });
}

const joinForm = document.getElementById("join-form");
if (joinForm) {
  joinForm.addEventListener("submit", (event) => {
    if (!joinForm.reportValidity()) {
      event.preventDefault();
      return;
    }

    const submitButton = joinForm.querySelector('button[type="submit"]');
    if (submitButton.disabled) {
      event.preventDefault();
      return;
    }

    submitButton.disabled = true;
    submitButton.textContent = "Getting your ticket…";
  });
}

document.querySelectorAll("form[data-confirm]").forEach((form) => {
  form.addEventListener("submit", (event) => {
    if (!confirm(form.dataset.confirm)) {
      event.preventDefault();
    }
  });
});
