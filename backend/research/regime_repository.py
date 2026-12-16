"""Market regime repository strictly bound to persisted Module B8.1 artifacts (Module B9.1).

Strictly guarantees:
- Loads ONLY persisted Module B8.1 artifacts from ``data/models/regime/v8_1/``
  (``latest_regime_model_v8_1.joblib``) and verifies ``model_version == "B8.1"``.
- NEVER silently falls back to the legacy Module B8 model (``data/models/regime/``).
- NEVER triggers implicit retraining on GET.
- If B8.1 is unavailable, returns ``available=False`` with an explicit reason instead
  of inventing or substituting regime classifications.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict

from app.services.historical_signal_service import normalize_symbol, normalize_timeframe
from app.services.regime_service import (
    DEFAULT_REGIME_CSV,
    MissingRegimeDatasetError,
    get_regime_store,
)
from ml.regime.persistence import DEFAULT_MODELS_DIR, LATEST_MODEL_FILENAME, RegimeModelNotFoundError
from research.schemas import DataProvenance, ResearchRegimeSnapshot


def _unavailable_snapshot(
    reason: str,
    *,
    symbol: str = "COINBASE:BTCUSD",
    timeframe: str = "15m",
) -> ResearchRegimeSnapshot:
    return ResearchRegimeSnapshot(
        available=False,
        unavailability_reason=reason,
        symbol=symbol,
        data_source="COINBASE:BTC-USD",
        timeframe=timeframe,
    )


def _extract_training_metadata(meta: Dict[str, Any]) -> Dict[str, Any]:
    return {
        "model_version": meta.get("model_version"),
        "feature_set_version": meta.get("feature_set_version"),
        "n_clusters": meta.get("n_clusters"),
        "recommended_k": meta.get("recommended_k"),
        "selection_mode": meta.get("selection_mode"),
        "trained_at_utc": meta.get("trained_at_utc"),
        "train_ratio": meta.get("train_ratio"),
        "train_bars": meta.get("train_bars"),
        "test_bars": meta.get("test_bars"),
        "train_start_utc": meta.get("train_start_utc"),
        "train_end_utc": meta.get("train_end_utc"),
        "test_start_utc": meta.get("test_start_utc"),
        "test_end_utc": meta.get("test_end_utc"),
        "feature_count": len(meta.get("feature_names") or []),
        "feature_names": list(meta.get("feature_names") or []),
    }


class RegimeRepository:
    """Read-only B8.1 regime reader with strict version enforcement and zero B8 fallback."""

    def __init__(
        self,
        *,
        csv_path: Path = DEFAULT_REGIME_CSV,
        models_dir: Path = DEFAULT_MODELS_DIR,
    ) -> None:
        self.csv_path = csv_path
        self.models_dir = models_dir

    def _artifact_path(self) -> Path:
        return self.models_dir / LATEST_MODEL_FILENAME

    def get_current_regime(
        self,
        *,
        symbol: str = "COINBASE:BTCUSD",
        timeframe: str = "15m",
    ) -> ResearchRegimeSnapshot:
        norm_symbol = normalize_symbol(symbol)
        norm_tf = normalize_timeframe(timeframe)

        if not self._artifact_path().exists():
            return _unavailable_snapshot(
                f"Persisted B8.1 regime model not found at '{self._artifact_path()}'. "
                "Legacy B8 fallback is strictly disabled.",
                symbol=norm_symbol,
                timeframe=norm_tf,
            )

        try:
            overview = get_regime_store().get_overview(
                csv_path=self.csv_path,
                models_dir=self.models_dir,
            )
        except (RegimeModelNotFoundError, MissingRegimeDatasetError, FileNotFoundError) as exc:
            return _unavailable_snapshot(str(exc), symbol=norm_symbol, timeframe=norm_tf)

        meta = overview.get("metadata") or {}
        if meta.get("model_version") != "B8.1":
            return _unavailable_snapshot(
                f"Persisted model version is '{meta.get('model_version')}', not required 'B8.1'. "
                "Silent fallback to legacy B8 is strictly prohibited.",
                symbol=norm_symbol,
                timeframe=norm_tf,
            )

        cur = overview.get("current_completed_candle")
        if not cur:
            return _unavailable_snapshot(
                "No valid post-warmup completed candle is available for B8.1 regime classification.",
                symbol=norm_symbol,
                timeframe=norm_tf,
            )

        source_label = str(meta.get("source_label", "COINBASE:BTC-USD"))
        prov = DataProvenance(
            source_module="Module B8.1 (ML Market Regime Detection Engine)",
            source_label=source_label,
            symbol=norm_symbol,
            timeframe=norm_tf,
            dataset_file=meta.get("dataset_file"),
            artifact_file=LATEST_MODEL_FILENAME,
            is_exact_tradingview_crypto_btcusd=bool(meta.get("is_exact_tradingview_crypto_btcusd", False)),
            verification_status="DESCRIPTIVE_UNSUPERVISED_MODEL",
            notes=[
                "Strict B8.1 version enforced; legacy B8 fallback disabled.",
                "Descriptive completed-candle clustering only; not a predictive trading signal.",
            ],
        )

        return ResearchRegimeSnapshot(
            available=True,
            model_version=str(meta.get("model_version")),
            feature_set_version=meta.get("feature_set_version"),
            n_clusters=int(meta["n_clusters"]) if meta.get("n_clusters") is not None else None,
            selection_mode=meta.get("selection_mode"),
            trained_at_utc=meta.get("trained_at_utc"),
            symbol=norm_symbol,
            data_source=source_label,
            timeframe=norm_tf,
            candle_time_utc=cur.get("candle_time_utc"),
            bar_index=cur.get("bar_index"),
            close_price=cur.get("close_price"),
            cluster_id=cur.get("cluster_id"),
            cluster_code=cur.get("cluster_code"),
            label=cur.get("label"),
            trend_classification=cur.get("trend_classification"),
            volatility_classification=cur.get("volatility_classification"),
            excessive_switching=cur.get("excessive_switching"),
            confidence_tier=cur.get("confidence_tier"),
            confidence_score=cur.get("confidence_score"),
            is_in_out_of_sample_window=cur.get("is_in_out_of_sample_window"),
            b7_rule_trend_regime=cur.get("b7_rule_trend_regime"),
            b7_rule_volatility_regime=cur.get("b7_rule_volatility_regime"),
            training_metadata=_extract_training_metadata(meta),
            provenance=prov,
        )

    def get_regime_at_bar(
        self,
        bar_index: int,
        *,
        symbol: str = "COINBASE:BTCUSD",
        timeframe: str = "15m",
    ) -> ResearchRegimeSnapshot:
        """Look up strictly contemporaneous causal B8.1 regime at ``bar_index`` (zero future data)."""
        norm_symbol = normalize_symbol(symbol)
        norm_tf = normalize_timeframe(timeframe)

        if not self._artifact_path().exists():
            return _unavailable_snapshot(
                f"Persisted B8.1 regime model not found at '{self._artifact_path()}'. "
                "Legacy B8 fallback is strictly disabled.",
                symbol=norm_symbol,
                timeframe=norm_tf,
            )

        try:
            state = get_regime_store()._get_loaded_state(
                csv_path=self.csv_path,
                models_dir=self.models_dir,
            )
        except (RegimeModelNotFoundError, MissingRegimeDatasetError, FileNotFoundError) as exc:
            return _unavailable_snapshot(str(exc), symbol=norm_symbol, timeframe=norm_tf)

        bundle = state.bundle
        meta = bundle.metadata
        if meta.get("model_version") != "B8.1":
            return _unavailable_snapshot(
                f"Persisted model version is '{meta.get('model_version')}', not required 'B8.1'. "
                "Silent fallback to legacy B8 is strictly prohibited.",
                symbol=norm_symbol,
                timeframe=norm_tf,
            )

        if bar_index < 0 or bar_index >= len(state.ml_labels_full):
            return _unavailable_snapshot(
                f"Bar index {bar_index} is outside the loaded historical regime series.",
                symbol=norm_symbol,
                timeframe=norm_tf,
            )

        cid = int(state.ml_labels_full[bar_index])
        if cid < 0:
            return _unavailable_snapshot(
                f"Bar index {bar_index} falls inside the B8.1 feature warm-up or invalid bar mask; no regime is fabricated.",
                symbol=norm_symbol,
                timeframe=norm_tf,
            )

        prof = next((p for p in bundle.cluster_profiles if p["cluster_id"] == cid), None)
        if prof is None:
            return _unavailable_snapshot(
                f"Cluster profile {cid} was not found in B8.1 bundle metadata.",
                symbol=norm_symbol,
                timeframe=norm_tf,
            )

        row = state.feat_bundle.frame.iloc[bar_index]
        oos_start = int(meta.get("oos_start_bar_index", 0))
        source_label = str(meta.get("source_label", "COINBASE:BTC-USD"))

        prov = DataProvenance(
            source_module="Module B8.1 (ML Market Regime Detection Engine — Historical Causal Lookup)",
            source_label=source_label,
            symbol=norm_symbol,
            timeframe=norm_tf,
            dataset_file=meta.get("dataset_file"),
            artifact_file=LATEST_MODEL_FILENAME,
            is_exact_tradingview_crypto_btcusd=bool(meta.get("is_exact_tradingview_crypto_btcusd", False)),
            verification_status="DESCRIPTIVE_UNSUPERVISED_MODEL",
            notes=[
                "Contemporaneous completed-candle B8.1 cluster at signal bar_index (zero future candles).",
                "Descriptive regime context only; never a predictive BUY/SELL signal.",
            ],
        )

        return ResearchRegimeSnapshot(
            available=True,
            model_version=str(meta.get("model_version")),
            feature_set_version=meta.get("feature_set_version"),
            n_clusters=int(meta["n_clusters"]) if meta.get("n_clusters") is not None else None,
            selection_mode=meta.get("selection_mode"),
            trained_at_utc=meta.get("trained_at_utc"),
            symbol=norm_symbol,
            data_source=source_label,
            timeframe=norm_tf,
            candle_time_utc=str(row["time"]),
            bar_index=int(bar_index),
            close_price=round(float(row["close"]), 2),
            cluster_id=cid,
            cluster_code=prof["cluster_code"],
            label=prof["label"],
            trend_classification=prof.get("trend_classification"),
            volatility_classification=prof.get("volatility_classification"),
            excessive_switching=bool(prof.get("excessive_switching", False)),
            confidence_tier=prof.get("confidence_tier"),
            confidence_score=prof.get("confidence_score"),
            is_in_out_of_sample_window=(bar_index >= oos_start),
            b7_rule_trend_regime=state.b7_trend[bar_index] if bar_index < len(state.b7_trend) else None,
            b7_rule_volatility_regime=state.b7_vol[bar_index] if bar_index < len(state.b7_vol) else None,
            training_metadata=_extract_training_metadata(meta),
            provenance=prov,
        )
