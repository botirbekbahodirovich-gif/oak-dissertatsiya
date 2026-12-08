"""Shared SQL for reports whose dissertation table is aliased as d."""
from data_quality.normalizers import DSC_PATTERN, PHD_PATTERN

YEAR_SQL = "substring(d.sana from '(?:19|20)[0-9]{2}')"

# Use the same patterns and order as normalize_degree() in Python reports.
DEGREE_SQL = f"""CASE
    WHEN d.daraja ~* '{DSC_PATTERN.pattern}' THEN 'DSc'
    WHEN d.daraja ~* '{PHD_PATTERN.pattern}' THEN 'PhD'
    ELSE 'other' END"""
