"""Kode 5.1: producer NATS JetStream di layanan pesanan.

Pemakaian: python producer_nats.py [jumlah] [--dobel]   (default 10 pesan)
  --dobel  terbitkan setiap pesan dua kali dengan Nats-Msg-Id yang sama
           untuk melihat deduplication di JetStream.
Alamat broker diambil dari NATS_URL (default nats://localhost:4222).
"""
import asyncio, json, os, sys, uuid

import nats
from nats.js.api import StorageType, StreamConfig
from nats.js.errors import BadRequestError

URL = os.environ.get("NATS_URL", "nats://localhost:4222")
STREAM = "SHOP"
SUBJEK = "shop.order.created"


async def pastikan_stream(js) -> None:
    """Stream SHOP menangkap semua subject shop.> dan menyimpannya di disk."""
    cfg = StreamConfig(name=STREAM, subjects=["shop.>"], storage=StorageType.FILE,
                       max_age=24 * 3600,          # retensi 24 jam
                       duplicate_window=120)       # jendela dedup Nats-Msg-Id 2 menit
    try:
        await js.add_stream(cfg)
    except BadRequestError:                        # sudah ada dengan konfigurasi lain
        await js.update_stream(cfg)


async def main(jumlah: int, dobel: bool) -> None:
    nc = await nats.connect(URL)
    js = nc.jetstream()
    await pastikan_stream(js)
    baru = duplikat = 0
    for i in range(jumlah):
        pesan = {"id_pesanan": 1000 + i, "total": 25000 + i}
        id_pesan = str(uuid.uuid4())               # dipakai JetStream dan consumer untuk dedup
        for _ in range(2 if dobel else 1):
            ack = await js.publish(SUBJEK, json.dumps(pesan).encode(),
                                   headers={"Nats-Msg-Id": id_pesan})
            # publish selesai setelah broker menyimpan pesan dan membalas PubAck
            if ack.duplicate:
                duplikat += 1
            else:
                baru += 1
    print(f"terkirim ke {SUBJEK}: {baru} pesan baru, {duplikat} dibuang sebagai duplikat"
          f" (seq terakhir {ack.seq})")
    await nc.close()


if __name__ == "__main__":
    angka = [a for a in sys.argv[1:] if a.isdigit()]
    asyncio.run(main(int(angka[0]) if angka else 10, "--dobel" in sys.argv))
