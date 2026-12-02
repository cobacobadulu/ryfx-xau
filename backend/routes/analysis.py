# ============================================
# RYFX XAU — AI ANALYSIS ROUTES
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
REQUEST_CANDLES = 250

SUPPORTED_TIMEFRAMES = {"1m", "5m", "15m", "30m", "1h", "4h", "1d"}
SUPPORTED_ANALYSIS_TYPES = {"technical", "scalping", "intraday", "swing"}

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
    
    # (Validasi candle lainnya biarkan sama seperti aslinya)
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

def validate_technical_price(technical_data, current_price):
    if not isinstance(technical_data, dict): raise ValueError("Technical analysis returned invalid data.")
    technical_price = technical_data.get("current_price")
    if not valid_price(technical_price): raise ValueError("Technical analysis returned an invalid price.")
    if not math.isclose(float(technical_price), float(current_price), rel_tol=1e-8, abs_tol=1e-8):
        raise ValueError("Technical analysis price does not match the latest candle.")

# ============================================
# MAIN ANALYSIS ENDPOINT
# ============================================

@router.post("/xauusd")
async def analyze_xauusd_market(request: AnalysisRequest):
    validate_analysis_request(request)

    try:
        # 1. Ambil market candles
        candles = await get_market_candles(timeframe=request.timeframe, limit=REQUEST_CANDLES)
        validate_candle_data(candles)

        # 2. Ambil Harga Live (Spot Price) dari Twelve Data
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

        # 3. Technical Analysis (Hitung EMA, RSI, dll)
        technical_data = analyze_market(candles)
        
        # Timpa harga candle terakhir dengan harga Live dari API Spot
        technical_data["current_price"] = current_price

        # 4. Generate Signal (Rule-Based EMA)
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

        # 5. Validasi dengan Pydantic
        try:
            validated_analysis = AnalysisResult.model_validate(raw_analysis)
            analysis = validated_analysis.model_dump(mode="json")
        except ValidationError as error:
            logger.warning(f"AI analysis validation failed: {error}")
            raise ValueError("AI returned analysis data that failed validation.") from error

        # 6. Market Snapshot
        market_snapshot = {
            "symbol": "XAUUSD",
            "current_price": float(current_price),
            "timeframe": request.timeframe,
            "candles_analyzed": len(candles),
            "last_candle_time": latest_candle.get("time"),
        }

        # 7. Simpan ke History
        history_record = save_analysis(
            analysis=analysis,
            timeframe=request.timeframe,
            analysis_type=request.analysis_type,
            market_data=market_snapshot
        )

        # 8. Return Result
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
    ai_configured = True # Selalu true karena tidak butuh API Key
    market_configured = bool(settings.MARKET_API_KEY)
    service_ready = ai_configured and market_configured

    return {
        "success": True,
        "service": "RYFX XAU AI Analysis",
        "symbol": "XAUUSD",
        "provider": "Rule-Based (EMA)",
        "status": "configured" if service_ready else "not_configured",
        "ai_configured": ai_configured,
        "market_configured": market_configured,
        "timestamp": current_timestamp()
    }
