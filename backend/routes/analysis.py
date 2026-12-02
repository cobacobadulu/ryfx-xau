# ============================================
# RYFX XAU — AI ANALYSIS ROUTES
# INSTANT EMA ANALYSIS (WITH CACHE)
# ============================================

import math
import logging

from datetime import datetime, timezone

from fastapi import APIRouter, HTTPException
from pydantic import ValidationError

from config import settings
from models.analysis import AnalysisRequest, AnalysisResult
from services.market_data import get_market_candles, get_market_data
from services.technical_analysis import analyze_market
from services.ai_engine import analyze_xauusd
from routes.history import save_analysis

logger = logging.getLogger("ryfx.analysis")

router = APIRouter(prefix="/analysis", tags=["AI Market Analysis"])

# ============================================
# CONFIGURATION
# ============================================

MINIMUM_CANDLES = 200
REQUEST_CANDLES = 200 # Turunkan sedikit agar cache cepat terisi

SUPPORTED_TIMEFRAMES = {"1m", "5m", "15m", "30m", "1h", "4h", "1d"}
SUPPORTED_ANALYSIS_TYPES = {"scalping", "intraday", "swing"} # Sesuai dropdown baru

# ============================================
# HELPERS
# ============================================

def current_timestamp():
    return datetime.now(timezone.utc).isoformat()

def valid_price(value):
    if value is None or isinstance(value, bool): return False
    try:
        price = float(value)
        return math.isfinite(price) and price > 0
    except (TypeError, ValueError, OverflowError): return False

def validate_analysis_request(request):
    if request.symbol != "XAUUSD":
        raise HTTPException(status_code=400, detail="Only XAUUSD analysis is supported.")
    if request.timeframe not in SUPPORTED_TIMEFRAMES:
        raise HTTPException(status_code=422, detail="Unsupported analysis timeframe.")
    if request.analysis_type not in SUPPORTED_ANALYSIS_TYPES:
        raise HTTPException(status_code=422, detail="Unsupported analysis type.")

def validate_candle_data(candles):
    if not isinstance(candles, list): raise ValueError("Invalid market candle response.")
    if len(candles) < MINIMUM_CANDLES:
        raise HTTPException(status_code=503, detail="Insufficient candle data. At least 200 candles are required.")
    
    previous_timestamp = None
    for candle in candles:
        if not isinstance(candle, dict): raise ValueError("Invalid candle data.")
        timestamp = candle.get("time")
        if isinstance(timestamp, bool) or not isinstance(timestamp, (int, float)) or not math.isfinite(timestamp) or timestamp <= 0:
            raise ValueError("Invalid candle timestamp.")
        if previous_timestamp is not None and timestamp <= previous_timestamp:
            raise ValueError("Candle timestamps must be chronological.")
        previous_timestamp = timestamp
        
        for field in ("open", "high", "low", "close"):
            if not valid_price(candle.get(field)): raise ValueError(f"Invalid candle {field} price.")

# ============================================
# MAIN ANALYSIS ENDPOINT (INSTANT)
# ============================================

@router.post("/xauusd")
async def analyze_xauusd_market(request: AnalysisRequest):
    validate_analysis_request(request)

    try:
        # 1. Ambil market candles (Akan cepat jika cache sudah terisi)
        candles = await get_market_candles(timeframe=request.timeframe, limit=REQUEST_CANDLES)
        validate_candle_data(candles)

        # 2. Ambil Harga Live (Spot Price) untuk akurasi entry terbaru
        try:
            live_data = await get_market_data()
            live_price = live_data.get("price")
        except Exception as e:
            logger.warning(f"Gagal ambil harga live: {e}")
            live_price = None

        latest_candle = candles[-1]
        current_price = live_price if live_price else latest_candle.get("close")

        if not valid_price(current_price):
            raise ValueError("Invalid latest XAUUSD market price.")

        # 3. Hitung Indikator (EMA 50 & 200)
        technical_data = analyze_market(candles)
        technical_data["current_price"] = current_price # Timpa dengan harga live terbaru

        # 4. Generate Signal Instan via Rule-Based Engine
        ai_result = await analyze_xauusd(
            technical_data=technical_data,
            timeframe=request.timeframe,
            analysis_type=request.analysis_type
        )

        if not isinstance(ai_result, dict):
            raise ValueError("AI engine returned an invalid response.")

        raw_analysis = ai_result.get("analysis")
        if not isinstance(raw_analysis, dict):
            raise ValueError("AI analysis result is missing.")

        # 5. Validasi Pydantic
        try:
            validated_analysis = AnalysisResult.model_validate(raw_analysis)
            analysis = validated_analysis.model_dump(mode="json")
        except ValidationError as error:
            logger.warning(f"AI analysis validation failed: {error}")
            raise ValueError("AI returned analysis data that failed validation.") from error

        # 6. Snapshot Market
        market_snapshot = {
            "symbol": "XAUUSD",
            "current_price": float(current_price),
            "timeframe": request.timeframe,
            "candles_analyzed": len(candles),
            "last_candle_time": latest_candle.get("time"),
        }

        # 7. Simpan History
        history_record = save_analysis(
            analysis=analysis,
            timeframe=request.timeframe,
            analysis_type=request.analysis_type,
            market_data=market_snapshot
        )

        # 8. Return
        return {
            "success": True,
            "symbol": "XAUUSD",
            "timeframe": request.timeframe,
            "analysis_type": request.analysis_type,
            "history_id": history_record["id"],
            "market_data": market_snapshot,
            "technical_analysis": technical_data,
            "analysis": analysis,
            "timestamp": current_timestamp()
        }

    except HTTPException: raise
    except RuntimeError as error:
        logger.error(f"Market or AI service error: {error}")
        raise HTTPException(status_code=503, detail=str(error)) from error
    except ValueError as error:
        logger.warning(f"Analysis validation error: {error}")
        raise HTTPException(status_code=422, detail=str(error)) from error
    except Exception as error:
        logger.exception("Unexpected XAUUSD analysis error.")
        raise HTTPException(status_code=502, detail="Unable to complete XAUUSD AI analysis.") from error


@router.get("/status")
async def analysis_status():
    market_configured = bool(settings.MARKET_API_KEY)
    return {
        "success": True,
        "service": "RYFX XAU AI Analysis",
        "symbol": "XAUUSD",
        "provider": "Rule-Based (EMA 50/200)",
        "status": "configured" if market_configured else "not_configured",
        "ai_configured": True, # Selalu true karena tanpa API key
        "market_configured": market_configured,
        "timestamp": current_timestamp()
    }
