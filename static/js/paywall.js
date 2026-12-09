/* Paywall modal — barcha pullik funksiyalar uchun yagona komponent.
 *
 * window.showPaywall({
 *   feature_name:     'AI mavzu tahlili',
 *   one_time_product: 'topic_analysis_1',   // /api/pay/create product_code
 *   one_time_price:   10000,                // so'mda, serverdan keladi
 *   benefits:         ['...', '...'],       // ixtiyoriy
 *   sub:              '...',                // ixtiyoriy: sarlavha ostidagi matn
 *   hide_premium:     true                  // ixtiyoriy: Premium tugmasiz
 * })
 *
 * Ikki CTA: bir martalik xarid (→ ATMOS checkout) va Premium (→ /premium).
 * Hech qachon allaqachon ochiq kontentni bloklamaydi — faqat chaqirilganda
 * ko'rinadi.
 *
 * Narx bu faylda YOZILMAGAN: templates/partials/paywall_assets.html
 * window.OAK_PREMIUM = {payments_enabled, contact_url, from_price, prices} ni
 * blueprints/payments.PRODUCTS dan beradi. Onlayn to'lov ulanmagan bo'lsa
 * (payments_enabled=false) xarid tugmasi o'rnida "tez orada" yozuvi va
 * (contact_url bo'lsa) "Telegram orqali to'lash" havolasi chiqadi.
 */
(function () {
  'use strict';

  var overlay = null;

  function fmt(n) {
    return String(n).replace(/\B(?=(\d{3})+(?!\d))/g, ' ');
  }

  function esc(s) {
    return String(s == null ? '' : s)
      .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;');
  }

  function close() {
    if (overlay) { overlay.remove(); overlay = null; }
    document.removeEventListener('keydown', onKey);
  }

  function onKey(e) { if (e.key === 'Escape') close(); }

  function buyOneTime(btn, product) {
    var old = btn.textContent;
    btn.disabled = true;
    btn.textContent = 'Yuklanmoqda…';
    fetch('/api/pay/create', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ product_code: product })
    }).then(function (r) {
      if (r.redirected && r.url.indexOf('/login') !== -1) {
        window.location.href = '/login?next=' + encodeURIComponent(window.location.pathname);
        return null;
      }
      return r.json().then(function (d) { return { ok: r.ok, data: d }; });
    }).then(function (res) {
      if (!res) return;
      if (res.ok && res.data.redirect_url) {
        window.location.href = res.data.redirect_url;
        return;
      }
      btn.disabled = false;
      btn.textContent = old;
      var errEl = overlay && overlay.querySelector('.pw-err');
      if (errEl) {
        errEl.textContent = (res.data && res.data.message) ||
          "To'lovni boshlashda xatolik. Qayta urinib ko'ring.";
        errEl.style.display = 'block';
      }
    }).catch(function () {
      btn.disabled = false;
      btn.textContent = old;
    });
  }

  function ensureStyles() {
    if (document.getElementById('pw-styles')) return;
    // Light-only. Bu blok ilgari dark modal edi va faqat to'rtta
    // [data-bs-theme="light"] override'i bor edi, shuning uchun yopish
    // tugmasi, izoh matni va xato bloki oq fonda ham to'q qolib ketardi.
    // Qiymatlar olimlar-design-system.css tokenlariga mos (CSS bu yerda
    // satr sifatida quriladi, shuning uchun var() emas, literal qiymatlar).
    var css = '' +
      '.pw-overlay{position:fixed;inset:0;background:var(--color-overlay);z-index:10050;' +
        'display:flex;align-items:center;justify-content:center;padding:20px;}' +
      '.pw-modal{background:var(--color-surface);border:1px solid var(--color-border);border-radius:8px;max-width:440px;' +
        'width:100%;padding:28px;position:relative;box-shadow:var(--shadow-dropdown);}' +
      '.pw-close{position:absolute;top:12px;right:14px;background:none;border:none;color:var(--color-text-muted);' +
        'font-size:1.4rem;cursor:pointer;line-height:1;min-width:44px;min-height:44px;}' +
      '.pw-close:hover{color:var(--color-text-primary);}' +
      '.pw-icon{font-size:1.75rem;margin-bottom:8px;color:var(--color-action);}' +
      '.pw-title{font-size:1.15rem;font-weight:600;color:var(--color-text-primary);margin:0 0 6px;}' +
      '.pw-sub{color:var(--color-text-muted);font-size:0.9rem;margin:0 0 14px;}' +
      '.pw-benefits{margin:0 0 18px;padding:0;list-style:none;}' +
      '.pw-benefits li{color:var(--color-text-secondary);font-size:0.88rem;padding:4px 0 4px 24px;position:relative;}' +
      '.pw-benefits li:before{content:"\\2713";position:absolute;left:2px;color:var(--color-success);font-weight:700;}' +
      '.pw-btn{display:flex;align-items:center;justify-content:center;width:100%;min-height:44px;' +
        'border:1px solid transparent;border-radius:4px;padding:12px 18px;' +
        'font-weight:600;font-size:0.95rem;cursor:pointer;text-align:center;text-decoration:none;' +
        'margin-bottom:10px;transition:background 0.15s,border-color 0.15s;}' +
      '.pw-btn:disabled{opacity:0.55;cursor:not-allowed;}' +
      '.pw-btn.once{background:var(--color-surface);color:var(--color-text-secondary);border-color:var(--color-border);}' +
      '.pw-btn.once:hover{border-color:var(--color-action);color:var(--color-action);}' +
      '.pw-btn.prem{background:var(--color-premium);color:var(--color-white);}' +
      '.pw-btn.prem:hover{background:var(--color-premium);color:var(--color-white);text-decoration:underline;}' +
      '.pw-err{display:none;margin-top:8px;background:var(--color-error-soft);color:var(--color-error);' +
        'border:1px solid var(--color-error-soft);border-radius:4px;padding:10px 14px;font-size:0.85rem;}' +
      '.pw-note{margin:0 0 10px;padding:10px 14px;background:var(--color-background-soft);' +
        'color:var(--color-text-secondary);border-radius:4px;font-size:0.88rem;text-align:center;}' +
      '.pw-legal{margin-top:10px;color:var(--color-text-muted);font-size:0.75rem;text-align:center;}' +
      '.pw-legal a{color:var(--color-action);text-decoration:none;}';
    var el = document.createElement('style');
    el.id = 'pw-styles';
    el.textContent = css;
    document.head.appendChild(el);
  }

  window.showPaywall = function (opts) {
    opts = opts || {};
    ensureStyles();
    close();
    var benefits = (opts.benefits || []).map(function (b) {
      return '<li>' + esc(b) + '</li>';
    }).join('');
    var cfg = window.OAK_PREMIUM || {};
    var canPay = cfg.payments_enabled === true;
    var contact = typeof cfg.contact_url === 'string' && cfg.contact_url.indexOf('https://') === 0
      ? cfg.contact_url : '';
    var onceHtml = (opts.one_time_product && canPay)
      ? '<button type="button" class="pw-btn once" data-product="' +
          esc(opts.one_time_product) + '">Bir martalik' +
          (opts.one_time_price ? ' — ' + fmt(opts.one_time_price) + ' so\'m' : '') + '</button>'
      : '';
    var premHtml = opts.hide_premium ? ''
      : '<a class="pw-btn prem" href="/premium"><i class="bi bi-star-fill" aria-hidden="true"></i>&nbsp;' +
          (cfg.from_price ? 'Premium — haftasiga ' + fmt(cfg.from_price) + ' so\'mdan'
                          : 'Premium tariflari') + '</a>';
    // With a contact link the purchase goes through Telegram, so that is the
    // action; the "coming soon" note is shown only when there is no way to pay.
    var offlineHtml = canPay ? ''
      : (contact
          ? '<a class="pw-btn once" href="' + esc(contact) + '" target="_blank" rel="noopener noreferrer">' +
              '<i class="bi bi-telegram" aria-hidden="true"></i>&nbsp;Telegram orqali to\'lash</a>'
          : '<p class="pw-note">Onlayn to\'lov tez orada ulanadi.</p>');
    overlay = document.createElement('div');
    overlay.className = 'pw-overlay';
    overlay.innerHTML =
      '<div class="pw-modal" role="dialog" aria-modal="true" aria-label="Premium">' +
        '<button type="button" class="pw-close" aria-label="Yopish">×</button>' +
        '<div class="pw-icon"><i class="bi bi-unlock" aria-hidden="true"></i></div>' +
        '<h3 class="pw-title">' + esc(opts.feature_name || 'Premium imkoniyat') + '</h3>' +
        '<p class="pw-sub">' + esc(opts.sub || 'Bepul limit tugadi. Davom etish uchun tanlang:') + '</p>' +
        (benefits ? '<ul class="pw-benefits">' + benefits + '</ul>' : '') +
        onceHtml +
        premHtml +
        offlineHtml +
        '<div class="pw-err"></div>' +
        '<div class="pw-legal">' + (canPay ? 'To\'lov ATMOS orqali (UzCard/Humo) · ' : '') +
          '<a href="/oferta">Oferta</a> · <a href="/tolovni-qaytarish">Qaytarish</a></div>' +
      '</div>';
    document.body.appendChild(overlay);
    overlay.addEventListener('click', function (e) {
      if (e.target === overlay) close();
    });
    overlay.querySelector('.pw-close').addEventListener('click', close);
    var onceBtn = overlay.querySelector('.pw-btn.once');
    if (onceBtn) {
      onceBtn.addEventListener('click', function () {
        buyOneTime(onceBtn, onceBtn.dataset.product);
      });
    }
    document.addEventListener('keydown', onKey);
  };

  window.hidePaywall = close;
})();
