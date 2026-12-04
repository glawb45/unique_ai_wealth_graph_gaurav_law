# Part 3: classifier vs 50 hand labels

Labelled records: 50 (label distribution: {'fund': 26, 'spv': 12, 'operating': 8, 'shell_holding': 4}). Sample drawn by hash-ordered random draw BEFORE the classifier was written; rules were tuned only on other issuers.

## Base layer: Form D + SEC adviser roster (applied to all 70k issuers)

Accuracy 0.74 · macro precision 0.59 · macro recall 0.55 · **operating-vs-rest precision 1.00, recall 0.75**

| class         |   precision |   recall |   f1 |   n_true |   n_pred | precision_95ci   | recall_95ci   |
|:--------------|------------:|---------:|-----:|---------:|---------:|:-----------------|:--------------|
| operating     |        1    |     0.75 | 0.86 |        8 |        6 | 1.00-1.00        | 0.40-1.00     |
| fund          |        0.81 |     0.96 | 0.88 |       26 |       31 | 0.65-0.94        | 0.88-1.00     |
| spv           |        0.55 |     0.5  | 0.52 |       12 |       11 | 0.23-0.83        | 0.21-0.80     |
| shell_holding |        0    |     0    | 0    |        4 |        2 | 0.00-0.00        | 0.00-0.00     |

|                    |   pred operating |   pred fund |   pred spv |   pred shell_holding |
|:-------------------|-----------------:|------------:|-----------:|---------------------:|
| true operating     |                6 |           0 |          0 |                    2 |
| true fund          |                0 |          25 |          1 |                    0 |
| true spv           |                0 |           6 |          6 |                    0 |
| true shell_holding |                0 |           0 |          4 |                    0 |

## Enriched layer: + GLEIF + company website (applied to looked-up subset)

Accuracy 0.76 · macro precision 0.59 · macro recall 0.58 · **operating-vs-rest precision 1.00, recall 0.88**

| class         |   precision |   recall |   f1 |   n_true |   n_pred | precision_95ci   | recall_95ci   |
|:--------------|------------:|---------:|-----:|---------:|---------:|:-----------------|:--------------|
| operating     |        1    |     0.88 | 0.93 |        8 |        7 | 1.00-1.00        | 0.60-1.00     |
| fund          |        0.81 |     0.96 | 0.88 |       26 |       31 | 0.65-0.94        | 0.88-1.00     |
| spv           |        0.55 |     0.5  | 0.52 |       12 |       11 | 0.22-0.83        | 0.18-0.78     |
| shell_holding |        0    |     0    | 0    |        4 |        1 | 0.00-0.00        | 0.00-0.00     |

|                    |   pred operating |   pred fund |   pred spv |   pred shell_holding |
|:-------------------|-----------------:|------------:|-----------:|---------------------:|
| true operating     |                7 |           0 |          0 |                    1 |
| true fund          |                0 |          25 |          1 |                    0 |
| true spv           |                0 |           6 |          6 |                    0 |
| true shell_holding |                0 |           0 |          4 |                    0 |

## Misclassified records (enriched layer)

| entity_name                                            | label         | pred_final    |   confidence |   reason | final_reasons                                                                                                                                                                                                                                            |
|:-------------------------------------------------------|:--------------|:--------------|-------------:|---------:|:---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| AUGUREY VENTURES IV - SERIES SPACEX B                  | spv           | fund          |          nan |      nan | spv+3:spv-style name; spv+1:serial related person; fund+3:pooled fund (hedge/PE); fund+2:fund-style name                                                                                                                                                 |
| Big River Real Estate Fund V, LLC                      | fund          | spv           |          nan |      nan | spv+2:RE raise via LLC/LP; spv+1:numbered vehicle (e.g. 'X IV, LLC'); fund+2:fund-style name; operating+1:equity raise, no serial persons; operating capped: no strong operating signal                                                                  |
| HA-0306 Fund I, a series of Andrew Tan Investments, LP | spv           | fund          |          nan |      nan | spv+3:spv-style name; spv+1:pooled, offering <1yr; fund+2:pooled fund (VC/other); fund+2:fund-style name; fund+1:limited partnership                                                                                                                     |
| Skyline Village MHC Partners LLC                       | shell_holding | spv           |          nan |      nan | spv+2:single-asset RE name; spv+2:RE raise via LLC/LP; spv+2:investor-pool name (non-fund LLC/LP); operating+1:equity raise, no serial persons; operating capped: no strong operating signal                                                             |
| Helios Gaingels Coreshell LLC                          | shell_holding | spv           |          nan |      nan | spv+3:related person on 100+ issuers; fund+2:name starts with a large adviser's brand (ADV, 25+ funds)                                                                                                                                                   |
| Ember Sports Inc.                                      | operating     | shell_holding |          nan |      nan | shell_holding+1:industry 'Other', no revenue, no product name; operating+1:industry 'Other'; operating+2:corporation; operating+1:equity raise, no serial persons; operating+1:website shows some activity; operating capped: no strong operating signal |
| NSD Baton Rouge Investors, LLC                         | shell_holding | spv           |          nan |      nan | spv+2:RE raise via LLC/LP; spv+2:investor-pool name (non-fund LLC/LP); operating+1:equity raise, no serial persons; operating capped: no strong operating signal                                                                                         |
| Madison Scientific, a Series of PAA Master Fund, LLC   | spv           | fund          |          nan |      nan | spv+3:spv-style name; spv+1:pooled, offering <1yr; fund+2:pooled fund (VC/other); fund+2:fund-style name; fund+2:name starts with a large adviser's brand (ADV, 25+ funds)                                                                               |
| OP Meridian Park Holdings, LLC                         | shell_holding | spv           |          nan |      nan | spv+2:RE raise via LLC/LP; shell_holding+2:holding-style name; operating+1:equity raise, no serial persons; operating capped: no strong operating signal                                                                                                 |
| SP-0821 Fund I, a series of Unpopular VC, LP           | spv           | fund          |          nan |      nan | spv+3:spv-style name; spv+1:pooled, offering <1yr; fund+2:pooled fund (VC/other); fund+2:fund-style name; fund+1:limited partnership                                                                                                                     |
| OK-0826 Fund I, a series of Zachary Ginsburg Funds, LP | spv           | fund          |          nan |      nan | spv+3:spv-style name; spv+1:pooled, offering <1yr; fund+2:pooled fund (VC/other); fund+2:fund-style name; fund+1:limited partnership                                                                                                                     |
| GHP SPV-7, L.P.                                        | spv           | fund          |          nan |      nan | spv+3:spv-style name; fund+3:pooled fund (hedge/PE); fund+1:indefinite offering; fund+1:limited partnership                                                                                                                                              |

