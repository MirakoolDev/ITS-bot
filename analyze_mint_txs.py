import json
from web3 import Web3

rpc_url = "https://mainnet.megaeth.com/rpc"
ca = "0xfb2E87279161E1DABca87a323ddd791D85f1e4a2"
w3 = Web3(Web3.HTTPProvider(rpc_url))

# load mints.json
mints = []
with open("mints.json", "r") as f:
    data = json.load(f)
    mints = data.get("single", [])

# Find transaction hashes for these blocks
# Wait, mints.json doesn't have tx hashes, but we can query logs again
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

start_block = min(m['block'] for m in mints) if mints else w3.eth.block_number - 10000
end_block = max(m['block'] for m in mints) if mints else w3.eth.block_number

print(f"Fetching logs from {start_block} to {end_block} to get Tx Hashes...")
logs = contract.events.TransferSingle.get_logs(from_block=start_block, to_block=end_block)
zero_address = "0x0000000000000000000000000000000000000000"
mints_logs = [log for log in logs if log['args']['from'] == zero_address]

# Analyze the first 10 txs
unique_tx_hashes = set(log['transactionHash'].hex() for log in mints_logs)
print(f"Found {len(unique_tx_hashes)} unique mint transactions.")

results = []
for tx_hash in list(unique_tx_hashes)[:50]:
    try:
        tx = w3.eth.get_transaction(tx_hash)
        receipt = w3.eth.get_transaction_receipt(tx_hash)
        
        # Check ETH value
        eth_value = Web3.from_wei(tx['value'], 'ether')
        
        # Check ERC20 transfers in receipt (Transfer event signature)
        erc20_transfer_sig = "0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef"
        token_transfers = []
        for log in receipt['logs']:
            if log['topics'] and log['topics'][0].hex() == erc20_transfer_sig:
                if len(log['topics']) == 3: # likely ERC20
                    token_address = log['address']
                    val = int(log['data'].hex(), 16)
                    token_transfers.append({"token": token_address, "amount": val})
                    
        results.append({
            "tx_hash": tx_hash,
            "eth_value": float(eth_value),
            "token_transfers": token_transfers
        })
    except Exception as e:
        pass

with open("analysis.json", "w", encoding="utf-8") as f:
    json.dump(results, f, indent=2)
print("Analysis saved to analysis.json")
