# Bab 5 - Arsitektur Aplikasi, Microservices, dan Messaging

Contoh kode untuk Bab 5 buku *Sistem Terdistribusi dan Komputasi Berkinerja Tinggi*.

| Berkas | Isi | Kaitan di buku |
|---|---|---|
| `producer_nats.py` | Producer NATS JetStream: stream `SHOP` (`shop.>`), header `Nats-Msg-Id`, opsi `--dobel` untuk melihat dedup | Kode 5.1 |
| `consumer_nats.py` | Consumer durable (pull) dengan ack setelah proses, `ack_wait`, `max_deliver`, `max_ack_pending`, nak/term, DLQ | Kode 5.2 |
| `docker-compose.yml`, `notifikasi/` | NATS 2.10 (JetStream), nats-box (CLI), Kafka 4 mode KRaft, layanan notifikasi | Kode 5.3, 5.5 |
| `kafka_pesanan.py` | Producer ber-key dan consumer group dengan commit manual | Kode 5.4 |
| `consumer_idempoten.py` | Deduplication dalam satu transaksi (SQLite, tanpa broker) | Kode 5.6, Algoritma 5.1 |
| `outbox_relay.py` | Transactional outbox dan relay polling ke JetStream (`Nats-Msg-Id` = id outbox; `--ulang` memperlihatkan duplikat dibuang) | Kode 5.7, Algoritma 5.2 |
| `saga_orkestrator.py` | Orchestrator saga dengan kompensasi (simulasi) | Algoritma 5.3 |
| `retry_backoff.py` | Retry dengan exponential backoff dan full jitter | Kode 5.8 |
| `breaker/` | Circuit breaker Go (sony/gobreaker) dengan layanan palsu | Kode 5.9 |

## Menjalankan

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

# tanpa broker
python consumer_idempoten.py
python outbox_relay.py --cetak
python saga_orkestrator.py gagal
python retry_backoff.py
(cd breaker && go run .)

# dengan broker
docker compose up -d nats kafka
python producer_nats.py 1000
python consumer_nats.py
python producer_nats.py 3 --dobel          # 3 pesan baru, 3 dibuang sebagai duplikat
python outbox_relay.py && python outbox_relay.py --ulang
python kafka_pesanan.py kirim 20
python kafka_pesanan.py baca notifikasi
python kafka_pesanan.py baca analitik
```

## Praktikum ketahanan (Subbab 5.11)

1. Matikan consumer, kirim 100 pesan (`python producer_nats.py 100`), nyalakan lagi. Semua pesan harus
   terproses karena consumer durable `notifikasi` mengingat posisinya di stream.
2. Jalankan `JEDA_SEBELUM_ACK=10 python consumer_nats.py`, kirim satu pesan, lalu hentikan consumer
   dengan Ctrl+C sebelum 10 detik. Nyalakan lagi: setelah `ack_wait` (5 detik) pesan yang sama dikirim
   ulang dan tercetak `[ulang] pengiriman ke-2` (at-least-once).
3. Jalankan dua consumer dengan nama durable sama (`BATCH=1 JEDA_SEBELUM_ACK=0.5 python consumer_nats.py`
   di dua terminal) dan amati pembagian pesan (competing consumers). Lalu jalankan
   `DURABLE=analitik python consumer_nats.py`: consumer baru ini membaca seluruh isi stream dari awal (pub-sub
   dan replay).
4. Kafka: topik dibuat dengan 3 partition (`KAFKA_NUM_PARTITIONS`); baca dengan dua grup berbeda,
   lalu baca ulang dari awal dengan nama grup baru.

Monitoring NATS: http://localhost:8222 (`/jsz?streams=true&consumers=true` untuk isi JetStream).
CLI `nats` tersedia lewat nats-box:

```bash
docker compose run --rm nats-box nats stream ls
docker compose run --rm nats-box nats consumer info SHOP notifikasi
docker compose run --rm nats-box nats stream view SHOP
```

Bersihkan: `docker compose down -v`.
