# HP stock checker

Checks an HP product page (French store) every 15 minutes with GitHub Actions and sends a Discord message when the product is in stock.

## Setup

Add these two repository secrets under **Settings → Secrets and variables → Actions**:

| Secret name | Content |
| --- | --- |
| `PRODUCT_URL` | Address of the product page |
| `DISCORD_WEBHOOK_URL` | Discord webhook that receives the alert |

To test it, open **Actions → Check stock → Run workflow**.

If HP changes its page, edit the selectors and texts at the top of `check_stock.py`.
