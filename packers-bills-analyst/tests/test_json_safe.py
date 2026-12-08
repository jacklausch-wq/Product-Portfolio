import numpy as np
import pandas as pd

from gbtool.engine.engine import _py


def test_engine_json_conversion_cleans_nonfinite_values_and_timestamps():
    result = _py(
        {
            "nan": np.nan,
            "inf": float("inf"),
            "array": np.array([1.0, np.nan]),
            "time": pd.Timestamp("2025-09-01T13:00:00Z"),
        }
    )
    assert result == {"nan": None, "inf": None, "array": [1.0, None], "time": "2025-09-01T13:00:00+00:00"}
