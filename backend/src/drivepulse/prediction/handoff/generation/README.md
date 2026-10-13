# Source portability

The5619-byte historical Spark block is unmodified. Run its wrapper only on validated DATE/STRING/nullable BIGINT daily telemetry with historical context, then select prediction dates. It imports pyspark.sql Functions/Window and requires an existing Spark/Databricks runtime. Serverless Client2 was used upstream. It does NOT run in the local inference-only environment.

The separately versioned strict-slope guard requires all7/30 raw observations present in a consecutive calendar run before retaining OLS. Nullable BIGINT cannot encode NaN/infinity; malformed raw sources must be rejected upstream, not coerced. All other behavior stays historical: rolling measurements ignore NULL values, delta7/30 need8/31 observations, and increases with NULL adjacent values are not counted.

The existing pandas oracle is for small independent fixtures, not an exported full-fleet preparation pipeline. It naturally returnsNULL for an incomplete finite OLS window and matches the corrected representation. No claim of Spark-free production feature generation is made.
