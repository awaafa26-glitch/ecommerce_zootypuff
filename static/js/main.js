// main.js - Cart AJAX + Toast + Badge + Checkout + WhatsApp
document.addEventListener('DOMContentLoaded', () => {

  /* ==========================================================
   * GLOBAL CONFIG
   * ========================================================== */
  const SHIPPING_PRICES = {
    "JNE": 12000,
    "J&T": 14000,
    "SiCepat": 18000,
    "COD": 10000
  };

  const toastContainer = document.getElementById('toastContainer');
  const toastSound = document.getElementById('toastSound');

  /* ==========================================================
   * PLAY SOUND
   * ========================================================== */
  function playSound() {
    if (!toastSound) return;
    try {
      toastSound.currentTime = 0;
      toastSound.play();
    } catch (e) {}
  }

  /* ==========================================================
   * SHOW TOAST
   * ========================================================== */
  function showToast(title, message, variant = 'primary', timeout = 2500) {
    if (!toastContainer) return;

    const id = 'toast-' + Date.now();

    const html = `
      <div id="${id}" class="toast text-bg-${variant} border-0" role="alert">
        <div class="d-flex">
          <div class="toast-body">
            <strong>${title}</strong>
            <div style="font-size:0.9rem">${message}</div>
          </div>
          <button type="button"
                  class="btn-close btn-close-white me-2 m-auto"
                  data-bs-dismiss="toast"></button>
        </div>
      </div>
    `;

    toastContainer.insertAdjacentHTML('beforeend', html);

    const toastEl = document.getElementById(id);
    const bsToast = new bootstrap.Toast(toastEl, { delay: timeout });

    bsToast.show();
    playSound();

    toastEl.addEventListener('hidden.bs.toast', () => toastEl.remove());
  }

  /* ==========================================================
   * UPDATE CART BADGE
   * ========================================================== */
  function updateCartBadges(count) {
    document.querySelectorAll('.cart-count').forEach(badge => {
      badge.textContent = count;
      count > 0 ? badge.classList.remove('d-none')
                : badge.classList.add('d-none');
    });
  }

  /* ==========================================================
   * ADD TO CART (AJAX)
   * ========================================================== */
  document.querySelectorAll('form[action*="/add_to_cart"]').forEach(form => {
    form.addEventListener('submit', e => {
      e.preventDefault();

      fetch(form.action, {
        method: 'POST',
        headers: { 'X-Requested-With': 'XMLHttpRequest' },
        body: new FormData(form)
      })
      .then(res => res.json())
      .then(data => {
        if (data.success) {
          updateCartBadges(data.count);
          showToast('Berhasil', data.message, 'success');
        } else {
          showToast('Gagal', data.message || 'Tidak dapat menambah produk.', 'danger');
        }
      })
      .catch(() => {
        showToast('Error', 'Koneksi gagal.', 'danger');
      });
    });
  });

  /* ==========================================================
   * REMOVE FROM CART (AJAX)
   * ========================================================== */
  document.querySelectorAll('a[href*="/remove_from_cart"][data-ajax="true"]').forEach(link => {
    link.addEventListener('click', e => {
      e.preventDefault();

      if (!confirm('Hapus produk ini dari keranjang?')) return;

      fetch(link.href, {
        method: 'GET',
        headers: { 'X-Requested-With': 'XMLHttpRequest' }
      })
      .then(res => res.json())
      .then(data => {
        if (data.success) {
          updateCartBadges(data.count);
          showToast('Terhapus', data.message, 'warning');

          if (location.pathname.startsWith('/cart')) {
            setTimeout(() => location.reload(), 600);
          }
        } else {
          showToast('Gagal', data.message || 'Tidak dapat menghapus produk.', 'danger');
        }
      })
      .catch(() => {
        showToast('Error', 'Koneksi gagal.', 'danger');
      });
    });
  });

  /* ==========================================================
   * CHECKOUT HANDLER
   * ========================================================== */
  const checkoutBtn = document.getElementById('checkoutBtn');

  if (checkoutBtn) {
    const shippingSelect = document.getElementById('shippingSelect');
    const shippingCostEl = document.getElementById('shipping-cost');
    const subtotalEl = document.getElementById('subtotal');
    const grandTotalEl = document.getElementById('grand-total');

    const custName = document.getElementById('custName');
    const custPhone = document.getElementById('custPhone');
    const custAddress = document.getElementById('custAddress');
    const paymentMethod = document.getElementById('paymentMethod');

    const formatRupiah = num => 'Rp ' + num.toLocaleString('id-ID');

    function updateTotal() {
      const subtotal = parseInt(subtotalEl.dataset.value || 0);
      const shippingCost = SHIPPING_PRICES[shippingSelect.value] || 0;
      shippingCostEl.textContent = formatRupiah(shippingCost);
      grandTotalEl.textContent = formatRupiah(subtotal + shippingCost);
    }

    shippingSelect.addEventListener('change', updateTotal);
    updateTotal();

    checkoutBtn.addEventListener('click', () => {

      if (!custName.value || !custPhone.value || !custAddress.value) {
        showToast('Data belum lengkap', 'Mohon lengkapi data pemesan.', 'danger');
        return;
      }

      if (!/^[0-9]{10,15}$/.test(custPhone.value)) {
        showToast('Nomor HP tidak valid', 'Gunakan angka 10–15 digit', 'danger');
        return;
      }

      let productList = '';
      document.querySelectorAll('[data-product]').forEach(p => {
        productList += `- ${p.dataset.product}\n`;
      });

      const subtotal = parseInt(subtotalEl.dataset.value);
      const shippingCost = SHIPPING_PRICES[shippingSelect.value] || 0;
      const total = subtotal + shippingCost;

      const message =
`Halo ZootyPuff Store

Saya ingin melakukan pemesanan dengan detail berikut:

Nama        : ${custName.value}
No HP       : ${custPhone.value}
Alamat      : ${custAddress.value}

Pesanan:
${productList}

Pengiriman  : ${shippingSelect.value}
Pembayaran  : ${paymentMethod.value}

Subtotal    : ${formatRupiah(subtotal)}
Ongkir      : ${formatRupiah(shippingCost)}
Total Bayar : ${formatRupiah(total)}

Terima kasih`;

      const waUrl =
        `https://wa.me/6287825222945?text=${encodeURIComponent(message)}`;

      showToast('Dialihkan', 'Membuka WhatsApp...', 'success');
      window.open(waUrl, '_blank');

      setTimeout(() => {
        window.location.href = "/checkout-success";
      }, 700);
    });
  }

  /* ==========================================================
   * SERVER FLASH MESSAGE
   * ========================================================== */
  const flash = document.getElementById('server-message');
  if (flash) {
    showToast(
      flash.dataset.title || 'Info',
      flash.dataset.text || flash.textContent,
      flash.dataset.type || 'primary',
      3000
    );
  }

});
