# Reconciliation Assumptions

1. Exact duplicate collection records with identical values across all columns will be deduplicated. Example: SF3005.
2. Multiple collections for the same shipment with different timestamps will be retained and summed, but flagged as MULTIPLE_COLLECTIONS. Example: SF3009.
3. Negative collection amounts will be excluded from valid collected totals and flagged as INVALID_NEGATIVE_AMOUNT. Example: SF3007, R4, -200.
4. Rider mismatches will be flagged. Collections will remain attributed to the actual collecting rider. Example: SF3022 and SF3007.
5. Unknown shipments will be flagged as UNKNOWN_SHIPMENT and excluded from matched shipment reconciliation. Example: SF3999.
6. Zero expected amount will be treated as ZERO_COD and will not generate a missing-payment alert. Example: SF3100.
7. Any non-zero variance will be flagged. Positive collected variance means OVER_COLLECTION; negative collected variance means SHORT_COLLECTION.
8. CASH and UPI will both contribute to total valid collections, with separate payment-mode breakdowns.
9. Comma-formatted amounts such as 1,250 will be parsed as 1250.
10. Missing collection records for positive expected amounts will be flagged as MISSING_COLLECTION. Examples: SF3023 and SF3024.
11. Expected rider and actual collecting rider will never be silently changed.
12. Every anomaly must retain its actual shipment ID, rider ID, amount and reason.
