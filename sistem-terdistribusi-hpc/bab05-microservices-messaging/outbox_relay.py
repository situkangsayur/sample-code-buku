"""Kode 5.7 dan Algoritma 5.2: transactional outbox dan relay polling.

Basis data memakai SQLite agar mudah dijalankan; di produksi pakai PostgreSQL
(SELECT ... FOR UPDATE SKIP LOCKED). Relay menerbitkan ke NATS JetStream
(NATS_URL, default nats://localhost:4222) dengan header Nats-Msg-Id = id outbox,
atau hanya mencetak bila dijalankan dengan --cetak.

Pemakaian:
  python outbox_relay.py --cetak        # tanpa broker
  python outbox_relay.py                # terbitkan ke JetStream di localhost
  python outbox_relay.py --ulang        # tandai semua baris belum terkirim lalu terbitkan
                                        # lagi: JetStream membuang duplikatnya
"""
import asyncio, json, os, sqlite3, sys, time, uuid

db = sqlite3.connect("pesanan.db", isolation_level=None)
db.executescript("""
CREATE TABLE IF NOT EXISTS pesanan (id INTEGER PRIMARY KEY, id_pelanggan INTEGER,
  total INTEGER, status TEXT);
CREATE TABLE IF NOT EXISTS outbox (id TEXT PRIMARY KEY, topik TEXT NOT NULL,
  kunci TEXT NOT NULL, isi TEXT NOT NULL,
  dibuat REAL NOT NULL, terkirim REAL);
""")


def buat_pesanan(id_pesanan: int, pelanggan: int, total: int) -> None:
    """Satu transaksi lokal: baris pesanan DAN event-nya, atau tidak keduanya."""
    ev = {"tipe": "PesananDibuat", "id_pesanan": id_pesanan, "total": total}
    db.execute("BEGIN")
    db.execute("INSERT OR IGNORE INTO pesanan VALUES (?, ?, ?, 'MENUNGGU')",
               (id_pesanan, pelanggan, total))
    db.execute("INSERT INTO outbox (id, topik, kunci, isi, dibuat) VALUES (?, ?, ?, ?, ?)",
               (str(uuid.uuid4()), "shop.order.created", str(id_pesanan), json.dumps(ev), time.time()))
    db.execute("COMMIT")


async def penerbit():
    if "--cetak" in sys.argv:
        async def cetak(e):
            print(f"[terbit] {e[1]} key={e[2]} id={e[0]} {e[3]}")
        return cetak, None
    import nats
    from nats.js.api import StreamConfig
    nc = await nats.connect(os.environ.get("NATS_URL", "nats://localhost:4222"))
    js = nc.jetstream()
    try:                                       # stream SHOP sama dengan producer_nats.py
        await js.add_stream(StreamConfig(name="SHOP", subjects=["shop.>"],
                                         duplicate_window=120))
    except Exception:
        pass                                   # sudah ada
    async def terbit(e):
        ack = await js.publish(e[1], e[3].encode(),
                               headers={"Nats-Msg-Id": e[0]})  # id outbox = id pesan
        status = "duplikat, dibuang" if ack.duplicate else f"seq {ack.seq}"
        print(f"[terbit] {e[1]} id={e[0][:8]} {status}")
    return terbit, nc


async def relay(terbit, batch=50, jeda=0.5, putaran=3):
    for _ in range(putaran):                   # di produksi: loop tanpa akhir
        baris = db.execute("SELECT id, topik, kunci, isi FROM outbox WHERE terkirim IS NULL "
                           "ORDER BY dibuat LIMIT ?", (batch,)).fetchall()
        for e in baris:
            await terbit(e)                    # menunggu PubAck: pesan sudah disimpan broker
            # at-least-once: bila mati di sini, baris terbit ulang; Nats-Msg-Id mencegah ganda
            db.execute("UPDATE outbox SET terkirim = ? WHERE id = ?", (time.time(), e[0]))
        if not baris:
            await asyncio.sleep(jeda)


async def main():
    if "--ulang" in sys.argv:                  # simulasi relay mati sebelum UPDATE
        db.execute("UPDATE outbox SET terkirim = NULL")
    else:
        for i in range(5):
            buat_pesanan(1000 + i, 77, 25000 + i)
    terbit, nc = await penerbit()
    await relay(terbit)
    if nc:
        await nc.close()
    sisa = db.execute("SELECT COUNT(*) FROM outbox WHERE terkirim IS NULL").fetchone()[0]
    print(f"outbox belum terkirim: {sisa}")


if __name__ == "__main__":
    asyncio.run(main())
