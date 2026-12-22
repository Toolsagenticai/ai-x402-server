import asyncio
import base64
import io
from PIL import Image
from eth_account import Account
from x402.client import x402Client
from x402.http.clients.httpx import x402HttpxClient
from x402.mechanisms.evm.exact import ExactEvmClientScheme

PRIVATE_KEY = "d06b3cc2c92f407d264a800ab071b2fa81f46b3da54c6deb5295501bb3b42039"
BASE = "https://" + "toolsagenticai.my.id"

async def main():
    pk = PRIVATE_KEY if PRIVATE_KEY.startswith("0x") else "0x" + PRIVATE_KEY
    account = Account.from_key(pk)
    client = x402Client()
    client.register("eip155:8453", ExactEvmClientScheme(account))

    async with x402HttpxClient(client, timeout=60.0) as http:
        # 1. Uji Jasa Audit Token ($0.02 USDC)
        url_audit = BASE + "/" + "token" + "-" + "security"
        print("\n[1/3] Menguji:", url_audit)
        r1 = await http.post(url_audit, json={"contract_code": "pragma solidity ^0.8.0; contract SafeToken { uint256 public supply = 1000; }"})
        print("Status Kode:", r1.status_code)
        print("Hasil Audit:", str(r1.text)[:180])

        # 2. Uji Jasa Penghapus Latar Belakang ($0.003 USDC)
        url_bg = BASE + "/" + "remove" + "-" + "bg"
        print("\n[2/3] Menguji:", url_bg)
        img = Image.new("RGB", (100, 100), color="red")
        buf = io.BytesIO()
        img.save(buf, format="PNG")
        b64 = base64.b64encode(buf.getvalue()).decode()
        r2 = await http.post(url_bg, json={"image_base64": b64})
        print("Status Kode:", r2.status_code, "| Ukuran File PNG:", len(r2.content), "bytes")

        # 3. Uji Jasa Pembuat Thumbnail 9:16 ($0.02 USDC)
        url_img = BASE + "/" + "generate" + "-" + "9-16"
        print("\n[3/3] Menguji:", url_img, "(Tunggu ~5-15 detik, chip M4 sedang merender gambar...)")
        r3 = await http.post(url_img, json={"prompt": "minimalist golden bitcoin coin on dark table"})
        print("Status Kode:", r3.status_code, "| Ukuran Gambar 9:16:", len(r3.content), "bytes")
        if r3.status_code == 200:
            open("hasil_thumbnail_test.png", "wb").write(r3.content)
            print("Gambar tersimpan sebagai: hasil_thumbnail_test.png")

asyncio.run(main())
