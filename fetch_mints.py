from web3 import Web3
import json

# Setup
rpc_url = "https://mainnet.megaeth.com/rpc"
ca = "0xfb2E87279161E1DABca87a323ddd791D85f1e4a2"

w3 = Web3(Web3.HTTPProvider(rpc_url))
print(f"Connected to MegaETH: {w3.is_connected()}")

if not w3.is_connected():
    exit(1)

# ERC-1155 ABI for Transfer events
abi = [
    {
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
    },
    {
        "anonymous": False,
        "inputs": [
            {"indexed": True, "internalType": "address", "name": "operator", "type": "address"},
            {"indexed": True, "internalType": "address", "name": "from", "type": "address"},
            {"indexed": True, "internalType": "address", "name": "to", "type": "address"},
            {"indexed": False, "internalType": "uint256[]", "name": "ids", "type": "uint256[]"},
            {"indexed": False, "internalType": "uint256[]", "name": "values", "type": "uint256[]"}
        ],
        "name": "TransferBatch",
        "type": "event"
    }
]

contract = w3.eth.contract(address=Web3.to_checksum_address(ca), abi=abi)

latest_block = w3.eth.block_number
print(f"Latest Block: {latest_block}")

# MegaETH might limit the block range for getLogs, let's scan the last 200,000 blocks
start_block = max(0, latest_block - 200000)
print(f"Scanning from block {start_block} to {latest_block}...")

try:
    # We look for mints, where `from` is the zero address.
    # In web3.py event filters, we can pass argument filters.
    # We create filters for TransferSingle and TransferBatch
    single_events = contract.events.TransferSingle.get_logs(from_block=start_block, to_block=latest_block)
    batch_events = contract.events.TransferBatch.get_logs(from_block=start_block, to_block=latest_block)
    
    # Filter for zero address 'from'
    zero_address = "0x0000000000000000000000000000000000000000"
    
    mints_single = [e for e in single_events if e['args']['from'] == zero_address]
    mints_batch = [e for e in batch_events if e['args']['from'] == zero_address]
    
    mints_single_data = []
    for m in mints_single[:50]:
        args = m['args']
        mints_single_data.append({"block": m['blockNumber'], "to": args['to'], "id": args['id'], "amount": args['value']})
        
    mints_batch_data = []
    for m in mints_batch[:50]:
        args = m['args']
        mints_batch_data.append({"block": m['blockNumber'], "to": args['to'], "ids": args['ids'], "amounts": args['values']})
        
    with open("mints.json", "w") as f:
        json.dump({"single": mints_single_data, "batch": mints_batch_data}, f, indent=2)
    print("Saved to mints.json")

except Exception as e:
    print(f"Error while scanning: {e}")
