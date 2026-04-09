"""
Simulate a mint call to see what the current ETH cost would be.
If the simulation succeeds: price = whatever value we pass that doesn't revert.
If it reverts: price is too low or too high.

Strategy: binary search via simulation to find the minimum ETH that won't revert.
Alternatively: just try calling with a value and see if it reverts.
"""
from web3 import Web3

w3 = Web3(Web3.HTTPProvider("https://mainnet.megaeth.com/rpc"))
MINTER = Web3.to_checksum_address("0x95B4Cc4f41d9c9176D731594a3C79Bd99C9B9cd4")
MY_ADDRESS = Web3.to_checksum_address("0xb4769e356085282fFC0fE001aB867478b77e57BC")  # example known wallet

# Build the calldata for mint(1, address)
from eth_abi import encode
calldata = bytes.fromhex("4dacf348") + encode(['uint256', 'address'], [1, MY_ADDRESS])

# Binary search: find the minimum value (in wei) that doesn't cause a revert
# We know historical mints paid 0.0012 ETH = 1_200_000_000_000_000 wei
# Start with 0.003 ETH as upper bound (definitely enough)
low_wei  = 0
high_wei = Web3.to_wei(0.005, 'ether')

print("Binary searching for current mint price via eth_call simulation...")

found = None
for i in range(25):  # 25 iterations → precision to ~1 wei
    mid_wei = (low_wei + high_wei) // 2
    try:
        w3.eth.call({
            'to': MINTER,
            'from': MY_ADDRESS,
            'data': '0x' + calldata.hex(),
            'value': mid_wei,
        })
        # Call succeeded: price can be paid with mid_wei
        found = mid_wei
        high_wei = mid_wei - 1
    except Exception:
        # Reverted: not enough value
        low_wei = mid_wei + 1

if found is not None:
    eth_price = Web3.from_wei(found, 'ether')
    print(f"Current price is approximately: {found} wei = {eth_price:.8f} ETH")
else:
    print("Could not determine price via simulation (all calls reverted).")
