# Reproduce the rounds-to-target comparisons

This directory contains the analysis used in *Protocol Choices Can Reverse Rounds-to-Target Rankings in Federated Learning*. The training traces and survey records are already in the repository. Run the commands below from the repository root (the directory containing `analysis/`, `results/` and `survey/`).

## Main results

```sh
python analysis/revise_analysis.py --release . --historical-accuracies analysis/historical_accuracies.json --output recomputed.json
```

Python 3.10 or later suffices for this command. In `recomputed.json`, `comparisons → first/sust5` gives 2,153 eligible setting–seed–target comparisons, 131 disjoint fastest sets and 29 changes in 404 comparisons with a unique leader ahead by at least two rounds under both rules. The per-setting `strict_pairs` and `strict_disjoint` fields under `target_leaders` sum to 30 eligible target pairs and zero changes of winner. These comparisons use six-seed mean times at targets reached by every method on every seed and require a lead greater than two rounds at both targets.

## Survey and figures

[Electronic Table S11](Table_S11.csv) indexes the 58 studies. The first command below rebuilds it and prints the Table 6 counts and both exclusions from Supplementary Section S4. The second rebuilds Figures 1–3 in `recomputed_figures/` and requires NumPy and Matplotlib.

```sh
python analysis/survey.py --release . --output recomputed_Table_S11.csv
python analysis/figures.py --release . --output recomputed_figures
```

## Trace verification and partition audit

```sh
python analysis/verify_manifest.py --release .
python analysis/audit.py --release . --cifar-batches CIFAR_BATCH_DIR
```

The verifier compares the original bytes of all 294 main trajectories with the SHA-256 manifest in `analysis/revision_numbers.json`. Use the extracted source ZIP for a byte-level check. A Git checkout that converts LF to CRLF changes file digests even if the parsed traces agree. The original data archive is [Zenodo v0.2-submission](https://doi.org/10.5281/zenodo.24327636). For that older archive, place this analysis directory at its root before running these commands.

The partition audit requires NumPy, the original MNIST and Fashion-MNIST training labels under `data/MNIST/raw/train-labels-idx1-ubyte` and `data/FashionMNIST/raw/train-labels-idx1-ubyte`, and the CIFAR-10 Python training batches. Replace `CIFAR_BATCH_DIR` with the directory containing `data_batch_1` through `data_batch_5`. The main results, survey and figures above run directly from the stored inputs without downloading training images.

## Inputs and table mapping

Compare the parsed contents of `recomputed.json` and `recomputed_Table_S11.csv` with `analysis/revision_numbers.json` and `analysis/Table_S11.csv`, respectively. Figure generation reads the supplied summary JSON. The computations use archived trajectories and require no new training.

| Manuscript location | Inputs and outputs |
|---|---|
| Table 1 and Table S10 | stage_a in the summary JSON and Stage B configurations |
| Table 2 and Table S1 | pairwise_target_reversals, with additional seed-support and seed-0 exclusions printed by audit.py |
| Tables 3 and 4 | The fixed-initial-rate probe at round 51. The gaps and paired contrast are in decay. The source results include the individual accuracies. |
| Table 5 and Table S3 | comparisons. Ties are retained among common attainers. |
| Table 6 and electronic Table S11 | survey.py reads the main-pool rows in survey/survey_extraction.csv. The command prints the counts after excluding S026 and after excluding both S007 and S026. The S11 index preserves source identifiers and the recorded locations. survey_scope.csv identifies the two source-checked threshold constructions. |
| Tables 7 and 8 | Qualitative reading of HEM and FedPA, and source-code locations in the archived version, respectively |
| Figures 1, 2 and 3 | recomputed_figures/figure1.png (target), figure2.png (schedule), figure3.png (attainment rule) |
| Tables S2 and S4 | Archived _censoring.json and src/censoring_analysis.py |
| Table S5, partition sensitivity | audit.py reads round 51 from the reselected traces and reconstructs the partitions |
| Tables S7, S8 and S9 | sustained, focal_pair, rmtt and restricted_rule_comparison |

historical_accuracies.json supplies historical inputs required by the summary generator. The empirical claims in the manuscript concern the specified archived configurations. Recomputing the summaries and figures uses existing trajectories.
