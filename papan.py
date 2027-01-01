"""Papan teks di channel: webapp (GitHub Pages) -> tunnel -> console -> edit pesan channel."""
import asyncio, base64, hashlib, hmac, html, json, os, platform, re, sqlite3, time, urllib.request
from urllib.parse import parse_qsl

from aiohttp import ClientSession, web
from pyrogram import enums, filters
from pyrogram.errors import FloodWait, MessageNotModified
from pyrogram.types import InlineKeyboardButton, InlineKeyboardMarkup

MAKS_BARIS, MAKS_HURUF, JEDA_KIRIM = 10, 200, 60
ADMIN = (enums.ChatMemberStatus.OWNER, enums.ChatMemberStatus.ADMINISTRATOR)
db = app = None
terakhir, kunci = {}, {}


def isi(chat):
    return db.execute("SELECT id,nama,teks FROM baris WHERE chat=? ORDER BY id DESC LIMIT ?", (chat, MAKS_BARIS)).fetchall()


def tampilan(chat):
    baris = [f"{i}. <b>{html.escape(n)}</b>: {html.escape(t)}" for i, (_, n, t) in enumerate(isi(chat), 1)]
    return "📋 <b>PAPAN PESAN</b>\n\n" + ("\n\n".join(baris) or "<i>Belum ada pesan.</i>")


def tombol(chat):
    url = f"{os.environ['PAPAN_APP'].strip()}?startapp={chat}"
    return InlineKeyboardMarkup([[InlineKeyboardButton("✍️ Tulis pesan", url=url)]])


async def perbarui(chat):
    # satu channel = satu antrean, diberi jeda supaya tidak kena FloodWait
    async with kunci.setdefault(chat, asyncio.Lock()):
        (msg,) = db.execute("SELECT msg FROM papan WHERE chat=?", (chat,)).fetchone()
        for _ in range(2):
            try:
                await app.edit_message_text(chat, msg, tampilan(chat), parse_mode=enums.ParseMode.HTML, reply_markup=tombol(chat))
                break
            except MessageNotModified:
                break
            except FloodWait as e:
                await asyncio.sleep(e.value + 1)
            except Exception as e:
                print(f"[papan] gagal edit {chat}: {type(e).__name__}", flush=True)
                break
        await asyncio.sleep(3)


def cek_user(init):
    """Verifikasi initData dari Telegram; None bila palsu / kedaluwarsa."""
    try:
        d = dict(parse_qsl(init, keep_blank_values=True))
        tanda = d.pop("hash")
        kunci_rahasia = hmac.new(b"WebAppData", os.environ["BOT_TOKEN"].strip().encode(), hashlib.sha256).digest()
        cek = "\n".join(f"{k}={v}" for k, v in sorted(d.items()))
        if not hmac.compare_digest(hmac.new(kunci_rahasia, cek.encode(), hashlib.sha256).hexdigest(), tanda):
            return None
        if time.time() - int(d["auth_date"]) > 86400:
            return None
        return json.loads(d["user"])
    except (KeyError, ValueError):
        return None


def jawab(ok, pesan):
    return web.json_response({"ok": ok, "pesan": pesan}, headers={"Access-Control-Allow-Origin": "*"})


async def terima(req):
    try:
        d = await req.json()
        chat, teks = int(d["chat"]), " ".join(str(d["teks"]).split())
        user = cek_user(str(d["initData"]))
    except Exception:
        return jawab(False, "Data tidak valid.")
    if not user:
        return jawab(False, "Buka ulang lewat tombol di channel.")
    if not db.execute("SELECT 1 FROM papan WHERE chat=?", (chat,)).fetchone():
        return jawab(False, "Papan tidak ditemukan.")
    if not 0 < len(teks) <= MAKS_HURUF:
        return jawab(False, f"Teks 1-{MAKS_HURUF} huruf.")
    sisa = JEDA_KIRIM - (time.time() - terakhir.get((user["id"], chat), 0))
    if sisa > 0:
        return jawab(False, f"Tunggu {int(sisa) + 1} detik lagi.")
    terakhir[(user["id"], chat)] = time.time()
    with db:
        db.execute("INSERT INTO baris(chat,uid,nama,teks) VALUES(?,?,?,?)",
                   (chat, user["id"], str(user.get("first_name") or "Anonim")[:30], teks))
    asyncio.create_task(perbarui(chat))
    return jawab(True, "Terkirim ✅")


async def admin_channel(m):
    """Ambil channel dari perintah; hanya admin channel itu yang boleh."""
    try:
        chat = await app.get_chat(m.command[1])
        anggota = await app.get_chat_member(chat.id, m.from_user.id)
        if anggota.status in ADMIN:
            return chat.id
        await m.reply("Kamu bukan admin channel itu.")
    except IndexError:
        await m.reply("Contoh:\n/papan @namachannel\n/hapuspesan @namachannel 1")
    except Exception:
        await m.reply("Channel tidak bisa dibuka. Pastikan bot sudah jadi admin di sana.")


async def buat(_, m):
    chat = await admin_channel(m)
    if not chat:
        return
    try:
        msg = await app.send_message(chat, tampilan(chat), parse_mode=enums.ParseMode.HTML, reply_markup=tombol(chat))
    except Exception as e:
        return await m.reply(f"Gagal kirim papan: {type(e).__name__}. Bot harus admin dengan izin kirim pesan.")
    with db:
        db.execute("INSERT OR REPLACE INTO papan VALUES(?,?)", (chat, msg.id))
    await m.reply("Papan sudah dibuat ✅")


async def hapus(_, m):
    chat = await admin_channel(m)
    if not chat:
        return
    try:
        nomor = int(m.command[2])
        assert nomor > 0
        id_baris = isi(chat)[nomor - 1][0]
    except Exception:
        return await m.reply("Nomor pesan tidak ada. Contoh: /hapuspesan @namachannel 1")
    with db:
        db.execute("DELETE FROM baris WHERE id=?", (id_baris,))
    if db.execute("SELECT 1 FROM papan WHERE chat=?", (chat,)).fetchone():
        await perbarui(chat)
    await m.reply("Dihapus ✅")


async def simpan_alamat(url):
    """Tulis alamat tunnel ke alamat.json di repo GitHub Pages."""
    api = f"https://api.github.com/repos/{os.environ['GH_REPO'].strip()}/contents/alamat.json"
    head = {"Authorization": f"Bearer {os.environ['GH_TOKEN'].strip()}", "Accept": "application/vnd.github+json"}
    async with ClientSession(headers=head) as s:
        async with s.get(api) as r:
            sha = (await r.json()).get("sha") if r.status == 200 else None
        data = {"message": "alamat papan", "content": base64.b64encode(json.dumps({"url": url}).encode()).decode()}
        if sha:
            data["sha"] = sha
        async with s.put(api, json=data) as r:
            if r.status in (200, 201):
                print("[papan] alamat tersimpan di GitHub ✅ (aktif 1-2 menit lagi)", flush=True)
            else:
                print(f"[papan] GAGAL simpan ke GitHub ({r.status}). Cek GH_TOKEN dan GH_REPO.", flush=True)


def unduh_cloudflared(path):
    if not os.path.exists(path):
        cpu = "arm64" if platform.machine().lower() in ("aarch64", "arm64") else "amd64"
        print("[papan] mengunduh cloudflared (sekali saja)...", flush=True)
        urllib.request.urlretrieve("https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-linux-" + cpu, path + ".tmp")
        os.replace(path + ".tmp", path)
    os.chmod(path, 0o755)


async def tunnel(folder, port):
    path = os.path.join(folder, "cloudflared")
    while True:
        try:
            await asyncio.to_thread(unduh_cloudflared, path)
            p = await asyncio.create_subprocess_exec(
                path, "tunnel", "--no-autoupdate", "--url", f"http://127.0.0.1:{port}",
                stdout=asyncio.subprocess.DEVNULL, stderr=asyncio.subprocess.PIPE)
            async for garis in p.stderr:
                cocok = re.search(r"https://(?!api\.)[a-z0-9-]+\.trycloudflare\.com", garis.decode(errors="ignore"))
                if cocok:
                    print(f"[papan] tunnel: {cocok[0]}", flush=True)
                    await simpan_alamat(cocok[0])
            await p.wait()
            print("[papan] tunnel berhenti, mencoba lagi 60 detik", flush=True)
        except Exception as e:
            print(f"[papan] tunnel gagal: {type(e).__name__}: {e}", flush=True)
        await asyncio.sleep(60)


def pasang_papan(client):
    global app, db
    kurang = [n for n in ("PAPAN_APP", "GH_REPO", "GH_TOKEN") if not os.environ.get(n, "").strip()]
    if kurang:
        raise SystemExit("PAPAN=1, isi juga di .env: " + ", ".join(kurang))
    app = client
    os.makedirs(os.path.join(os.path.dirname(os.path.abspath(__file__)), "data"), exist_ok=True)
    db = sqlite3.connect(os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "papan.db"))
    db.execute("CREATE TABLE IF NOT EXISTS papan(chat INTEGER PRIMARY KEY, msg INTEGER)")
    db.execute("CREATE TABLE IF NOT EXISTS baris(id INTEGER PRIMARY KEY, chat INTEGER, uid INTEGER, nama TEXT, teks TEXT)")
    app.on_message(filters.private & filters.command("papan"))(buat)
    app.on_message(filters.private & filters.command("hapuspesan"))(hapus)


async def jalankan_papan():
    server = web.Application(client_max_size=16384)
    server.router.add_post("/kirim", terima)
    runner = web.AppRunner(server)
    await runner.setup()
    port = int(os.environ.get("PAPAN_PORT", "").strip() or 8765)
    await web.TCPSite(runner, "127.0.0.1", port).start()
    folder = os.path.dirname(os.path.abspath(__file__))
    return asyncio.create_task(tunnel(folder, port))
