# ============================================
# RYFX XAU — AI ENGINE (EMA RULE-BASED)
# TANPA API KEY & INSTAN
# ============================================

import logging
from typing import Any

logger = logging.getLogger("ryfx.ai")

# ============================================
# MAIN ANALYSIS FUNCTION (EMA 50/200)
# ============================================

async def analyze_xauusd(technical_data: dict[str, Any], timeframe: str = "15m", analysis_type: str = "technical") -> dict[str, Any]:
    if not isinstance(technical_data, dict) or not technical_data:
        raise ValueError("Technical data is empty.")

    try:
        indicators = technical_data.get("indicators", {})
        ema = indicators.get("ema", {})
        
        ema50 = ema.get("ema50")
        ema200 = ema.get("ema200")
        current_price = technical_data.get("current_price")

        direction = "WAIT"
        confidence = 50
        reasons = []

        # ==========================================
        # LOGIKA EMA 50 & 200 (GOLDEN CROSS / DEATH CROSS)
        # ==========================================
        if ema50 and ema200 and current_price:
            if ema50 > ema200:
                direction = "BUY"
                confidence = 80
                reasons.append(f"EMA 50 ({ema50:.2f}) berada di atas EMA 200 ({ema200:.2f}). Tren BULLISH.")
                reasons.append(f"Harga saat ini ({current_price:.2f}) berada dalam momentum positif.")
            elif ema50 < ema200:
                direction = "SELL"
                confidence = 80
                reasons.append(f"EMA 50 ({ema50:.2f}) berada di bawah EMA 200 ({ema200:.2f}). Tren BEARISH.")
                reasons.append(f"Harga saat ini ({current_price:.2f}) berada dalam momentum negatif.")
            else:
                direction = "WAIT"
                confidence = 50
                reasons.append("EMA 50 dan EMA 200 saling berpotongan (konsolidasi).")
        else:
            reasons.append("Data EMA belum cukup untuk analisis.")

        # ==========================================
        # HITUNG LEVEL TRADING (ENTRY, SL, TP)
        # ==========================================
        atr = indicators.get("atr", {}).get("value")
        entry = current_price
        stop_loss = None
        take_profits = []
        
        if direction != "WAIT" and current_price:
            # Jarak SL berbeda untuk Scalping, Intraday, Swing
            risk_mult = 1.0 if analysis_type == "scalping" else 1.5 if analysis_type == "intraday" else 2.0
            
            if atr:
                sl_distance = atr * risk_mult
            else:
                sl_distance = current_price * (0.002 if analysis_type == "scalping" else 0.005)

            if direction == "BUY":
                stop_loss = current_price - sl_distance
                take_profits = [
                    current_price + (sl_distance * 1.5), 
                    current_price + (sl_distance * 2.5), 
                    current_price + (sl_distance * 4.0)
                ]
            else:
                stop_loss = current_price + sl_distance
                take_profits = [
                    current_price - (sl_distance * 1.5), 
                    current_price - (sl_distance * 2.5), 
                    current_price - (sl_distance * 4.0)
                ]

        # ==========================================
        # RETURN HASIL
        # ==========================================
        analysis_result = {
            "direction": direction,
            "confidence": round(confidence, 1),
            "summary": f"Analisis {analysis_type.capitalize()} (EMA 50/200) menunjukkan potensi {direction}.",
            "reasoning": " ".join(reasons),
            "structure": "-",
            "bos": "-",
            "liquidity": "-",
            "volatility": "-",
            "entry": entry,
            "stop_loss": stop_loss,
            "take_profits": take_profits,
            "risk_reward": "1:1.5 / 1:2.5 / 1:4" if direction != "WAIT" else None
        }

        return {
            "success": True,
            "symbol": "XAUUSD",
            "timeframe": timeframe,
            "analysis_type": analysis_type,
            "analysis": analysis_result
        }

    except Exception as e:
        logger.error(f"Technical Signal Error: {e}")
        raise ValueError(f"Gagal menganalisis data: {str(e)}")
