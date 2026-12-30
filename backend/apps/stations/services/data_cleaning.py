"""
Reusable CSV analysis and data-cleaning pipeline for FuelRoute station data.

Design principles:
- Preserve the source CSV untouched (read-only streaming).
- Normalize whitespace and state codes cleanly.
- Reject invalid, non-U.S., and exact-duplicate records explicitly with reasons.
- Never collapse distinct records that merely share an OPIS Truckstop ID.
"""

import csv
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation
from pathlib import Path

from apps.stations.constants import (
    CANADIAN_PROVINCE_CODES,
    MAX_VALID_FUEL_PRICE,
    MIN_VALID_FUEL_PRICE,
    US_STATE_CODES,
)

EXPECTED_COLUMNS = (
    'OPIS Truckstop ID',
    'Truckstop Name',
    'Address',
    'City',
    'State',
    'Rack ID',
    'Retail Price',
)


def normalize_text(value: str | None) -> str:
    """Trim outer whitespace and collapse internal consecutive whitespace."""
    if value is None:
        return ''
    return ' '.join(str(value).strip().split())


def normalize_state(value: str | None) -> str:
    """Normalize a state/province code to trimmed uppercase."""
    return normalize_text(value).upper()


@dataclass(frozen=True)
class CleanedStationRecord:
    row_number: int
    opis_id: int
    name: str
    address: str
    city: str
    state: str
    rack_id: int
    retail_price: Decimal

    def dedup_key(self) -> tuple:
        return (
            self.opis_id,
            self.name,
            self.address,
            self.city,
            self.state,
            self.rack_id,
            self.retail_price.quantize(Decimal('0.00000001')),
        )


@dataclass(frozen=True)
class RejectedRecord:
    row_number: int
    reason_code: str
    reason_detail: str
    raw_row: dict[str, str]


@dataclass
class CleaningReport:
    total_rows: int = 0
    accepted_count: int = 0
    rejected_count: int = 0
    exact_duplicates_removed: int = 0
    non_us_excluded: int = 0
    invalid_identifier_count: int = 0
    invalid_price_count: int = 0
    missing_field_count: int = 0
    invalid_state_count: int = 0
    repeated_opis_ids_count: int = 0
    conflicting_opis_summary: dict[str, int] = field(default_factory=dict)
    rejected_records: list[RejectedRecord] = field(default_factory=list)

    @property
    def rejection_breakdown(self) -> dict[str, int]:
        counts = Counter(r.reason_code for r in self.rejected_records)
        return dict(sorted(counts.items()))

    def to_dict(self, include_records: bool = False) -> dict:
        payload = {
            'total_rows': self.total_rows,
            'accepted_count': self.accepted_count,
            'rejected_count': self.rejected_count,
            'exact_duplicates_removed': self.exact_duplicates_removed,
            'non_us_excluded': self.non_us_excluded,
            'invalid_identifier_count': self.invalid_identifier_count,
            'invalid_price_count': self.invalid_price_count,
            'missing_field_count': self.missing_field_count,
            'invalid_state_count': self.invalid_state_count,
            'repeated_opis_ids_count': self.repeated_opis_ids_count,
            'conflicting_opis_summary': self.conflicting_opis_summary,
            'rejection_breakdown': self.rejection_breakdown,
        }
        if include_records:
            payload['rejected_records'] = [
                {
                    'row_number': r.row_number,
                    'reason_code': r.reason_code,
                    'reason_detail': r.reason_detail,
                    'raw_row': r.raw_row,
                }
                for r in self.rejected_records
            ]
        return payload


def _validate_positive_int(raw_value: str) -> int | None:
    if not raw_value or not raw_value.isdigit():
        return None
    parsed = int(raw_value)
    return parsed if parsed > 0 else None


def _validate_price(raw_value: str) -> Decimal | None:
    if not raw_value:
        return None
    try:
        price = Decimal(raw_value)
    except (InvalidOperation, ValueError):
        return None
    if not price.is_finite():
        return None
    if price < MIN_VALID_FUEL_PRICE or price > MAX_VALID_FUEL_PRICE:
        return None
    return price.quantize(Decimal('0.00000001'))


def _validate_header(fieldnames: list[str] | None) -> None:
    if not fieldnames:
        raise ValueError('CSV file is empty or missing a header row.')
    missing_cols = [col for col in EXPECTED_COLUMNS if col not in fieldnames]
    if missing_cols:
        raise ValueError(
            f'CSV is missing required columns: {", ".join(missing_cols)}'
        )


def clean_station_csv(
    csv_path: str | Path,
) -> tuple[list[CleanedStationRecord], CleaningReport]:
    """
    Parse, validate, normalize, and deduplicate a fuel station CSV file.

    Returns ``(accepted_records, cleaning_report)`` where every rejected row
    is explicitly recorded in ``cleaning_report.rejected_records`` with its
    rejection reason.
    """
    path = Path(csv_path)
    if not path.is_file():
        raise FileNotFoundError(f'CSV file not found: {path}')

    report = CleaningReport()
    accepted: list[CleanedStationRecord] = []
    seen_keys: set[tuple] = set()
    accepted_by_opis: dict[int, list[CleanedStationRecord]] = defaultdict(list)

    with path.open('r', newline='', encoding='utf-8-sig') as handle:
        reader = csv.DictReader(handle)
        _validate_header(reader.fieldnames)

        for row_number, raw_row in enumerate(reader, start=2):
            report.total_rows += 1

            raw_opis = normalize_text(raw_row.get('OPIS Truckstop ID'))
            name = normalize_text(raw_row.get('Truckstop Name'))
            address = normalize_text(raw_row.get('Address'))
            city = normalize_text(raw_row.get('City'))
            state = normalize_state(raw_row.get('State'))
            raw_rack = normalize_text(raw_row.get('Rack ID'))
            raw_price = normalize_text(raw_row.get('Retail Price'))

            # 1. Missing required fields
            missing = [
                col
                for col, val in (
                    ('OPIS Truckstop ID', raw_opis),
                    ('Truckstop Name', name),
                    ('Address', address),
                    ('City', city),
                    ('State', state),
                    ('Rack ID', raw_rack),
                    ('Retail Price', raw_price),
                )
                if not val
            ]
            if missing:
                report.missing_field_count += 1
                report.rejected_count += 1
                report.rejected_records.append(
                    RejectedRecord(
                        row_number=row_number,
                        reason_code='missing_required_field',
                        reason_detail=f'Missing required column(s): {", ".join(missing)}',
                        raw_row=dict(raw_row),
                    )
                )
                continue

            # 2. Validate station & rack identifiers
            opis_id = _validate_positive_int(raw_opis)
            rack_id = _validate_positive_int(raw_rack)
            if opis_id is None or rack_id is None:
                report.invalid_identifier_count += 1
                report.rejected_count += 1
                report.rejected_records.append(
                    RejectedRecord(
                        row_number=row_number,
                        reason_code='invalid_station_identifier',
                        reason_detail=(
                            f'Invalid identifier(s): OPIS={raw_opis!r}, Rack={raw_rack!r}'
                        ),
                        raw_row=dict(raw_row),
                    )
                )
                continue

            # 3. Validate US state vs non-US / invalid code
            if state not in US_STATE_CODES:
                report.rejected_count += 1
                if state in CANADIAN_PROVINCE_CODES:
                    report.non_us_excluded += 1
                    report.rejected_records.append(
                        RejectedRecord(
                            row_number=row_number,
                            reason_code='non_us_location',
                            reason_detail=f"Excluded Canadian province '{state}' from U.S. dataset.",
                            raw_row=dict(raw_row),
                        )
                    )
                else:
                    report.invalid_state_count += 1
                    report.rejected_records.append(
                        RejectedRecord(
                            row_number=row_number,
                            reason_code='invalid_or_non_us_state',
                            reason_detail=f"State code '{state}' is not a valid U.S. state code.",
                            raw_row=dict(raw_row),
                        )
                    )
                continue

            # 4. Validate retail fuel price
            retail_price = _validate_price(raw_price)
            if retail_price is None:
                report.invalid_price_count += 1
                report.rejected_count += 1
                report.rejected_records.append(
                    RejectedRecord(
                        row_number=row_number,
                        reason_code='invalid_fuel_price',
                        reason_detail=f'Invalid fuel price value: {raw_price!r}',
                        raw_row=dict(raw_row),
                    )
                )
                continue

            record = CleanedStationRecord(
                row_number=row_number,
                opis_id=opis_id,
                name=name,
                address=address,
                city=city,
                state=state,
                rack_id=rack_id,
                retail_price=retail_price,
            )

            # 5. Exact duplicate detection
            dedup_key = record.dedup_key()
            if dedup_key in seen_keys:
                report.exact_duplicates_removed += 1
                report.rejected_count += 1
                report.rejected_records.append(
                    RejectedRecord(
                        row_number=row_number,
                        reason_code='exact_duplicate',
                        reason_detail=f'Exact duplicate of an earlier record for OPIS {opis_id}.',
                        raw_row=dict(raw_row),
                    )
                )
                continue

            seen_keys.add(dedup_key)
            accepted.append(record)
            accepted_by_opis[opis_id].append(record)

    report.accepted_count = len(accepted)
    report.repeated_opis_ids_count, report.conflicting_opis_summary = (
        _summarize_repeated_opis(accepted_by_opis)
    )
    return accepted, report


def _summarize_repeated_opis(
    grouped: dict[int, list[CleanedStationRecord]],
) -> tuple[int, dict[str, int]]:
    repeated = {oid: recs for oid, recs in grouped.items() if len(recs) > 1}
    summary = {
        'price_difference_only': 0,
        'name_difference_only': 0,
        'name_and_price_difference': 0,
        'location_or_rack_conflict': 0,
    }

    for recs in repeated.values():
        locations = {
            (r.address.upper(), r.city.upper(), r.state, r.rack_id)
            for r in recs
        }
        names = {r.name.upper() for r in recs}
        prices = {r.retail_price for r in recs}

        if len(locations) > 1:
            summary['location_or_rack_conflict'] += 1
        elif len(names) > 1 and len(prices) > 1:
            summary['name_and_price_difference'] += 1
        elif len(prices) > 1:
            summary['price_difference_only'] += 1
        elif len(names) > 1:
            summary['name_difference_only'] += 1

    return len(repeated), summary


def analyze_csv(csv_path: str | Path) -> dict:
    """
    Inspect the complete raw CSV and return a structured data quality report
    without modifying the source file.
    """
    path = Path(csv_path)
    if not path.is_file():
        raise FileNotFoundError(f'CSV file not found: {path}')

    with path.open('r', newline='', encoding='utf-8-sig') as handle:
        reader = csv.DictReader(handle)
        _validate_header(reader.fieldnames)
        rows = list(reader)

    total_records = len(rows)
    raw_counts = Counter(
        tuple(row.get(col, '') for col in EXPECTED_COLUMNS)
        for row in rows
    )
    exact_duplicate_records = sum(c - 1 for c in raw_counts.values() if c > 1)

    missing_values = {col: 0 for col in EXPECTED_COLUMNS}
    state_counts: Counter[str] = Counter()
    opis_groups: dict[str, list[dict[str, str]]] = defaultdict(list)
    invalid_opis_ids = 0
    valid_prices: list[Decimal] = []
    invalid_prices: list[dict] = []

    for idx, row in enumerate(rows, start=2):
        for col in EXPECTED_COLUMNS:
            if not normalize_text(row.get(col)):
                missing_values[col] += 1

        state = normalize_state(row.get('State'))
        if state:
            state_counts[state] += 1

        oid = normalize_text(row.get('OPIS Truckstop ID'))
        if _validate_positive_int(oid) is None:
            invalid_opis_ids += 1
        opis_groups[oid].append(row)

        raw_price = normalize_text(row.get('Retail Price'))
        parsed_price = _validate_price(raw_price)
        if parsed_price is None:
            invalid_prices.append({'row_number': idx, 'raw_price': raw_price})
        else:
            valid_prices.append(parsed_price)

    repeated_opis = {oid: grp for oid, grp in opis_groups.items() if len(grp) > 1}
    repeated_breakdown = {
        'identical_normalized_rows': 0,
        'price_difference_only': 0,
        'name_difference_only': 0,
        'name_and_price_difference': 0,
        'location_or_rack_conflict': 0,
    }
    for grp in repeated_opis.values():
        norm_rows = {
            tuple(normalize_text(r.get(col)) for col in EXPECTED_COLUMNS)
            for r in grp
        }
        if len(norm_rows) == 1:
            repeated_breakdown['identical_normalized_rows'] += 1
            continue
        locations = {
            (
                normalize_text(r.get('Address')).upper(),
                normalize_text(r.get('City')).upper(),
                normalize_state(r.get('State')),
                normalize_text(r.get('Rack ID')),
            )
            for r in grp
        }
        names = {normalize_text(r.get('Truckstop Name')).upper() for r in grp}
        prices = {_validate_price(normalize_text(r.get('Retail Price'))) for r in grp}
        if len(locations) > 1:
            repeated_breakdown['location_or_rack_conflict'] += 1
        elif len(names) > 1 and len(prices) > 1:
            repeated_breakdown['name_and_price_difference'] += 1
        elif len(prices) > 1:
            repeated_breakdown['price_difference_only'] += 1
        elif len(names) > 1:
            repeated_breakdown['name_difference_only'] += 1

    us_states = sorted(s for s in state_counts if s in US_STATE_CODES)
    ca_provinces = sorted(s for s in state_counts if s in CANADIAN_PROVINCE_CODES)
    other_states = sorted(
        s for s in state_counts if s not in US_STATE_CODES and s not in CANADIAN_PROVINCE_CODES
    )

    min_price = min(valid_prices) if valid_prices else None
    max_price = max(valid_prices) if valid_prices else None
    avg_price = (
        (sum(valid_prices) / Decimal(len(valid_prices))).quantize(Decimal('0.000001'))
        if valid_prices
        else None
    )

    return {
        'total_records': total_records,
        'unique_exact_rows': len(raw_counts),
        'exact_duplicate_records': exact_duplicate_records,
        'unique_station_ids': len(opis_groups),
        'invalid_opis_ids': invalid_opis_ids,
        'missing_values': missing_values,
        'invalid_fuel_prices_count': len(invalid_prices),
        'invalid_fuel_prices': invalid_prices,
        'unique_states_and_provinces_count': len(state_counts),
        'us_states': us_states,
        'canadian_provinces': ca_provinces,
        'other_state_codes': other_states,
        'us_record_count': sum(state_counts[s] for s in us_states),
        'canadian_record_count': sum(state_counts[s] for s in ca_provinces),
        'state_counts': dict(sorted(state_counts.items())),
        'price_stats': {
            'min': str(min_price) if min_price is not None else None,
            'max': str(max_price) if max_price is not None else None,
            'average': str(avg_price) if avg_price is not None else None,
        },
        'repeated_station_ids_count': len(repeated_opis),
        'repeated_station_ids_breakdown': repeated_breakdown,
    }
