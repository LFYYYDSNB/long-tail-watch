"""Minimal Solana JSON-RPC client (public mainnet endpoint, no key).

Used to ground CoinGecko data on-chain: a token's mint address from
CoinGecko is checked against the real chain (does the mint account exist,
what is its supply/decimals). Every check is a read-only RPC call.
"""
import json
import os
import time
import urllib.request

DEFAULT_RPC = "https://api.mainnet-beta.solana.com"


class SolanaRpcError(Exception):
    pass


class SolanaClient:
    def __init__(self, rpc_url=None):
        self.rpc_url = rpc_url or os.environ.get("SOLANA_RPC_URL") or DEFAULT_RPC

    def _call(self, method, params):
        payload = json.dumps(
            {"jsonrpc": "2.0", "id": 1, "method": method, "params": params}
        ).encode()
        req = urllib.request.Request(
            self.rpc_url, data=payload, headers={"Content-Type": "application/json"}
        )
        try:
            with urllib.request.urlopen(req, timeout=20) as resp:
                out = json.loads(resp.read().decode("utf-8"))
        except Exception as e:
            raise SolanaRpcError(f"RPC {method} failed: {e}")
        if "error" in out:
            raise SolanaRpcError(f"RPC {method} error: {out['error']}")
        return out["result"]

    def mint_info(self, mint_address):
        """Return dict(decimals, supply, exists) for a token mint, or
        exists=False when the address is not a token mint on-chain."""
        try:
            acc = self._call(
                "getAccountInfo",
                [mint_address, {"encoding": "jsonParsed"}],
            )
        except SolanaRpcError:
            return {"mint": mint_address, "exists": False}
        if not acc or not acc.get("value"):
            return {"mint": mint_address, "exists": False}
        parsed = acc["value"].get("data", {}).get("parsed", {})
        if parsed.get("type") != "mint":
            return {"mint": mint_address, "exists": False}
        info = parsed.get("info", {})
        supply = None
        for _ in range(2):
            try:
                sup = self._call("getTokenSupply", [mint_address])
                supply = (sup.get("value") or {}).get("uiAmount")
                break
            except SolanaRpcError:
                supply = None
                time.sleep(2)
        return {
            "mint": mint_address,
            "exists": True,
            "decimals": info.get("decimals"),
            "supply": supply,
            "mint_authority": info.get("mintAuthority"),
            "freeze_authority": info.get("freezeAuthority"),
        }
