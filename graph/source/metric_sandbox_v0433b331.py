"""Draft metric contract checker. Synthetic sandbox only; no graph mutations.
Exact identity check is intentionally conservative. Source claims are not authenticated.
"""
from datetime import datetime
from math import isfinite, isclose

class ContractError(ValueError):
    pass

def require(ok, message):
    if not ok:
        raise ContractError(message)

def timestamp(v):
    require(isinstance(v,str), 'TIMESTAMP_REQUIRED')
    try:
        d=datetime.fromisoformat(v.replace('Z','+00:00'))
    except ValueError as exc:
        raise ContractError('INVALID_TIMESTAMP') from exc
    require(d.utcoffset() is not None, 'TIMEZONE_REQUIRED')
    return d

# Unit conversions apply only to levels of the same quantity and definition.
UNITS={'ratio':{'ratio':1,'percent':.01,'bp':.0001}, 'MW':{'MW':1,'kW':.001},
       'currency':{'currency':1},'real_currency':{'real_currency':1},
       'currency_per_quantity':{'currency_per_quantity':1}, 'count':{'count':1},
       'quantity':{'quantity':1}, 'degree_day':{'degree_day':1}, 'month':{'month':1}, 'token':{'token':1}}
KEYS=('metric_id','definition_version','scope_id','entity_id','population_id','basis_id','measurement_form',
      'period_start','period_end','as_of','vintage_id','currency_code','quantity_basis','knowledge_kind')
REQUIRED=KEYS+('unit','value','published_at','available_at','first_seen_at','source_series_id','record_id','origin')

def validate(record, catalog, cutoff):
    require(isinstance(record,dict),'RECORD_REQUIRED')
    for key in REQUIRED:
        require(key in record and record[key] is not None and record[key]!='', 'MISSING_'+key)
    require(record['origin']=='SYNTHETIC','SANDBOX_ONLY')
    for key in REQUIRED:
        if key!='value': require(isinstance(record[key],str) and bool(record[key].strip()),'INVALID_'+key)
    spec=catalog.get(record['metric_id']); require(spec is not None,'UNKNOWN_METRIC')
    require(spec['Runtime_gate']=='DRAFT_SCALAR','COMPOSITE_OR_CONTEXT_BLOCK')
    require(record['definition_version']==spec['Definition_version'],'VERSION_MISMATCH')
    require(record['knowledge_kind']==spec['Knowledge_kind'],'KNOWLEDGE_MISMATCH')
    require(record['measurement_form']==spec['Measurement_form'],'FORM_MISMATCH')
    factor=UNITS.get(spec['Canonical_unit'],{}).get(record['unit']); require(factor is not None,'UNIT_MISMATCH')
    v=record['value']; require(type(v) in (int,float) and isfinite(v),'NONFINITE_OR_NONNUMERIC')
    normalized=v*factor
    require(isfinite(normalized),'NONFINITE_CONVERSION')
    if spec['Canonical_unit']=='count': require(normalized>=0 and float(normalized).is_integer(),'INVALID_COUNT')
    if spec['Canonical_unit'] in ('currency','real_currency','currency_per_quantity'):
        c=record['currency_code']; require(len(c)==3 and c.isascii() and c.isalpha() and c.isupper() and c!='N/A','CURRENCY_REQUIRED')
    else: require(record['currency_code']=='N/A','UNEXPECTED_CURRENCY')
    if spec['Canonical_unit'] in ('currency_per_quantity','quantity','token','degree_day','real_currency'):
        require(record['quantity_basis']!='N/A','QUANTITY_BASIS_REQUIRED')
    start,end,asof,pub,avail,seen,cut=map(timestamp,(record['period_start'],record['period_end'],record['as_of'],record['published_at'],record['available_at'],record['first_seen_at'],cutoff))
    require(start<=end and asof<=cut,'INVALID_WINDOW')
    require(asof<=pub<=avail<=seen<=cut,'PIT_ORDER_OR_FUTURE')
    if record['knowledge_kind']=='OBSERVED': require(end<=asof,'UNREALIZED_OBSERVATION')
    # Return normalized quantity, never a graph event.
    return normalized

def compare(a,b,catalog,cutoff):
    va,vb=validate(a,catalog,cutoff),validate(b,catalog,cutoff)
    mismatches=[k for k in KEYS if a[k]!=b[k]]
    if mismatches:
        return {'status':'NOT_COMPARABLE','fields':mismatches,'merge':False}
    # Metadata agreement is necessary but not sufficient for equivalence of different series.
    if a['source_series_id']!=b['source_series_id']:
        return {'status':'MATCHED_CONTRACT_DIFFERENT_SOURCE','merge':False}
    if not isclose(va,vb,rel_tol=1e-12,abs_tol=1e-12):
        return {'status':'VALUE_CONFLICT','merge':False}
    if a['record_id']!=b['record_id']:
        return {'status':'POSSIBLE_DUPLICATE_REVIEW','merge':False}
    # Repeated input record; even this status does not authorize graph deduplication.
    if any(a[k]!=b[k] for k in ('published_at','available_at','first_seen_at')):
        return {'status':'PROVENANCE_CONFLICT','merge':False}
    return {'status':'REPEATED_RECORD','merge':False}
