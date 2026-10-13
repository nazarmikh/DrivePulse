history_order = Window.partitionBy("serial_number").orderBy("date")
previous_date = F.lag("date").over(history_order)
history_marked = (
    labeled
    .withColumn("previous_date", previous_date)
    .withColumn(
        "history_break",
        F.when(F.col("previous_date").isNull() | (F.datediff("date", "previous_date") != 1), 1).otherwise(0),
    )
)
group_order = Window.partitionBy("serial_number").orderBy("date").rowsBetween(Window.unboundedPreceding, Window.currentRow)
history_grouped = history_marked.withColumn("history_group_id", F.sum("history_break").over(group_order))
history_group_order = Window.partitionBy("serial_number", "history_group_id").orderBy("date")
history_grouped = history_grouped.withColumn("consecutive_history_days", F.row_number().over(history_group_order))
history_grouped = history_grouped.withColumn("history_days_available", F.least(F.col("consecutive_history_days"), F.lit(30)))
history_grouped = history_grouped.withColumn("has_7d_history", (F.col("consecutive_history_days") >= 7).cast("int"))
history_grouped = history_grouped.withColumn("has_30d_history", (F.col("consecutive_history_days") >= 30).cast("int"))

feature_order = Window.partitionBy("serial_number", "history_group_id").orderBy("date")
for raw_name, readable in RAW_TO_READABLE.items():
    history_grouped = history_grouped.withColumn(readable, F.col(raw_name).cast("double"))
    history_grouped = history_grouped.withColumn("__d1__" + readable, F.col(readable) - F.lag(readable, 1).over(feature_order))
    if raw_name in STRONG_RAW or raw_name in ERROR_RAW or raw_name in USAGE_RAW:
        history_grouped = history_grouped.withColumn("__d7__" + readable, F.col(readable) - F.lag(readable, 7).over(feature_order))
        history_grouped = history_grouped.withColumn("__d30__" + readable, F.col(readable) - F.lag(readable, 30).over(feature_order))

window_7 = feature_order.rowsBetween(-6, 0)
window_30 = feature_order.rowsBetween(-29, 0)
transition_7 = feature_order.rowsBetween(-5, 0)
transition_30 = feature_order.rowsBetween(-28, 0)

for raw_name in STRONG_RAW:
    readable = RAW_TO_READABLE[raw_name]
    d1 = F.col("__d1__" + readable)
    positive_7 = F.sum(F.when(d1 > 0, 1).otherwise(0)).over(transition_7)
    positive_30 = F.sum(F.when(d1 > 0, 1).otherwise(0)).over(transition_30)
    history_grouped = history_grouped.withColumn("delta_1d__" + readable, F.when(F.col("consecutive_history_days") >= 2, F.col("__d1__" + readable)))
    history_grouped = history_grouped.withColumn("delta_7d__" + readable, F.when(F.col("has_7d_history") == 1, F.col("__d7__" + readable)))
    history_grouped = history_grouped.withColumn("delta_30d__" + readable, F.when(F.col("has_30d_history") == 1, F.col("__d30__" + readable)))
    history_grouped = history_grouped.withColumn("positive_changes_7d__" + readable, F.when(F.col("has_7d_history") == 1, positive_7))
    history_grouped = history_grouped.withColumn("positive_changes_30d__" + readable, F.when(F.col("has_30d_history") == 1, positive_30))
    sum_y_7 = F.sum(F.col(readable)).over(window_7)
    sum_xy_7 = F.sum(F.col(readable) * F.col("date_num")).over(window_7)
    sum_y_30 = F.sum(F.col(readable)).over(window_30)
    sum_xy_30 = F.sum(F.col(readable) * F.col("date_num")).over(window_30)
    numerator_7 = sum_xy_7 - (F.col("date_num").cast("double") - F.lit(3.0)) * sum_y_7
    numerator_30 = sum_xy_30 - (F.col("date_num").cast("double") - F.lit(14.5)) * sum_y_30
    history_grouped = history_grouped.withColumn("slope_7d__" + readable, F.when(F.col("has_7d_history") == 1, numerator_7 / F.lit(28.0)))
    history_grouped = history_grouped.withColumn("slope_30d__" + readable, F.when(F.col("has_30d_history") == 1, numerator_30 / F.lit(2247.5)))
    last_increase = F.max(F.when(d1 > 0, F.col("date"))).over(transition_30)
    history_grouped = history_grouped.withColumn("days_since_last_increase_30d__" + readable, F.when(last_increase.isNotNull(), F.datediff(F.col("date"), last_increase)))

for raw_name in USAGE_RAW:
    readable = RAW_TO_READABLE[raw_name]
    history_grouped = history_grouped.withColumn("delta_7d__" + readable, F.when(F.col("has_7d_history") == 1, F.col("__d7__" + readable)))
    history_grouped = history_grouped.withColumn("delta_30d__" + readable, F.when(F.col("has_30d_history") == 1, F.col("__d30__" + readable)))

for raw_name in ERROR_RAW:
    readable = RAW_TO_READABLE[raw_name]
    history_grouped = history_grouped.withColumn("delta_1d__" + readable, F.when(F.col("consecutive_history_days") >= 2, F.col("__d1__" + readable)))
    history_grouped = history_grouped.withColumn("delta_7d__" + readable, F.when(F.col("has_7d_history") == 1, F.col("__d7__" + readable)))
    history_grouped = history_grouped.withColumn("delta_30d__" + readable, F.when(F.col("has_30d_history") == 1, F.col("__d30__" + readable)))

for raw_name in MEASUREMENT_RAW:
    readable = RAW_TO_READABLE[raw_name]
    for suffix, aggregate, window_spec, guard in [
        ("mean_7d", F.avg(F.col(readable)), window_7, F.col("has_7d_history") == 1),
        ("mean_30d", F.avg(F.col(readable)), window_30, F.col("has_30d_history") == 1),
        ("max_7d", F.max(F.col(readable)), window_7, F.col("has_7d_history") == 1),
        ("max_30d", F.max(F.col(readable)), window_30, F.col("has_30d_history") == 1),
        ("std_7d", F.stddev_samp(F.col(readable)), window_7, F.col("has_7d_history") == 1),
        ("std_30d", F.stddev_samp(F.col(readable)), window_30, F.col("has_30d_history") == 1),
    ]:
        history_grouped = history_grouped.withColumn(suffix + "__" + readable, F.when(guard, aggregate.over(window_spec)))
