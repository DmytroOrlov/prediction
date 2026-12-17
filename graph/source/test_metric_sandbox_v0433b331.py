"""Reproducible unit tests; all records are synthetic, not historical observations."""
import json,csv,copy, pathlib
from metric_sandbox_v0433b331 import validate,compare,ContractError
P=pathlib.Path(__file__).resolve().parent
catalog=json.loads((P/'metric_catalog_v0433b331.json').read_text(encoding='utf-8'))['metrics']; cutoff='2026-01-03T00:00:00Z'; results=[]

def fixture(spec):
    unit=spec['Canonical_unit']; money=unit in ('currency','real_currency','currency_per_quantity')
    return dict(metric_id=spec['Metric_ID'],definition_version='draft-1',scope_id='SYN_SCOPE',entity_id='SYN_ENTITY',population_id='SYN_POP',basis_id='SYN_BASIS',measurement_form=spec['Measurement_form'],period_start='2025-12-01T00:00:00Z',period_end='2025-12-31T23:59:59Z',as_of='2026-01-01T00:00:00Z',vintage_id='SYN_V1',currency_code='USD' if money else 'N/A',quantity_basis='SYN_QUANTITY_BASIS',knowledge_kind=spec['Knowledge_kind'],unit=unit,value=10,published_at='2026-01-01T01:00:00Z',available_at='2026-01-01T02:00:00Z',first_seen_at='2026-01-01T03:00:00Z',source_series_id='SYN_SERIES',record_id='SYN_RECORD',origin='SYNTHETIC')

def check(name,metric,expected,fn):
    try:
        val=fn();actual=val['status'] if isinstance(val,dict) else 'VALID';detail=str(val)
        if isinstance(val,dict): assert val['merge'] is False
    except ContractError as e:actual=str(e);detail=str(e)
    except Exception as e:actual='UNEXPECTED_EXCEPTION';detail=repr(e)
    results.append(dict(Test_ID=f'T331-{len(results)+1:04d}',Metric_ID=metric,Test=name,Expected=expected,Actual=actual,Result='PASS' if expected==actual else 'FAIL',Detail=detail))

for mid,s in catalog.items():
    r=fixture(s)
    if s['Runtime_gate']!='DRAFT_SCALAR':
        check('reject ambiguous composite/context contract',mid,'COMPOSITE_OR_CONTEXT_BLOCK',lambda:validate(r,catalog,cutoff));continue
    check('valid synthetic scalar',mid,'VALID',lambda:validate(r,catalog,cutoff))
    check('missing definition version',mid,'MISSING_definition_version',lambda:validate({k:v for k,v in r.items() if k!='definition_version'},catalog,cutoff))
    check('wrong unit',mid,'UNIT_MISMATCH',lambda:validate(dict(r,unit='invalid_unit'),catalog,cutoff))
    check('future availability',mid,'PIT_ORDER_OR_FUTURE',lambda:validate(dict(r,available_at='2026-01-04T00:00:00Z',first_seen_at='2026-01-04T01:00:00Z'),catalog,cutoff))
    check('repeated input record not graph merge',mid,'REPEATED_RECORD',lambda:compare(r,r,catalog,cutoff))
    check('different population',mid,'NOT_COMPARABLE',lambda:compare(r,dict(r,population_id='OTHER'),catalog,cutoff))
    check('different basis',mid,'NOT_COMPARABLE',lambda:compare(r,dict(r,basis_id='OTHER'),catalog,cutoff))
    check('different vintage',mid,'NOT_COMPARABLE',lambda:compare(r,dict(r,vintage_id='OTHER'),catalog,cutoff))
    check('different series',mid,'MATCHED_CONTRACT_DIFFERENT_SOURCE',lambda:compare(r,dict(r,source_series_id='OTHER'),catalog,cutoff))
    check('same series value conflict',mid,'VALUE_CONFLICT',lambda:compare(r,dict(r,value=11),catalog,cutoff))
    check('same values different records',mid,'POSSIBLE_DUPLICATE_REVIEW',lambda:compare(r,dict(r,record_id='OTHER'),catalog,cutoff))
    check('reject production records',mid,'SANDBOX_ONLY',lambda:validate(dict(r,origin='LIVE'),catalog,cutoff))
    if s['Canonical_unit']=='ratio':
        check('same value percent conversion',mid,'REPEATED_RECORD',lambda:compare(r,dict(r,unit='percent',value=1000),catalog,cutoff))
        check('same value basis point conversion',mid,'REPEATED_RECORD',lambda:compare(r,dict(r,unit='bp',value=100000),catalog,cutoff))
    if s['Canonical_unit']=='MW':check('same value kW conversion',mid,'REPEATED_RECORD',lambda:compare(r,dict(r,unit='kW',value=10000),catalog,cutoff))
    if s['Canonical_unit']=='count':check('fractional count rejected',mid,'INVALID_COUNT',lambda:validate(dict(r,value=0.5),catalog,cutoff))
    if r['currency_code']!='N/A':check('different currency not comparable',mid,'NOT_COMPARABLE',lambda:compare(r,dict(r,currency_code='EUR'),catalog,cutoff))
    if s['Knowledge_kind']=='OBSERVED':check('future realized outcome rejected',mid,'UNREALIZED_OBSERVATION',lambda:validate(dict(r,period_end='2026-01-02T00:00:00Z'),catalog,cutoff))
mid='D331-018-A';r=fixture(catalog[mid]);m2='D331-062-A';r2=fixture(catalog[m2]);check('different definition ID never auto-alias',mid,'NOT_COMPARABLE',lambda:compare(r,r2,catalog,cutoff))
for field,value,expect in [('value',float('nan'),'NONFINITE_OR_NONNUMERIC'),('value',True,'NONFINITE_OR_NONNUMERIC'),('published_at','2026-01-01T01:00:00','TIMEZONE_REQUIRED'),('knowledge_kind','FORECAST','KNOWLEDGE_MISMATCH'),('measurement_form','PERCENTAGE_POINT_CHANGE','FORM_MISMATCH'),('definition_version','other','VERSION_MISMATCH'),('metric_id','unknown','UNKNOWN_METRIC'),('period_start','2026-02-01T00:00:00Z','INVALID_WINDOW')]:
    check('invalid '+field,mid,expect,lambda:validate(dict(r,**{field:value}),catalog,cutoff))
check('same record altered provenance',mid,'PROVENANCE_CONFLICT',lambda:compare(r,dict(r,first_seen_at='2026-01-01T04:00:00Z'),catalog,cutoff))
with (P/'synthetic_tests_v0433b331.csv').open('w',encoding='utf-8-sig',newline='') as f:
    w=csv.DictWriter(f,fieldnames=list(results[0]));w.writeheader();w.writerows(results)
print(f'{sum(t["Result"]=="PASS" for t in results)}/{len(results)} PASS')
assert all(t['Result']=='PASS' for t in results),[t for t in results if t['Result']!='PASS'][:5]
