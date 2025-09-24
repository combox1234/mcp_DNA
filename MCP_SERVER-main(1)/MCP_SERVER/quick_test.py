#!/usr/bin/env python3
"""Quick test script to verify the MCP server is working correctly."""

import httpx
import json

API_KEY = "mcp-key-dev-123"
BASE_URL = "http://localhost:8000"
headers = {"X-API-Key": API_KEY}

def test_endpoint(client, endpoint, method="GET", json_data=None):
    """Test a single endpoint."""
    try:
        if method == "GET":
            resp = client.get(f"{BASE_URL}{endpoint}", headers=headers)
        else:
            resp = client.post(f"{BASE_URL}{endpoint}", headers=headers, json=json_data)
        
        print(f"✓ {method} {endpoint} - Status: {resp.status_code}")
        
        if resp.status_code == 200:
            try:
                result = resp.json()
                if endpoint == "/":
                    print(f"  Server: {result.get('message', 'Unknown')}")
                elif endpoint == "/health":
                    print(f"  Health: {result.get('status', 'Unknown')}")
                return True
            except:
                print(f"  Response: {resp.text[:100]}...")
                return True
        else:
            print(f"  Error: {resp.text}")
            return False
            
    except Exception as e:
        print(f"✗ {method} {endpoint} - Error: {e}")
        return False

def main():
    """Run quick tests on the MCP server."""
    print("🧪 Quick MCP Server Test")
    print("-" * 40)
    
    with httpx.Client(timeout=10.0) as client:
        # Test basic endpoints
        test_endpoint(client, "/")
        test_endpoint(client, "/health")
        test_endpoint(client, "/docs")
        
        # Test API endpoints
        test_endpoint(client, "/api/v1/codegen/capabilities")
        test_endpoint(client, "/api/v1/debugger/capabilities")
        
        # Test a simple generation request
        payload = {
            "model": "aiden-7b",
            "prompt": "Hello world",
            "context": {"language": "python"}
        }
        test_endpoint(client, "/api/v1/codegen/generate", "POST", payload)
    
    print("-" * 40)
    print("✅ Quick test completed!")

if __name__ == "__main__":
    main()