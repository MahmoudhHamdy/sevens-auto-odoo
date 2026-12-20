# About the dataset

Everything in `data_generation/out/` is **synthetic**. No real customer,
supplier, employee or company record is used anywhere in this repository, and no
proprietary data from any employer is included.

Names, phone numbers and addresses are generated from public name lists and
district names; the vehicle catalogue is public market knowledge (makes and
models sold in Saudi Arabia); the price bands are plausible market ranges, not
quoted from any price list.

The generator is deterministic (`SEED = 20261220`), so regenerating reproduces the
exact dataset the analysis in the README and the case study is based on.
