"""Replay the original 406 recorded calculator test vectors without editing source files."""
import csv,json,math
from pathlib import Path
from calculator_v0433b31 import calculate
ROOT=Path(__file__).resolve().parent

def replay():
    rules={r['rule_id']:r for r in json.loads((ROOT/'rule_catalog_v0433b31.json').read_text(encoding='utf-8'))}
    out=[]
    with (ROOT/'synthetic_tests_v0433b31.csv').open(encoding='utf-8-sig',newline='') as f:
        for r in csv.DictReader(f):
            v=json.loads(r['Inputs_JSON']); expected=r['Expected']; test=r['Test']
            try:
                value=calculate(rules[r['Rule_ID']],v,sandbox_only=test!='production_gate',scope_confirmed=test!='scope_not_confirmed')
                ok=expected!='REJECT' and math.isclose(value,float(expected),rel_tol=1e-10,abs_tol=1e-10)
                actual=str(value)
            except (ValueError,TypeError,KeyError,OverflowError,ZeroDivisionError) as e:
                actual='REJECT: '+str(e);ok=expected=='REJECT' and isinstance(e,ValueError)
            out.append({'Rule_ID':r['Rule_ID'],'Case':test,'Expected':expected,'Actual':actual,'Result':'PASS' if ok else 'FAIL'})
    return out
if __name__=='__main__':
    a=replay(); n=sum(r['Result']=='PASS' for r in a);print(f'{n}/{len(a)} PASS');raise SystemExit(n!=len(a))
