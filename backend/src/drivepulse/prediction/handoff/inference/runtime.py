"""Callable frozen inference on causally precomputed Gold-v1 features.

This does not construct features, calibrate scores, infer maintenance, or deploy.
"""
from dataclasses import dataclass, field
import hashlib
import json
from pathlib import Path
import numpy as np
import pandas as pd
import lightgbm as lgb


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


class FrozenScorer:
    def __init__(self, contract_path, *, num_threads=4):
        self.path = Path(contract_path).resolve()
        self.contract = json.loads(self.path.read_text(encoding='utf-8'))
        self.contract_sha256 = sha(self.path)
        self.features = self.contract['FEATURE_COLUMNS']
        self.models = self.contract['allowed_models']
        self.num_threads = num_threads
        self.classifiers = {}
        for algorithm, artifact in self.contract['artifacts'].items():
            p = (self.path.parent / artifact['file']).resolve()
            if sha(p) != artifact['sha256']:
                raise ValueError(f'{algorithm} artifact checksum mismatch')
            if algorithm == 'LightGBM':
                obj = lgb.Booster(model_str=p.read_text(encoding='utf-8'))
                if obj.feature_name() != self.features or obj.current_iteration() != artifact['iteration']:
                    raise ValueError('LightGBM feature order or iteration differs')
            else:
                import sklearn
                import joblib
                if sklearn.__version__ != '1.3.0':
                    raise RuntimeError('Serialized logistic preprocessing requires scikit-learn 1.3.0')
                obj = joblib.load(p)
                if list(obj.feature_names_in_) != self.features:
                    raise ValueError('Logistic pipeline input feature order differs')
            self.classifiers[algorithm] = obj

    def validate(self, features):
        if not isinstance(features, pd.DataFrame) or list(features.columns) != self.features:
            raise ValueError('Supply exactly 79 ordered FEATURE_COLUMNS; metadata is separate')
        if features.empty:
            raise ValueError('Empty feature input')
        x = features.copy()
        if x.model.isna().any() or not x.model.isin(self.models).all():
            raise ValueError('Unsupported or null hardware model')
        for name in self.features:
            if name == 'model':
                continue
            if not pd.api.types.is_numeric_dtype(x[name]) or pd.api.types.is_bool_dtype(x[name]):
                raise TypeError(f'{name} must be numeric; strings and booleans are not coerced')
            values = x[name].to_numpy(dtype='float64', na_value=np.nan)
            if np.isinf(values).any():
                raise ValueError(f'{name} contains infinity')
            if self.contract['feature_schema'][name] in ('int', 'bigint'):
                observed = values[np.isfinite(values)]
                if np.any(observed != np.floor(observed)):
                    raise ValueError(f'{name} contains a non-integral count')
            x[name] = values
        h = x.history_days_available
        if h.isna().any() or not h.between(1, 30).all():
            raise ValueError('Consecutive available history must be 1..30')
        for name, window in [('has_7d_history', 7), ('has_30d_history', 30)]:
            if x[name].isna().any() or not (x[name] == (h >= window).astype(int)).all():
                raise ValueError(f'{name} inconsistent with history_days_available')
        for name in self.features:
            for window in (7, 30):
                guarded = ('slope_', 'positive_changes_', 'mean_', 'max_', 'std_')
                if any(name.startswith(prefix + str(window) + 'd__') for prefix in guarded):
                    if x.loc[h < window, name].notna().any():
                        raise ValueError(f'{name} populated without consecutive calendar history')
        # Native NaNs are preserved. Causal/window null rules are upstream and checked separately.
        return x

    def _lightgbm_input(self, x):
        out = x.copy()
        out['model'] = pd.Categorical(out.model, categories=self.models)
        return out

    def score_daily(self, features, *, operating_point):
        x = self.validate(features)
        if operating_point not in self.contract['thresholds']:
            raise ValueError('Unknown frozen operating point')
        output = pd.DataFrame(index=x.index)
        scores = np.empty(len(x))
        algorithms = []
        for model in self.models:
            mask = x.model.eq(model).to_numpy()
            algorithm = self.contract['branches'][model]
            if mask.any():
                obj = self.classifiers[algorithm]
                part = x.loc[mask]
                scores[mask] = (obj.predict(self._lightgbm_input(part), num_threads=self.num_threads)
                               if algorithm == 'LightGBM' else obj.predict_proba(part)[:, 1])
        if not np.isfinite(scores).all() or not ((scores >= 0) & (scores <= 1)).all():
            raise ValueError('Model produced invalid scores')
        output['model'] = x.model.astype(str)
        output['hardware_family'] = x.model.map({self.models[0]: 'MG07', self.models[1]: 'MG08'})
        output['uncalibrated_score'] = scores
        output['threshold'] = x.model.map(self.contract['thresholds'][operating_point])
        output['daily_alert'] = output.uncalibrated_score >= output.threshold
        output['algorithm'] = x.model.map(self.contract['branches'])
        output['system_version'] = self.contract['version']
        output['operating_point'] = operating_point
        output['policy_version'] = 'Q1_2026_frozen_family_policy'
        output['contract_sha256'] = self.contract_sha256
        output['feature_block_sha256'] = self.contract['feature_block_sha256']
        output['model_sha256'] = output.algorithm.map({k: v['sha256'] for k, v in self.contract['artifacts'].items()})
        return output

    def explain(self, features, *, operating_point, top=8):
        x = self.validate(features)
        scored = self.score_daily(x, operating_point=operating_point)
        explanations = []
        for i in range(len(x)):
            row = x.iloc[[i]]
            algorithm = self.contract['branches'][str(row.model.iloc[0])]
            obj = self.classifiers[algorithm]
            if algorithm == 'LightGBM':
                inputs = self._lightgbm_input(row)
                contributions = obj.predict(inputs, pred_contrib=True, num_threads=self.num_threads)[0]
                baseline = float(contributions[-1])
                terms = contributions[:-1]
                names = self.features
                margin = float(obj.predict(inputs, raw_score=True, num_threads=self.num_threads)[0])
                method = 'Native LightGBM TreeSHAP; raw log-odds, not score/probability units'
            else:
                preprocessing = obj.named_steps['preprocessor'] if 'preprocessor' in obj.named_steps else obj.steps[0][1]
                transformed = preprocessing.transform(row)
                dense = transformed.toarray() if hasattr(transformed, 'toarray') else np.asarray(transformed)
                names = list(preprocessing.get_feature_names_out())
                classifier = obj.named_steps['model']
                terms = dense[0] * classifier.coef_[0]
                baseline = float(classifier.intercept_[0])
                margin = float(obj.decision_function(row)[0])
                method = 'Coefficient × fitted transformed value; standardized/imputed/one-hot log-odds contributions'
            reconstructed = baseline + float(np.sum(terms))
            score = 1. / (1. + np.exp(-np.clip(margin, -700, 700)))
            if not np.isclose(reconstructed, margin, rtol=0, atol=1e-8) or not np.isclose(score, scored.uncalibrated_score.iloc[i], rtol=0, atol=1e-12):
                raise AssertionError('Explanation does not reconstruct the actual fitted model')
            order = np.argsort(np.abs(terms))[::-1][:top]
            explanations.append({
                **scored.iloc[i].to_dict(), 'method': method, 'baseline_log_odds': baseline,
                'raw_margin': margin, 'contribution_sum': float(np.sum(terms)),
                'reconstruction_abs_error': abs(reconstructed-margin),
                'history_days_available': int(row.history_days_available.iloc[0]),
                'null_feature_count': int(row.isna().sum(axis=1).iloc[0]),
                'top_contributions': [{'feature': names[j], 'log_odds_contribution': float(terms[j])} for j in order],
                'caution': 'Model attribution is not a causal explanation of failure or evidence of maintenance.'})
        return explanations


@dataclass
class CooldownState:
    """Explicit cold start, persisted per-drive calendar state, next alert t+8.

    There is no month reset. A different operating point needs a separate state.
    Process every daily result, including non-alert days, in chronological order.
    """
    initialization_date: str
    operating_point: str
    contract_sha256: str
    last_seen: dict = field(default_factory=dict)
    last_emitted: dict = field(default_factory=dict)
    drive_model: dict = field(default_factory=dict)

    def apply(self, metadata, daily):
        if list(metadata.columns) != ['serial_number', 'prediction_date'] or len(metadata) != len(daily):
            raise ValueError('Supply aligned serial_number/prediction_date metadata')
        if metadata.isna().any().any() or metadata.duplicated().any():
            raise ValueError('Null or duplicated daily key')
        if not daily.operating_point.eq(self.operating_point).all() or not daily.contract_sha256.eq(self.contract_sha256).all():
            raise ValueError('Cooldown state belongs to another policy/contract')
        dates = pd.to_datetime(metadata.prediction_date, errors='raise')
        if dates.dt.tz is not None or not dates.eq(dates.dt.normalize()).all():
            raise ValueError('Use calendar dates, not times/timezones')
        start = pd.Timestamp(self.initialization_date)
        if (dates < start).any():
            raise ValueError('Prediction precedes explicit cooldown initialization')
        result = daily.reset_index(drop=True).copy()
        result.insert(0, 'prediction_date', dates.to_numpy())
        result.insert(0, 'serial_number', metadata.serial_number.astype(str).to_numpy())
        emitted = np.zeros(len(result), dtype=bool)
        # Validate against a copy so an invalid batch cannot partly corrupt state.
        seen, last, models = dict(self.last_seen), dict(self.last_emitted), dict(self.drive_model)
        for i in np.lexsort((dates.to_numpy(), result.serial_number.to_numpy())):
            serial = result.serial_number.iloc[i]
            date = pd.Timestamp(dates.iloc[i]); model = result.model.iloc[i]
            if serial in seen and date <= pd.Timestamp(seen[serial]):
                raise ValueError('Duplicate or out-of-order prediction relative to persisted state')
            if serial in models and model != models[serial]:
                raise ValueError('Hardware model changed for an existing serial')
            seen[serial] = date.strftime('%Y-%m-%d'); models[serial] = model
            if bool(result.daily_alert.iloc[i]) and (serial not in last or (date-pd.Timestamp(last[serial])).days > 7):
                emitted[i] = True; last[serial] = seen[serial]
        self.last_seen, self.last_emitted, self.drive_model = seen, last, models
        result['emitted_alert'] = emitted
        result['suppressed_by_cooldown'] = result.daily_alert & ~emitted
        return result

    def to_dict(self):
        return {name: getattr(self, name) for name in self.__dataclass_fields__}

    @classmethod
    def from_dict(cls, values):
        return cls(**values)
