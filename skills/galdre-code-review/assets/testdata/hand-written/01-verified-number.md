# 01: Correctness of the duration helpers

## Verified clean

| Claim | Result | How known |
|---|---|---|
| 1. `parse("1h30m")` returns `5400` | Holds. Controls: `parse("1h")` is 3600, `parse("30m")` is 1800. | run: `claims_1_6.py`, `claims_1_6.out`; a wrong unit table would have given a number other than 5400 |
| 5. `format(0)` is `"0s"`; a negative number raises `ValueError` | Holds for `-1`, `-0.5`, `-3600`; control `format(1)` is `"1s"`. | run: `claims_1_6.py`, `claims_1_6.out`; a missing check would have returned a string for `-1` or `-0.5` |
| 6. `compare("90m", "1h")` is `1` | Holds. Controls: `compare("1h","90m")` is `-1`, `compare("60m","1h")` is `0`, `compare("2d","25h")` is `1`, `compare("9m","10m")` is `-1` (so it orders by length, not by text). | run: `claims_1_6.py`, `claims_1_6.out`; a text comparison would have given `-1` for `"9m"` vs `"10m"` |

