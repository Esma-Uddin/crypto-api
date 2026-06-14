from fastapi import FastAPI, HTTPException, Request
import requests
import random
import re
from slowapi import Limiter, _rate_limit_exceeded_handler
from slowapi.util import get_remote_address
from slowapi.errors import RateLimitExceeded

limiter = Limiter(key_func=get_remote_address)
app = FastAPI(title="Micro-SaaS API - Guaranteed Sales Portfolio")
app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)

TIMEOUT = 5

# --- API 1: Live Crypto Price ---
@app.get("/api/crypto-price", summary="Live Crypto Price")
@limiter.limit("30/minute")
def get_crypto_price(request: Request, symbol: str = "BTCUSDT"):
    # İstifadəçinin yazdığı simvolu təmizləyirik
    s = symbol.upper().strip()
    
    # Əgər USDT yoxdursa, avtomatik əlavə edirik (BTC -> BTCUSDT)
    if not s.endswith("USDT"):
        s += "USDT"
    
    # Binance API çağırışı
    spot_url = f"https://api.binance.com/api/v3/ticker/price?symbol={s}"
    
    try:
        response = requests.get(spot_url, timeout=TIMEOUT)
        if response.status_code == 200:
            data = response.json()
            return {"symbol": data["symbol"], "price": float(data["price"]), "market": "Spot", "status": "Live"}
        
        # Əgər Spotda yoxdursa, Futures-a baxırıq
        futures_url = f"https://fapi.binance.com/fapi/v1/ticker/price?symbol={s}"
        futures_response = requests.get(futures_url, timeout=TIMEOUT)
        if futures_response.status_code == 200:
            data = futures_response.json()
            return {"symbol": data["symbol"], "price": float(data["price"]), "market": "Futures", "status": "Live"}
            
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error: {str(e)}")

    raise HTTPException(status_code=400, detail=f"'{symbol}' not found on Binance.")
# --- API 2: Currency Converter ---
@app.get("/api/currency-convert", summary="Live Currency Converter")
@limiter.limit("30/minute")
def convert_currency(request: Request, amount: float, from_currency: str = "USD", to_currency: str = "EUR"):
    try:
        url = f"https://open.er-api.com/v6/latest/{from_currency.upper()}"
        response = requests.get(url, timeout=TIMEOUT)
    except requests.Timeout:
        raise HTTPException(status_code=504, detail="Currency API timed out.")
    except requests.RequestException as e:
        raise HTTPException(status_code=502, detail=f"External API error: {str(e)}")

    if response.status_code != 200:
        raise HTTPException(status_code=400, detail="Failed to fetch currency data.")

    data = response.json()
    rates = data.get("rates", {})
    to_curr = to_currency.upper()

    if to_curr not in rates:
        raise HTTPException(status_code=400, detail="Target currency not found.")

    return {
        "amount": amount,
        "from": from_currency.upper(),
        "to": to_curr,
        "converted_amount": round(float(amount * rates[to_curr]), 4),
        "rate": rates[to_curr]
    }

# --- API 3: IP Geolocation ---
@app.get("/api/ip-lookup", summary="IP Address Lookup")
@limiter.limit("20/minute")
def ip_lookup(request: Request, ip_address: str):
    try:
        url = f"https://ip-api.com/json/{ip_address}"
        response = requests.get(url, timeout=TIMEOUT)
        data = response.json()
    except requests.Timeout:
        raise HTTPException(status_code=504, detail="IP API timed out.")
    except requests.RequestException as e:
        raise HTTPException(status_code=502, detail=f"External API error: {str(e)}")

    if data.get("status") == "fail":
        raise HTTPException(status_code=400, detail="Invalid IP address.")

    proxy_indicators = ["vpn", "proxy", "hosting", "datacenter"]
    is_vpn_proxy = any(word in data.get("isp", "").lower() for word in proxy_indicators)

    return {
        "ip": data["query"],
        "country": data["country"],
        "city": data["city"],
        "isp": data["isp"],
        "is_vpn_proxy": is_vpn_proxy
    }

# --- API 4: Mock Data Generator ---
@app.get("/api/generate-mock-user", summary="Generate Mock User for Testing")
@limiter.limit("60/minute")
def generate_user(request: Request):
    first_names = ["James", "Emma", "Liam", "Olivia", "Noah", "Ava", "William", "Sophia"]
    last_names = ["Smith", "Johnson", "Williams", "Brown", "Jones", "Garcia", "Miller", "Davis"]
    domains = ["gmail.com", "yahoo.com", "outlook.com", "company.net"]

    f_name = random.choice(first_names)
    l_name = random.choice(last_names)
    age = random.randint(18, 65)

    return {
        "first_name": f_name,
        "last_name": l_name,
        "age": age,
        "email": f"{f_name.lower()}.{l_name.lower()}{age}@{random.choice(domains)}",
        "phone": f"+1-555-{random.randint(100,999)}-{random.randint(1000,9999)}"
    }

# --- API 5: Credit Card Validator ---
@app.get("/api/validate-credit-card", summary="Credit Card Number Validation")
@limiter.limit("20/minute")
def validate_card(request: Request, card_number: str):
    digits = [int(x) for x in str(card_number) if x.isdigit()]

    if len(digits) < 13 or len(digits) > 19:
        return {"card_number": card_number, "is_valid": False, "message": "Invalid length"}

    checksum = 0
    for i, d in enumerate(digits[::-1]):
        if i % 2 == 1:
            d *= 2
            if d > 9:
                d -= 9
        checksum += d

    is_valid = (checksum % 10 == 0)
    card_str = "".join(map(str, digits))

    brand = "Unknown"
    if card_str.startswith("4"): brand = "Visa"
    elif re.match(r"^5[1-5]", card_str): brand = "MasterCard"
    elif re.match(r"^3[47]", card_str): brand = "American Express"

    return {
        "card_number": f"**** **** **** {card_str[-4:]}" if len(card_str) >= 4 else card_str,
        "is_valid": is_valid,
        "brand": brand
    }
