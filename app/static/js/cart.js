/**
 * cart.js – Client-side cart interactivity
 *
 * Handles:
 *  1. AJAX "Add to Cart" on product cards (prevents full-page reload)
 *  2. AJAX quantity updates on the cart page
 *  3. AJAX remove-item on the cart page
 *  4. Cart badge live update in the navbar
 */

'use strict';

/* ------------------------------------------------------------------ */
/*  Helpers                                                             */
/* ------------------------------------------------------------------ */

/**
 * Read the CSRF token that Flask-WTF embeds as a hidden field or meta tag.
 * We grab it from the first hidden csrf_token input on the page.
 */
function getCsrfToken() {
  const el = document.querySelector('input[name="csrf_token"]');
  return el ? el.value : '';
}

/**
 * Update the cart badge count in the navbar.
 * @param {number} count
 */
function updateCartBadge(count) {
  const badge = document.getElementById('cart-badge');
  if (!badge) return;

  badge.textContent = count;

  if (count > 0) {
    badge.classList.remove('cart-badge--hidden');
    // Pop animation
    badge.style.transform = 'scale(1.4)';
    setTimeout(() => { badge.style.transform = ''; }, 200);
  } else {
    badge.classList.add('cart-badge--hidden');
  }
}

/**
 * Format a number as Indonesian Rupiah matching the Python filter output.
 * @param {number} value
 * @returns {string}  e.g. "Rp 15.000"
 */
function formatCurrency(value) {
  const amount = Math.round(parseFloat(value));
  return 'Rp ' + amount.toLocaleString('id-ID');
}

/**
 * POST via fetch with CSRF token and return parsed JSON.
 * Falls back gracefully: if the response is not JSON, reloads the page.
 * @param {string} url
 * @param {FormData|URLSearchParams} body
 * @returns {Promise<object|null>}
 */
async function postJSON(url, body) {
  try {
    const res = await fetch(url, {
      method: 'POST',
      headers: { 'X-Requested-With': 'XMLHttpRequest' },
      body,
    });
    if (!res.ok) throw new Error(`HTTP ${res.status}`);
    return await res.json();
  } catch (err) {
    console.warn('Cart fetch error:', err);
    // Non-JSON or network error — fall back to a normal page reload
    window.location.reload();
    return null;
  }
}

/* ------------------------------------------------------------------ */
/*  1. AJAX Add-to-Cart (product card & detail page)                   */
/* ------------------------------------------------------------------ */

function initAddToCartForms() {
  document.addEventListener('submit', async function (e) {
    const form = e.target.closest('.add-to-cart-form');
    if (!form) return;

    e.preventDefault();

    const btn = e.submitter || form.querySelector('[type="submit"]');
    const originalText = btn.textContent;
    btn.disabled = true;

    const data = new FormData(form);
    const isBuyNow = btn.classList.contains('buy-now-button');
    const url = isBuyNow ? btn.formAction : form.action;

    if (isBuyNow) {
      window.showToast('Memproses pesanan...', 'info');
      btn.textContent = 'Memproses...';
      const json = await postJSON(url, data);

      if (json && json.success) {
        window.showToast(json.message, 'success');
        window.setTimeout(() => window.location.assign(json.checkout_url), 500);
      } else {
        window.showToast(json?.message || 'Pesanan tidak dapat diproses.', 'danger');
        btn.textContent = originalText;
        btn.disabled = false;
      }
      return;
    }

    window.showToast('Menambahkan produk ke keranjang...', 'info');
    btn.textContent = 'Menambahkan...';

    const json = await postJSON(url, data);

    if (json && json.success) {
      updateCartBadge(json.cart_count);
      window.showToast(json.message, 'success');
      btn.textContent = '✓ Ditambahkan!';
      btn.style.background = 'var(--green)';
      setTimeout(() => {
        btn.textContent = originalText;
        btn.style.background = '';
        btn.disabled = false;
      }, 1400);
    } else {
      window.showToast(json?.message || 'Produk gagal ditambahkan ke keranjang.', 'danger');
      btn.textContent = originalText;
      btn.disabled = false;
    }
  });
}

/* ------------------------------------------------------------------ */
/*  2. AJAX Cart-page quantity update                                   */
/* ------------------------------------------------------------------ */

function initCartUpdateForms() {
  document.addEventListener('submit', async function (e) {
    const form = e.target.closest('.cart-update-form');
    if (!form) return;

    e.preventDefault();

    const productId = form.dataset.productId;
    const qtyInput  = form.querySelector('.cart-qty-input');
    const qty       = parseInt(qtyInput?.value ?? '1');
    const url       = form.action;

    const data = new URLSearchParams({ quantity: qty, csrf_token: getCsrfToken() });
    const json = await postJSON(url, data);

    if (!json) return;

    updateCartBadge(json.cart_count);

    // Update subtotal cell for this row
    const subtotalCell = document.getElementById(`subtotal-${productId}`);
    if (subtotalCell) {
      subtotalCell.textContent = formatCurrency(json.item_total);
    }

    // Update grand total in sidebar
    const grandTotal = document.getElementById('grandTotal');
    if (grandTotal) {
      grandTotal.textContent = formatCurrency(json.grand_total);
    }

    // If quantity was 0, remove the row
    if (qty <= 0) {
      const row = document.getElementById(`cart-row-${productId}`);
      row?.remove();
      checkEmptyCart();
    }
  });
}

/* ------------------------------------------------------------------ */
/*  3. AJAX Cart-page remove                                            */
/* ------------------------------------------------------------------ */

function initCartRemoveForms() {
  document.addEventListener('submit', async function (e) {
    const form = e.target.closest('.cart-remove-form');
    if (!form) return;

    e.preventDefault();

    const productId = form.dataset.productId;
    const url       = form.action;
    const data      = new URLSearchParams({ csrf_token: getCsrfToken() });

    const json = await postJSON(url, data);
    if (!json) return;

    updateCartBadge(json.cart_count);

    // Animate row out
    const row = document.getElementById(`cart-row-${productId}`);
    if (row) {
      row.style.transition = 'opacity .25s, transform .25s';
      row.style.opacity    = '0';
      row.style.transform  = 'translateX(20px)';
      setTimeout(() => {
        row.remove();
        checkEmptyCart();

        // Update grand total
        const grandTotal = document.getElementById('grandTotal');
        if (grandTotal) {
          grandTotal.textContent = formatCurrency(json.grand_total);
        }
      }, 260);
    }
  });
}

/**
 * If the cart table body is now empty, show an empty-state message.
 */
function checkEmptyCart() {
  const tbody = document.getElementById('cartTableBody');
  if (!tbody || tbody.querySelectorAll('tr').length > 0) return;

  const cartLayout = document.querySelector('.cart-layout');
  if (cartLayout) {
    cartLayout.innerHTML = `
      <div class="empty-state" style="grid-column:1/-1;">
        <div class="empty-state__icon">🛒</div>
        <h2 class="empty-state__title">Your cart is empty</h2>
        <p class="empty-state__text">Add some products to get started.</p>
        <a href="/" class="btn btn--primary btn--lg">Browse Products</a>
      </div>`;
  }
}

/* ------------------------------------------------------------------ */
/*  4. Inline qty +/- buttons on the cart page                         */
/* ------------------------------------------------------------------ */

function initCartQtyButtons() {
  document.addEventListener('click', function (e) {
    const btn = e.target.closest('.qty-btn--cart');
    if (!btn) return;

    const form  = btn.closest('.cart-update-form');
    const input = form?.querySelector('.cart-qty-input');
    if (!input) return;

    let v = parseInt(input.value) || 1;
    if (btn.dataset.action === 'plus')  v = Math.min(v + 1, 99);
    if (btn.dataset.action === 'minus') v = Math.max(v - 1, 0);
    input.value = v;
  });
}

/* ------------------------------------------------------------------ */
/*  Bootstrap                                                           */
/* ------------------------------------------------------------------ */

document.addEventListener('DOMContentLoaded', function () {
  initAddToCartForms();
  initCartUpdateForms();
  initCartRemoveForms();
  initCartQtyButtons();
});
