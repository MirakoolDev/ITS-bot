import json
import concurrent.futures
from web3 import Web3

# Use the public RPC for fast, massive log scraping (50,000 blocks/chunk)
public_rpc_url = "https://mainnet.megaeth.com/rpc"
# Use Alchemy for fetching pruned/forgotten historical transaction data
alchemy_rpc_url = "https://megaeth-mainnet.g.alchemy.com/v2/lBte0lVjjtwapecTyKWhm"

ca = "0x0d2de3b0fbb28e7a3944264adf0c8a63094c8204"

w3_public = Web3(Web3.HTTPProvider(public_rpc_url))
w3_alchemy = Web3(Web3.HTTPProvider(alchemy_rpc_url))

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

contract_public = w3_public.eth.contract(address=Web3.to_checksum_address(ca), abi=abi)

def main():
    latest_block = w3_public.eth.block_number
    # The user tested this from block 8972345
    start_block = 8972345 
    
    print(f"Scraping mints from block {start_block} to {latest_block}...")
    
    zero_address = "0x0000000000000000000000000000000000000000"
    all_logs = []
    chunk_size = 50000
    
    # Fetch logs in chunks from the PUBLIC rpc
    for chunk_start in range(start_block, latest_block + 1, chunk_size):
        chunk_end = min(chunk_start + chunk_size - 1, latest_block)
        print(f"Fetching logs: {chunk_start} -> {chunk_end}")
        try:
            logs = contract_public.events.TransferSingle.get_logs(from_block=chunk_start, to_block=chunk_end)
            mints = [log for log in logs if log['args']['from'] == zero_address]
            all_logs.extend(mints)
        except Exception as e:
            print(f"Error fetching logs for chunk {chunk_start}-{chunk_end}: {e}")
            
    # Get unique tx hashes
    unique_txs = {}
    for log in all_logs:
        tx_hash = log['transactionHash'].hex()
        block_num = log['blockNumber']
        if tx_hash not in unique_txs:
            unique_txs[tx_hash] = block_num

    print(f"Found {len(unique_txs)} unique mint transactions! Pricing them out via Alchemy now...")

    results = []
    # Function to fetch transaction data using ALCHEMY
    def fetch_tx_data(tx_hash, block_num):
        try:
            tx = w3_alchemy.eth.get_transaction(tx_hash)
            eth_value = float(Web3.from_wei(tx['value'], 'ether'))
            return {
                "tx_hash": tx_hash,
                "block": block_num,
                "eth_paid": eth_value
            }
        except Exception as e:
            print(f"Error for tx {tx_hash}: {e}")
            return None

    completed = 0
    with concurrent.futures.ThreadPoolExecutor(max_workers=10) as executor:
        futures = {executor.submit(fetch_tx_data, tx, b): tx for tx, b in unique_txs.items()}
        for future in concurrent.futures.as_completed(futures):
            res = future.result()
            if res:
                results.append(res)
            completed += 1
            if completed % 100 == 0:
                print(f"Processed {completed}/{len(unique_txs)}")

    results.sort(key=lambda x: x['block'])
    
    output_filename = "all_mints_historical.json"
    with open(output_filename, "w", encoding="utf-8") as f:
        json.dump(results, f, indent=2)
        
    print(f"\nDone! Extracted prices for {len(results)} transactions.")
    print(f"Data saved to -> {output_filename}")

if __name__ == "__main__":
    main()
