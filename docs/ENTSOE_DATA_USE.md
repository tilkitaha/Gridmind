# Use of ENTSO-E data

The Polish day-ahead study uses data of the ENTSO-E Transparency Platform. This page states the terms that apply, what the repository contains and what it does not, and how anyone can obtain the same data. It was checked on December 2, 2026 against the documents published on the platform's [legal page](https://transparencyplatform.zendesk.com/hc/en-us/articles/40921911218961-Legal-Terms-and-Conditions).

## Terms that apply

- **General Terms and Conditions for the use of the ENTSO-E Transparency Platform**, approved by the ENTSO-E Market Committee on 29 March 2023 and applicable from 1 November 2023 (the "Terms of Use").
- **List of data available for free re-use**, last modified 18 October 2023, published under clause 2.5 of the Terms of Use. Data on this list may be copied, redistributed and adapted under the Creative Commons Attribution 4.0 International License (CC-BY 4.0), with attribution and an indication of changes.

## Data items used and their status

| Data item (Transparency Regulation article) | Used for | On the free re-use list | In this repository |
|---|---|---|---|
| Day-ahead prices (12.1.D), bidding zone PL | Every trading result | No | Only SHA-256 hashes and derived results |
| Day-ahead total load forecast (6.1.B) | Forecasts with exogenous inputs | Yes (CC-BY 4.0) | Only SHA-256 hashes |
| Actual total load (6.1.A) | Forecasts with exogenous inputs | No | Only SHA-256 hashes |
| Actual generation per production type (16.1.B&C) | Forecasts with exogenous inputs | No | Only SHA-256 hashes |

Day-ahead prices are not on the free re-use list. Under clause 3.1 of the Terms of Use, re-use must not prejudice the rights of the Primary Owner of Data, and where there is such a risk the Data User has to obtain the Primary Owner's prior agreement. This study has no such agreement, so the prices are not redistributed in any form.

## How the repository complies

| Clause of the Terms of Use | What the repository does |
|---|---|
| 3.1: name the ENTSO-E Transparency Platform as the source | Every result, figure, table and report built on these data names "ENTSO-E Transparency Platform" as the source |
| 3.1: no suggestion of sponsorship or endorsement | The platform is named only as the source of publication; nothing in the study is presented as endorsed by ENTSO-E |
| 3.1: no prejudice to the Primary Owner's rights | No price file, price series or individual price value is committed: no raw responses, no day files, no price columns in result tables, no price curves in figures, screenshots or public reports |
| 3.3: automated access through the M2M interface | Downloads use the platform's RESTful API with a registered user's security token, in a few monthly or daily requests |
| 5.5: confidentiality of the account | The token is read from the Windows Credential Manager or the `ENTSOE_TOKEN` variable; it never appears in a file, a log, a provenance record or a command line |

What is committed instead:

- `data/polish/*/provenance.json`: the token-free query, retrieval time and SHA-256 of every raw response and day file;
- derived results: daily profits, forecast errors, battery schedules, intervals and summary statistics such as the mean daily spread or the number of negative-price quarter-hours;
- figures of derived quantities only (profits, errors, spreads).

On December 2, 2026 the last items that carried price values were removed from the current version: the daily mean, minimum and maximum prices in `results/polish_pilot/daily.csv` (the script now writes only the derived columns), the figure of the realized and forecast prices of June 30, 2026, and the price charts in three screenshots of GridMind Lab. They are kept locally for the report, where each figure carries its source line.

## License of the repository

The MIT license in [LICENSE](../LICENSE) covers the software of this repository only. It does not cover ENTSO-E data, which remain under the Terms of Use, nor the StoreNet household data, which have their own license (CC0, see the README).

## Getting the same data

1. Register on the [Transparency Platform](https://transparency.entsoe.eu) and request a security token for the RESTful API.
2. Put the token in the `ENTSOE_TOKEN` variable, or save it on the Data page of [GridMind Lab](../lab/README.md).
3. Download with `scripts/fetch_entsoe_prices.py` (and `scripts/fetch_entsoe_features.py` for the exogenous inputs), or with the Data page.
4. Check the files with `python scripts/verify_polish_data.py`: it compares every downloaded file with the committed hashes. A mismatch means that a value was republished after the study downloaded it.
