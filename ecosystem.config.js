module.exports = {
  apps: [
    {
      name: "ai-api-server",
      cwd: "/Users/" + process.env.USER + "/ai-x402-server",
      script: "./venv/bin/uvicorn",
      args: "server:app --host 127.0.0.1 --port 8000",
      interpreter: "none",
      autorestart: true
    },
    {
      name: "cloudflare-tunnel",
      script: "/opt/homebrew/bin/cloudflared",
      args: "tunnel run --token eyJhIjoiMmMzNjcwMzI2OTI1YzI1NzE2ZDMxY2IzODQwN2Q1MzEiLCJ0IjoiZWNmMjM5NzgtNGM0MS00NDA2LTk4YTktNzhmZmUwYmExOTM3IiwicyI6Ik9EVTBNV1l4T0RFdE1HVmpOQzAwTkRGaUxXRm1NekV0TURjM1pEVTNZemRrTnpBdyJ9",
      interpreter: "none",
      autorestart: true
    }
  ]
};
