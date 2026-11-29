/* WaterMist — login & registrasi: sprite ikon, toggle password, validasi dasar. */
(function () {
  'use strict';

  var SPRITE =
    '<svg width="0" height="0" style="position:absolute" aria-hidden="true"><defs>' +
    '<symbol id="i-user" viewBox="0 0 24 24"><rect x="8" y="3" width="8" height="8"/><path d="M4 21v-4h16v4"/></symbol>' +
    '<symbol id="i-mail" viewBox="0 0 24 24"><rect x="3" y="5" width="18" height="14"/><path d="M3 5l9 8 9-8"/></symbol>' +
    '<symbol id="i-lock" viewBox="0 0 24 24"><rect x="5" y="11" width="14" height="10"/><path d="M8 11V6h8v5"/></symbol>' +
    '<symbol id="i-eye" viewBox="0 0 24 24"><path d="M2 12l4-5h12l4 5-4 5H6z"/><rect x="10" y="10" width="4" height="4"/></symbol>' +
    '<symbol id="i-eye-off" viewBox="0 0 24 24"><path d="M2 12l4-5h12l4 5-4 5H6z"/><path d="M4 4l16 16"/></symbol>' +
    '<symbol id="i-steam" viewBox="0 0 24 24"><rect x="3" y="3" width="18" height="18"/><rect x="13" y="7" width="5" height="5"/><path d="M5 14l5 2"/></symbol>' +
    '</defs></svg>';
  document.body.insertAdjacentHTML('afterbegin', SPRITE);

  // Tampilkan / sembunyikan password
  document.addEventListener('click', function (e) {
    var b = e.target.closest('[data-toggle-password]');
    if (!b) return;
    var input = b.parentNode.querySelector('input');
    var icon = b.querySelector('use');
    if (!input || !icon) return;
    var show = input.type === 'password';
    input.type = show ? 'text' : 'password';
    b.setAttribute('aria-pressed', show);
    b.setAttribute('aria-label', show ? 'Sembunyikan password' : 'Tampilkan password');
    icon.setAttribute('href', show ? '#i-eye-off' : '#i-eye');
  });

  // Validasi tambahan; form tetap dikirim sebagai POST ke backend Flask.
  document.querySelectorAll('form[data-auth]').forEach(function (f) {
    f.addEventListener('submit', function (e) {
      if (f.dataset.auth !== 'register') return;
      var el = f.elements;
      var out = f.querySelector('.form-error');
      if (el.password.value !== el.password2.value) {
        e.preventDefault();
        if (out) {
          out.textContent = 'Konfirmasi password tidak cocok.';
          out.hidden = false;
        }
        el.password2.focus();
      } else if (out) {
        out.textContent = '';
        out.hidden = true;
      }
    });
  });
})();
