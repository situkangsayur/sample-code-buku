"""Kode 5.2: consumer NATS JetStream di layanan notifikasi.

Consumer durable bertipe pull. Ack dikirim SETELAH pekerjaan selesai
(at-least-once). Pesan yang tidak di-ack dalam ACK_WAIT detik dikirim ulang.
Variabel lingkungan:
  NATS_URL          alamat broker (default nats://localhost:4222)
  DURABLE           nama consumer durable (default notifikasi). Dua proses dengan
                    nama sama berbagi beban; nama berbeda masing-masing dapat salinan.
  JEDA_SEBELUM_ACK  detik menunggu sebelum ack, untuk eksperimen "mati sebelum ack".
  BATCH             jumlah pesan per fetch (default 10; pakai 1 untuk melihat
                    pembagian pesan di antara dua consumer).
"""
import asyncio, json, os

import nats
from nats.errors import TimeoutError as NatsTimeout
from nats.js.api import AckPolicy, ConsumerConfig
from nats.js.errors import NotFoundError

URL = os.environ.get("NATS_URL", "nats://localhost:4222")
STREAM, SUBJEK = "SHOP", "shop.order.created"
SUBJEK_DLQ = "shop.dlq.order.created"
DURABLE = os.environ.get("DURABLE", "notifikasi")
JEDA = float(os.environ.get("JEDA_SEBELUM_ACK", "0"))
BATCH = int(os.environ.get("BATCH", "10"))
MAKS_KIRIM = 5


class FormatRusak(Exception):
    pass


def kirim_notifikasi(id_pesan, pesanan):
    if "id_pesanan" not in pesanan:
        raise FormatRusak(id_pesan)
    print(f"[notif] pesanan {pesanan['id_pesanan']} (pesan {id_pesan})", flush=True)


async def tangani(js, msg):
    id_pesan = (msg.headers or {}).get("Nats-Msg-Id")
    ke = msg.metadata.num_delivered                   # pengiriman ke-berapa
    try:
        pesanan = json.loads(msg.data)
        if ke > 1:
            print(f"[ulang] pengiriman ke-{ke} untuk pesan {id_pesan}", flush=True)
        kirim_notifikasi(id_pesan, pesanan)           # harus idempotent
        await asyncio.sleep(JEDA)
        await msg.ack()                               # SETELAH pekerjaan selesai
    except (FormatRusak, json.JSONDecodeError):
        # poison message: salin ke subject DLQ, lalu hentikan pengiriman ulang
        await js.publish(SUBJEK_DLQ, msg.data, headers=msg.headers)
        await msg.term()
        print(f"[dlq] pesan {id_pesan} dipindah ke {SUBJEK_DLQ}", flush=True)
    except Exception:
        await msg.nak(delay=2)                        # gagal sementara: coba lagi 2 detik lagi


async def main():
    nc = await nats.connect(URL, max_reconnect_attempts=-1)
    js = nc.jetstream()
    for _ in range(30):                               # tunggu stream dibuat producer
        try:
            await js.stream_info(STREAM)
            break
        except NotFoundError:
            await asyncio.sleep(1)
    sub = await js.pull_subscribe(
        SUBJEK, durable=DURABLE, stream=STREAM,
        config=ConsumerConfig(ack_policy=AckPolicy.EXPLICIT,
                              ack_wait=5,             # detik sebelum dikirim ulang
                              max_deliver=MAKS_KIRIM, # batas pengiriman ulang
                              max_ack_pending=10))    # maksimal 10 pesan belum di-ack
    print(f"consumer {DURABLE} menunggu pesan...", flush=True)
    while True:
        try:
            batch = await sub.fetch(BATCH, timeout=5)
        except NatsTimeout:
            continue                                  # belum ada pesan
        for msg in batch:
            await tangani(js, msg)


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("berhenti", flush=True)
