/* =========================================
   ryFX XAU — AI MARKET ANALYSIS
========================================= */

"use strict";

const RYFX_AI_CONFIG = {
    endpoint: "/api/analysis/xauusd",
    symbol: "XAUUSD",
    timeout: 60000
};

const RYFX_AI_STATE = {
    analyzing: false,
    lastAnalysis: null,
    error: null,
    requestId: 0
};

async function requestAIAnalysis(options = {}) {
    if (RYFX_AI_STATE.analyzing) return;

    RYFX_AI_STATE.analyzing = true;
    RYFX_AI_STATE.error = null;
    const requestId = ++RYFX_AI_STATE.requestId;
    const button = document.getElementById("runAIAnalysis");

    setAnalysisLoading(true, button);
    setAnalysisText("analysisStatus", "Analyzing XAUUSD market...");

    const controller = new AbortController();
    const timeout = setTimeout(() => controller.abort(), RYFX_AI_CONFIG.timeout);

    try {
        const apiBase = (window.RYFX_API && window.RYFX_API.BASE_URL) || "";
        
        const response = await fetch(apiBase + RYFX_AI_CONFIG.endpoint, {
            method: "POST",
            headers: {
                "Content-Type": "application/json",
                "Accept": "application/json"
            },
            body: JSON.stringify({
                symbol: RYFX_AI_CONFIG.symbol,
                timeframe: options.timeframe || "M15",
                analysis_type: options.analysisType || "scalping"
            }),
            signal: controller.signal
        });

        if (!response.ok) {
            throw new Error(`AI Analysis Error: ${response.status}`);
        }

        const result = await response.json();
        const analysis = result.data || result.analysis || result;

        validateAnalysis(analysis);
        if (requestId !== RYFX_AI_STATE.requestId) return;

        RYFX_AI_STATE.lastAnalysis = analysis;
        RYFX_AI_STATE.error = null;

        renderAIAnalysis(analysis);

        setAnalysisText("analysisStatus", "Analysis completed successfully");
        setAnalysisText("analysisTimestamp", formatAnalysisTimestamp(analysis.timestamp));

        document.dispatchEvent(new CustomEvent("ryfx:analysis-completed", { detail: analysis }));

    } catch (error) {
        if (requestId !== RYFX_AI_STATE.requestId) return;
        console.error("[ryFX AI Analysis]", error);
        RYFX_AI_STATE.error = error.message;
        const message = error.name === "AbortError" ? "Analysis timed out." : "Unable to analyze market data.";
        showAnalysisError(message);
    } finally {
        clearTimeout(timeout);
        if (requestId === RYFX_AI_STATE.requestId) {
            RYFX_AI_STATE.analyzing = false;
            setAnalysisLoading(false, button);
        }
    }
}

function validateAnalysis(data) {
    if (!data || typeof data !== "object") throw new Error("Invalid AI response");
    const direction = String(data.direction || "").toUpperCase();
    if (!["BUY", "SELL", "WAIT"].includes(direction)) throw new Error("Invalid trading direction");
    if (typeof data.reasoning !== "string" || !data.reasoning.trim()) throw new Error("Missing analysis reasoning");
    if (direction === "WAIT") return true;
    
    const entry = getNumericPrice(data.entry);
    const stopLoss = getNumericPrice(data.stop_loss);
    const takeProfits = getTakeProfitValues(data);
    if (entry === null || stopLoss === null || takeProfits.length === 0) throw new Error("Invalid trading levels");
    
    return true;
}

function getNumericPrice(value) {
    if (value === null || value === undefined || value === "") return null;
    const price = Number(value);
    return Number.isFinite(price) && price > 0 ? price : null;
}

function getTakeProfitValues(data) {
    const values = [];
    if (Array.isArray(data.take_profits)) values.push(...data.take_profits);
    else if (data.take_profits) values.push(data.take_profits);
    if (data.take_profit !== undefined) values.push(data.take_profit);
    if (data.tp1 !== undefined) values.push(data.tp1);
    if (data.tp2 !== undefined) values.push(data.tp2);
    if (data.tp3 !== undefined) values.push(data.tp3);

    return values.map(value => {
        if (typeof value === "object" && value !== null) return getNumericPrice(value.price ?? value.value);
        return getNumericPrice(value);
    }).filter(value => value !== null);
}

function setAnalysisLoading(loading, button) {
    if (!button) return;
    button.disabled = loading;
    button.textContent = loading ? "Analyzing XAUUSD..." : "✦ Analyze Market";
}

function formatConfidence(value) {
    if (value === null || value === undefined || value === "") return "--";
    const number = Number(value);
    if (!Number.isFinite(number)) return String(value);
    const percentage = number <= 1 && number >= 0 ? number * 100 : number;
    return `${percentage.toFixed(1)}%`;
}

function formatAnalysisPrice(value) {
    const price = getNumericPrice(value);
    if (price === null) return "--";
    return price.toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
}

function formatAnalysisTimestamp(value) {
    if (!value) return new Date().toLocaleString("en-GB");
    const date = new Date(value);
    return Number.isNaN(date.getTime()) ? String(value) : date.toLocaleString("en-GB");
}

function renderAIAnalysis(data) {
    const direction = String(data.direction).toUpperCase();
    const directionClass = { BUY: "signal-buy", SELL: "signal-sell", WAIT: "signal-wait" }[direction];

    const entry = direction === "WAIT" ? "--" : formatAnalysisPrice(data.entry);
    const stopLoss = direction === "WAIT" ? "--" : formatAnalysisPrice(data.stop_loss);
    const takeProfits = direction === "WAIT" ? [] : getTakeProfitValues(data);
    const confidence = formatConfidence(data.confidence);
    const timestamp = formatAnalysisTimestamp(data.timestamp);

    // Update teks utama
    setAnalysisText("analysisDirection", direction);
    setAnalysisText("analysisConfidence", `Confidence: ${confidence}`);
    setAnalysisText("analysisSummary", data.summary || data.reasoning || "--");
    setAnalysisText("analysisEntry", entry);
    setAnalysisText("analysisStopLoss", stopLoss);
    setAnalysisText("analysisRiskReward", data.risk_reward || "--");
    setAnalysisText("analysisReasoning", data.reasoning || "--");
    setAnalysisText("analysisTimestamp", timestamp);

    // Update TP1, TP2, TP3
    const tpArray = takeProfits.slice(0, 3);
    const tpIds = ["analysisTP1", "analysisTP2", "analysisTP3"];
    tpIds.forEach((id, index) => {
        setAnalysisText(id, direction === "WAIT" ? "--" : formatAnalysisPrice(tpArray[index]));
    });

    // Update warna badge bias
    const directionElement = document.getElementById("analysisDirection");
    if (directionElement) {
        directionElement.classList.remove("signal-buy", "signal-sell", "signal-wait");
        directionElement.classList.add(directionClass);
    }
}

function setAnalysisText(id, value) {
    const element = document.getElementById(id);
    if (!element) return;
    element.textContent = value === null || value === undefined ? "--" : String(value);
}

function showAnalysisError(message) {
    setAnalysisText("analysisStatus", message);
    setAnalysisText("analysisDirection", "ERROR");
    setAnalysisText("analysisDirection", "--");
    const directionElement = document.getElementById("analysisDirection");
    if (directionElement) directionElement.classList.remove("signal-buy", "signal-sell", "signal-wait");
}

document.addEventListener("click", event => {
    const button = event.target.closest("#runAIAnalysis");
    if (!button) return;

    const timeframe = document.getElementById("analysisTimeframe")?.value || "M15";
    const analysisType = document.getElementById("analysisType")?.value || "scalping";

    requestAIAnalysis({ timeframe, analysisType });
});

window.RYFX_AI = {
    requestAIAnalysis,
    renderAIAnalysis,
    validateAnalysis,
    getTakeProfitValues,
    getState() { return { ...RYFX_AI_STATE }; }
};
