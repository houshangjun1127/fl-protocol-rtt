"""Rebuild the study index and count the archived fields used in Table 6."""
import argparse
import csv
from pathlib import Path

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('--release', type=Path, required=True)
parser.add_argument('--output', type=Path, default=Path('recomputed_Table_S11.csv'))
args = parser.parse_args()
with (args.release/'survey/survey_extraction.csv').open(encoding='utf-8-sig', newline='') as f:
    rows = [r for r in csv.DictReader(f) if r['pool'] == 'main']
if len(rows) != 58 or len({r['study_id'] for r in rows}) != 58:
    raise ValueError('Expected 58 distinct main-pool records in v0.2-submission.')

fields = ['study_id','title','venue','year','doi','arxiv_id','url_checked','rtt_report_location',
          'rtt_statistic_type','censoring_reported','metric_split','total_rounds_budget','n_seeds',
          'per_seed_results_reported']
with args.output.open('w', encoding='utf-8-sig', newline='') as f:
    writer = csv.DictWriter(f, fieldnames=fields, extrasaction='ignore', lineterminator='\n')
    writer.writeheader()
    writer.writerows(sorted(rows, key=lambda row: row['study_id']))
for label, field, absent in [
    ('Attainment statistic','rtt_statistic_type','unspecified'),
    ('Non-attainment convention','censoring_reported','no'),
    ('Evaluation split','metric_split','unspecified'),
    ('Round budget','total_rounds_budget','unspecified'),
    ('Number of independent runs','n_seeds','unspecified'),
    ('Per-seed results','per_seed_results_reported','no')]:
    count = sum(row[field] not in ('', absent) for row in rows)
    print(f'{label}: {count}/{len(rows)} ({100*count/len(rows):.1f}%)')
for excluded in [('S026',), ('S007', 'S026')]:
    retained = [row for row in rows if row['study_id'] not in excluded]
    explicit = sum(row['rtt_statistic_type'] not in ('', 'unspecified') for row in retained)
    nonattainment = sum(row['censoring_reported'] == 'yes' for row in retained)
    print(f"Excluding {', '.join(excluded)} (records, explicit rule, non-attainment convention):",
          len(retained), explicit, nonattainment)
