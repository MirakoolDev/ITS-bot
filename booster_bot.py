"""
ItsTheSeason Booster Sniper Bot
================================
- Minter Contract: 0x95B4Cc4f41d9c9176D731594a3C79Bd99C9B9cd4
- Mint function:   0x4dacf348 = mint(uint256 quantity, address recipient)
- Price reading:   Binary-search via eth_call simulation, starting from last known price
- Strategy:        Poll every new block. When price <= ceiling, fire tx immediately.
                   Bot stops when total ETH spent hits TOTAL_SPEND_LIMIT_ETH.

SETUP:
  1. pip install web3 python-dotenv eth-abi
  2. Create a .env file in this folder:
       PRIVATE_KEY=0xyour_private_key_here
  3. Run: python booster_bot.py
"""

import os
import time
import json
from web3 import Web3
from eth_account import Account
from eth_abi import encode
from dotenv import load_dotenv

load_dotenv()

# ─────────────────────────────────────────────────────────────────────────────
#  CONFIG
# ─────────────────────────────────────────────────────────────────────────────
RPC_URL         = "https://mainnet.megaeth.com/rpc"    # public RPC for polling
TX_RPC_URL      = "https://megaeth-mainnet.g.alchemy.com/v2/lBte0lVjjtwapecTyKWhm"  # Alchemy for sending txs

MINTER_CONTRACT = "0x95B4Cc4f41d9c9176D731594a3C79Bd99C9B9cd4"

# Max to pay per single mint. 0.001 ETH = ~$2.
MAX_PRICE_PER_MINT_ETH = 0.001

# Hard stop: bot stops once total spend reaches this.
TOTAL_SPEND_LIMIT_ETH  = 0.001

# Slippage buffer: we send 5% more than simulated price to avoid under-pay reverts.
SLIPPAGE_BUFFER = 1.05

# Gas limit per tx
GAS_LIMIT = 250_000
# ─────────────────────────────────────────────────────────────────────────────

w3_poll = Web3(Web3.HTTPProvider(RPC_URL))         # for price checks + block watching
w3_tx   = Web3(Web3.HTTPProvider(TX_RPC_URL))       # for sending transactions

MINTER = Web3.to_checksum_address(MINTER_CONTRACT)

PRIVATE_KEY = os.getenv("PRIVATE_KEY")
if not PRIVATE_KEY:
    print("ERROR: No PRIVATE_KEY found in .env file.")
    print("Create a .env file with:  PRIVATE_KEY=0xyourprivatekeyhere")
    exit(1)

account    = Account.from_key(PRIVATE_KEY)
MY_ADDRESS = account.address

# Pre-build static calldata: mint(1, MY_ADDRESS)
MINT_CALLDATA = "0x" + bytes.fromhex("4dacf348").hex() + encode(
    ['uint256', 'address'], [1, Web3.to_checksum_address(MY_ADDRESS)]
).hex()

# ─── State ────────────────────────────────────────────────────────────────────
last_known_price_wei = Web3.to_wei(0.002, 'ether')   # start search from 0.002 ETH


def get_current_price_wei() -> int | None:
    """
    Binary-search the current mint price via eth_call simulation.
    Starts the search window near the last known price for speed.
    Returns minimum wei that doesn't revert, or None on failure.
    """
    global last_known_price_wei

    # Narrow window: search from 50% below to 200% above last known price
    low_wei  = max(0, last_known_price_wei // 2)
    high_wei = last_known_price_wei * 2
    found    = None

    for _ in range(18):  # 18 iterations give sub-1-gwei precision within the window
        if low_wei > high_wei:
            break
        mid_wei = (low_wei + high_wei) // 2
        try:
            w3_poll.eth.call({
                'to':    MINTER,
                'from':  MY_ADDRESS,
                'data':  MINT_CALLDATA,
                'value': mid_wei,
            })
            found    = mid_wei
            high_wei = mid_wei - 1
        except KeyboardInterrupt:
            raise   # let Ctrl+C propagate cleanly
        except Exception:
            low_wei  = mid_wei + 1

    if found:
        last_known_price_wei = found

    return found


def send_mint_tx(price_wei: int) -> str | None:
    """Build, sign and broadcast a single mint transaction via Alchemy."""
    try:
        nonce         = w3_tx.eth.get_transaction_count(MY_ADDRESS, 'pending')
        gas_price     = w3_tx.eth.gas_price
        value_to_send = int(price_wei * SLIPPAGE_BUFFER)

        tx = {
            'chainId':  w3_tx.eth.chain_id,
            'to':       MINTER,
            'from':     MY_ADDRESS,
            'value':    value_to_send,
            'data':     MINT_CALLDATA,
            'gas':      GAS_LIMIT,
            'gasPrice': gas_price,
            'nonce':    nonce,
        }

        signed  = w3_tx.eth.account.sign_transaction(tx, PRIVATE_KEY)
        tx_hash = w3_tx.eth.send_raw_transaction(signed.raw_transaction)
        return tx_hash.hex()
    except Exception as e:
        print(f"  [TX ERROR] {e}")
        return None


# ─── Main loop ────────────────────────────────────────────────────────────────
def main():
    print("=" * 60)
    print("  ItsTheSeason Booster Sniper Bot")
    print("=" * 60)
    print(f"  Wallet:           {MY_ADDRESS}")
    print(f"  Per-mint ceiling: {MAX_PRICE_PER_MINT_ETH} ETH")
    print(f"  Total limit:      {TOTAL_SPEND_LIMIT_ETH} ETH")
    print("=" * 60)

    if not w3_poll.is_connected():
        print("[FATAL] Cannot connect to public RPC.")
        return
    if not w3_tx.is_connected():
        print("[FATAL] Cannot connect to Alchemy RPC.")
        return

    print("[OK] Both RPCs connected.")

    total_spent_eth = 0.0
    total_mints     = 0
    receipt_log     = []
    last_block      = None

    print("[BOT] Checking price immediately...\n")

    while True:
        remaining_budget_eth = TOTAL_SPEND_LIMIT_ETH - total_spent_eth
        if remaining_budget_eth <= 0:
            print(f"[DONE] Total spend limit ({TOTAL_SPEND_LIMIT_ETH} ETH) reached. Stopping.")
            break

        # ── Wait for a new block ──────────────────────────────────────────────
        try:
            current_block = w3_poll.eth.block_number
        except Exception:
            time.sleep(0.5)
            continue

        if current_block == last_block:
            time.sleep(0.05)   # poll every 50ms until new block
            continue

        last_block = current_block
        print(f"[Block {current_block}] Checking price...", end=" ", flush=True)

        # ── Get current price ─────────────────────────────────────────────────
        price_wei = get_current_price_wei()

        if price_wei is None:
            print("price sim failed.")
            continue

        price_eth = float(Web3.from_wei(price_wei, 'ether'))
        print(
            f"{price_eth:.6f} ETH  |  "
            f"Spent: {total_spent_eth:.6f} / {TOTAL_SPEND_LIMIT_ETH} ETH"
        )

        # ── Fire if within ceiling ────────────────────────────────────────────
        effective_price_eth = price_eth * SLIPPAGE_BUFFER
        if price_eth <= MAX_PRICE_PER_MINT_ETH and effective_price_eth <= remaining_budget_eth:
            print(f"  >>> FIRING! Price {price_eth:.6f} ETH is under ceiling!")
            tx_hash = send_mint_tx(price_wei)

            if tx_hash:
                total_spent_eth += effective_price_eth
                total_mints     += 1
                receipt_log.append({
                    "block":        current_block,
                    "tx_hash":      tx_hash,
                    "simulated_eth": price_eth,
                    "sent_eth":     effective_price_eth,
                })
                print(f"  [OK]  Tx: 0x{tx_hash}")
                print(f"        Mints: {total_mints} | Spent: {total_spent_eth:.6f} ETH")

                with open("bot_receipts.json", "w") as f:
                    json.dump(receipt_log, f, indent=2)

    print(f"\n[SUMMARY] {total_mints} mints | {total_spent_eth:.6f} ETH total spent")


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\n[STOPPED] Bot shut down by user.")
