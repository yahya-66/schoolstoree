/**
 * main.js – General UI interactivity (navbar, dropdowns, flash messages)
 */

'use strict';

window.showToast = function (message, type = 'success') {
  const container = document.getElementById('toast-container');
  if (!container) return;

  const toast = document.createElement('div');
  const toastType = ['success', 'danger', 'info'].includes(type) ? type : 'info';
  toast.className = `toast toast--${toastType}`;
  toast.setAttribute('role', toastType === 'danger' ? 'alert' : 'status');
  toast.textContent = message;
  container.appendChild(toast);

  window.setTimeout(() => {
    toast.classList.add('toast--dismiss');
    window.setTimeout(() => toast.remove(), 250);
  }, 3500);
};

document.addEventListener('DOMContentLoaded', function () {

  /* ---------------------------------------------------------------- */
  /*  User dropdown                                                     */
  /* ---------------------------------------------------------------- */
  const userMenuBtn  = document.getElementById('userMenuBtn');
  const userDropdown = document.getElementById('userDropdown');

  if (userMenuBtn && userDropdown) {
    userMenuBtn.addEventListener('click', function (e) {
      e.stopPropagation();
      const isOpen = userDropdown.classList.toggle('open');
      userMenuBtn.setAttribute('aria-expanded', isOpen);
    });

    // Close when clicking outside
    document.addEventListener('click', function () {
      userDropdown.classList.remove('open');
      userMenuBtn?.setAttribute('aria-expanded', 'false');
    });

    // Trap keyboard navigation inside dropdown
    userDropdown.addEventListener('keydown', function (e) {
      if (e.key === 'Escape') {
        userDropdown.classList.remove('open');
        userMenuBtn.focus();
      }
    });
  }

  /* ---------------------------------------------------------------- */
  /*  Mobile hamburger → show/hide search & category strip             */
  /* ---------------------------------------------------------------- */
  const hamburgerBtn   = document.getElementById('hamburgerBtn');
  const categoryStrip  = document.getElementById('categoryStrip');
  const navbarSearch   = document.querySelector('.navbar__search');

  if (hamburgerBtn) {
    hamburgerBtn.addEventListener('click', function () {
      const expanded = this.getAttribute('aria-expanded') === 'true';
      this.setAttribute('aria-expanded', !expanded);

      // Toggle cross icon
      const spans = this.querySelectorAll('span');
      if (!expanded) {
        spans[0].style.transform = 'rotate(45deg) translate(5px,5px)';
        spans[1].style.opacity   = '0';
        spans[2].style.transform = 'rotate(-45deg) translate(5px,-5px)';
      } else {
        spans.forEach(s => { s.style.transform = ''; s.style.opacity = ''; });
      }

      // Show/hide the search on mobile
      if (navbarSearch) {
        navbarSearch.style.display = !expanded ? 'flex' : 'none';
        // Position below navbar on mobile
        if (!expanded) {
          navbarSearch.style.cssText +=
            ';position:absolute;top:56px;left:1rem;right:1rem;max-width:calc(100% - 2rem);z-index:99;';
        } else {
          navbarSearch.style.cssText = '';
        }
      }
    });
  }

  /* ---------------------------------------------------------------- */
  /*  Auto-dismiss flash messages after 5 seconds                      */
  /* ---------------------------------------------------------------- */
  const flashes = document.querySelectorAll('.flash');
  flashes.forEach(function (flash) {
    // Wire up the close button
    const closeBtn = flash.querySelector('.flash__close');
    closeBtn?.addEventListener('click', () => dismissFlash(flash));

    // Auto-dismiss
    setTimeout(() => dismissFlash(flash), 5000);
  });

  function dismissFlash(el) {
    el.style.transition = 'opacity .3s, transform .3s';
    el.style.opacity    = '0';
    el.style.transform  = 'translateX(20px)';
    setTimeout(() => el.remove(), 310);
  }

  /* ---------------------------------------------------------------- */
  /*  Smooth scroll for anchor links                                   */
  /* ---------------------------------------------------------------- */
  document.querySelectorAll('a[href^="#"]').forEach(function (anchor) {
    anchor.addEventListener('click', function (e) {
      const target = document.querySelector(this.getAttribute('href'));
      if (target) {
        e.preventDefault();
        target.scrollIntoView({ behavior: 'smooth', block: 'start' });
      }
    });
  });

  /* ---------------------------------------------------------------- */
  /*  Confirm dialogs for destructive actions                          */
  /*  Usage: add data-confirm="Your message" to any button/link        */
  /* ---------------------------------------------------------------- */
  document.addEventListener('click', function (e) {
    const el  = e.target.closest('[data-confirm]');
    if (!el) return;
    const msg = el.dataset.confirm || 'Are you sure?';
    if (!window.confirm(msg)) e.preventDefault();
  });

  /* ---------------------------------------------------------------- */
  /*  Table row click-through (admin tables)                           */
  /*  Usage: add data-href="/some/url" to a <tr>                       */
  /* ---------------------------------------------------------------- */
  document.querySelectorAll('tr[data-href]').forEach(function (row) {
    row.style.cursor = 'pointer';
    row.addEventListener('click', function (e) {
      if (!e.target.closest('a, button, input, select, form')) {
        window.location.href = row.dataset.href;
      }
    });
  });

});
