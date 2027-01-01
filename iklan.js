// Iklan (dikelola lewat /iklan di bot). Dipakai papan.html, ucapan.html, buat.html: cukup ada <div id="iklan">.
(() => {
  const kotak = document.getElementById("iklan"), TAMPIL = 8;
  const tg = window.Telegram && window.Telegram.WebApp;
  const gaya = document.createElement("style");
  gaya.textContent = `#iklan{display:flex;flex-wrap:wrap;justify-content:center;gap:2px 14px;margin-top:18px}
#iklan button{background:none;border:0;cursor:pointer;font-family:system-ui,sans-serif;padding:5px 2px;max-width:100%;overflow:hidden;white-space:nowrap;text-overflow:ellipsis;font-size:13px;font-weight:800;letter-spacing:.3px;text-shadow:0 1px 3px #000a}
#iklan button::before{content:"✦ ";font-size:10px}
#iklan button:nth-child(4n+1){color:#ffe45e}#iklan button:nth-child(4n+2){color:#7dffd4}#iklan button:nth-child(4n+3){color:#9be7ff}#iklan button:nth-child(4n){color:#ffc6a8}
#iklan button.sembunyi{display:none}#iklan button.lagi{color:#fff;text-decoration:underline}#iklan button.lagi::before{content:none}`;
  document.head.append(gaya);
  const tombol = (teks, aksi) => {
    const b = document.createElement("button");
    b.type = "button"; b.textContent = teks; b.onclick = () => aksi(b);
    kotak.append(b);
    return b;
  };
  const buka = link => /^https?:\/\/t\.me\//.test(link) ? tg.openTelegramLink(link.replace("http:", "https:")) : tg.openLink(link);
  fetch("alamat.json?t=" + Date.now(), {cache: "no-store"}).then(r => r.json())
    .then(a => fetch(a.url + "/iklan")).then(r => r.json()).then(daftar => {
      daftar.forEach(([nama, link], i) => {
        const b = tombol(nama, () => buka(link));
        if (i >= TAMPIL) b.className = "sembunyi";
      });
      if (daftar.length > TAMPIL) tombol(`+${daftar.length - TAMPIL} lainnya`, b => {
        kotak.querySelectorAll(".sembunyi").forEach(x => x.classList.remove("sembunyi"));
        b.remove();
      }).className = "lagi";
    }).catch(() => {});
})();
