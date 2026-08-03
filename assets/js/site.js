(function () {
  "use strict";

  function setDisclosure(control, panel, expanded) {
    control.setAttribute("aria-expanded", String(expanded));
    panel.hidden = !expanded;
    const arrow = control.querySelector(".toggle-arrow");
    if (arrow) {
      arrow.textContent = expanded ? "▲" : "▼";
    }
  }

  function bindDisclosure(control) {
    const panel = document.getElementById(control.getAttribute("aria-controls"));
    if (!panel) {
      return;
    }

    const toggle = function () {
      setDisclosure(control, panel, control.getAttribute("aria-expanded") !== "true");
    };

    control.addEventListener("click", toggle);
    control.addEventListener("keydown", function (event) {
      if (!event.repeat && (event.key === "Enter" || event.key === " ")) {
        event.preventDefault();
        toggle();
      }
    });
  }

  function bindAuthorList(control) {
    const complete = document.getElementById(control.getAttribute("aria-controls"));
    const summary = document.getElementById(control.dataset.summary);
    if (!complete || !summary) {
      return;
    }

    control.addEventListener("click", function () {
      const expanded = control.getAttribute("aria-expanded") !== "true";
      control.setAttribute("aria-expanded", String(expanded));
      complete.hidden = !expanded;
      summary.hidden = expanded;
      control.textContent = expanded ? "show less" : "show more";
    });
  }

  function expandHashTarget() {
    const targets = {
      "#full-publications": "full-publications-toggle",
      "#miscellaneous": "miscellaneous-toggle"
    };
    const control = document.getElementById(targets[window.location.hash]);
    if (!control) {
      return;
    }
    const panel = document.getElementById(control.getAttribute("aria-controls"));
    if (panel) {
      setDisclosure(control, panel, true);
    }
  }

  document.querySelectorAll(".section-toggle").forEach(bindDisclosure);
  document.querySelectorAll(".author-list-toggle").forEach(bindAuthorList);
  expandHashTarget();
  window.addEventListener("hashchange", expandHashTarget);
}());
