import datetime
import json
from web3 import Web3

rpc_url = "https://mainnet.megaeth.com/rpc"
ca = "0xfb2E87279161E1DABca87a323ddd791D85f1e4a2"
w3 = Web3(Web3.HTTPProvider(rpc_url))

# 4 PM CET on April 5, 2026
# CET in April is CEST (UTC+2) -> 14:00:00 UTC
target_time = datetime.datetime(2026, 4, 5, 14, 0, 0, tzinfo=datetime.timezone.utc)
target_timestamp = int(target_time.timestamp())
print(f"Target Timestamp: {target_timestamp} ({target_time})")

# Binary search for block
low = 0
high = w3.eth.block_number
print(f"Current Block: {high}")

best_block = high
while low <= high:
    mid = (low + high) // 2
    try:
        block = w3.eth.get_block(mid)
        if block['timestamp'] == target_timestamp:
            best_block = mid
            break
        elif block['timestamp'] < target_timestamp:
            low = mid + 1
            best_block = mid
        else:
            high = mid - 1
    except Exception as e:
        print(f"Error fetching block {mid}: {e}")
        break

print(f"Found block closest to target: {best_block}")
block_info = w3.eth.get_block(best_block)
print(f"Block timestamp: {block_info['timestamp']} (diff: {block_info['timestamp'] - target_timestamp}s)")

# Now fetch logs slightly before and up to a few minutes after
start_block = best_block - 100
end_block = best_block + 5000

print(f"Fetching logs from {start_block} to {end_block}...")

abi = [{
    "anonymous": False,
    "inputs": [
        {"indexed": True, "internalType": "address", "name": "operator", "type": "address"},
        {"indexed": True, "internalType": "address", "name": "from", "type": "address"},
        {"indexed": True, "internalType": "address", "name": "to", "type": "address"},
        {"indexed": False, "internalType": "uint256", "name": "id", "type": "uint256"},
        {"indexed": False, "internalType": "uint256", "name": "value", "type": "uint256"}
    ],
    "name": "TransferSingle",
    "type": "event"
}]

contract = w3.eth.contract(address=Web3.to_checksum_address(ca), abi=abi)

try:
    logs = contract.events.TransferSingle.get_logs(from_block=start_block, to_block=end_block)
    zero_address = "0x0000000000000000000000000000000000000000"
    mints_logs = [log for log in logs if log['args']['from'] == zero_address]
    
    unique_tx_hashes = []
    seen = set()
    for log in mints_logs:
        tx_hash = log['transactionHash'].hex()
        if tx_hash not in seen:
            seen.add(tx_hash)
            unique_tx_hashes.append(tx_hash)

    print(f"Found {len(unique_tx_hashes)} unique mint transactions in this window.")
    
    results = []
    # Analyze the first 50 txs to keep it fast
    for tx_hash in unique_tx_hashes[:50]:
        try:
            tx = w3.eth.get_transaction(tx_hash)
            eth_value = float(Web3.from_wei(tx['value'], 'ether'))
            results.append(eth_value)
        except Exception as e:
            pass

    results.sort()
    for val in results:
        print(f"Mint ETH paid: {val:.6f}")

except Exception as e:
    print(f"Error filtering logs: {e}")
