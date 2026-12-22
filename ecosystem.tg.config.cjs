module.exports = {
  apps: [
    {
      name: "x402-tg-critical",
      script: "./run_tg_critical.sh",
      interpreter: "/bin/zsh",
      cron_restart: "*/5 * * * *",
      autorestart: false,
      watch: false
    },
    {
      name: "x402-tg-digest-morning",
      script: "./run_tg_digest.sh",
      interpreter: "/bin/zsh",
      cron_restart: "0 7 * * *",
      autorestart: false,
      watch: false,
      env: { DIGEST_WINDOW: "night" }
    },
    {
      name: "x402-tg-digest-night",
      script: "./run_tg_digest.sh",
      interpreter: "/bin/zsh",
      cron_restart: "0 23 * * *",
      autorestart: false,
      watch: false,
      env: { DIGEST_WINDOW: "day" }
    }
  ]
};
